"""Crash and restart coverage for queued jobs."""
from contextlib import closing
import json
import os
import queue
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from studio.jobs import JobJournal


class JournalTests(unittest.TestCase):
    def test_fifo_recovery_and_completion(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "jobs.sqlite3"
            journal = JobJournal(path)
            a = journal.add(dict(chat=1, items=[dict(kind="person", name="A")], text="first"))
            b = journal.add(dict(chat=1, items=[], text="second"))
            self.assertNotEqual(a["_queue_id"], b["_queue_id"])
            self.assertTrue(journal.claim(a["_queue_id"]))
            self.assertFalse(journal.claim(a["_queue_id"]))
            a["stage"] = "render"
            self.assertTrue(journal.update(a))
            restored = JobJournal(path).pending()
            self.assertEqual(restored, [a, b])
            self.assertEqual(JobJournal(path).recover(), [a, b])
            self.assertTrue(journal.claim(a["_queue_id"]))
            journal.finish(a["_queue_id"])
            self.assertEqual(JobJournal(path).pending(), [b])
            self.assertFalse(journal.claim(a["_queue_id"]))

    def test_process_termination_retains_running_and_queued_jobs(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "jobs.sqlite3"
            script = """import sys,time
from studio.jobs import JobJournal
j=JobJournal(sys.argv[1])
a=j.add(dict(chat=1,text='running'))
j.claim(a['_queue_id'])
j.add(dict(chat=1,text='queued'))
print('ready',flush=True)
time.sleep(30)
"""
            proc = subprocess.Popen([sys.executable, "-c", script, str(path)],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                self.assertEqual(proc.stdout.readline().strip(), "ready")
            finally:
                proc.kill()
                proc.communicate(timeout=10)
            self.assertEqual([x["text"] for x in JobJournal(path).pending()], ["running", "queued"])

    def test_update_deduplication_survives_completion_and_is_scoped_to_bot(self):
        with tempfile.TemporaryDirectory() as folder:
            journal = JobJournal(Path(folder) / "jobs.sqlite3")
            first = journal.add(dict(chat=1, text="edit"), event=("123", 44))
            self.assertIsNotNone(first)
            self.assertIsNone(journal.add(dict(chat=1, text="edit"), event=("123", 44)))
            journal.finish(first["_queue_id"])
            self.assertIsNone(JobJournal(journal.path).add(dict(chat=1, text="edit"), event=("123", 44)))
            self.assertIsNotNone(journal.add(dict(chat=1, text="new bot"), event=("124", 44)))
            self.assertIsNotNone(journal.add(dict(chat=1, text="new update"), event=("123", 45)))

    def test_update_and_job_are_committed_together(self):
        with tempfile.TemporaryDirectory() as folder:
            journal = JobJournal(Path(folder) / "jobs.sqlite3")
            with closing(sqlite3.connect(journal.path)) as db, db:
                db.execute("CREATE TRIGGER reject_job BEFORE INSERT ON jobs BEGIN SELECT RAISE(FAIL,'blocked'); END")
            with self.assertRaises(sqlite3.IntegrityError):
                journal.add(dict(chat=1, text="edit"), event=("123", 44))
            with closing(sqlite3.connect(journal.path)) as db, db:
                db.execute("DROP TRIGGER reject_job")
            self.assertIsNotNone(journal.add(dict(chat=1, text="edit"), event=("123", 44)))

    def test_invalid_or_unserializable_job_is_not_silently_discarded(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "jobs.sqlite3"
            journal = JobJournal(path)
            with self.assertRaises(TypeError):
                journal.add(dict(chat=1, text=object()))
            self.assertEqual(journal.pending(), [])
            with closing(sqlite3.connect(path)) as db, db:
                db.execute("INSERT INTO jobs(id,payload,state) VALUES ('x','{}','queued')")
            with self.assertRaises(ValueError):
                journal.pending()


class BotJournalTests(unittest.TestCase):
    def test_same_telegram_update_enqueues_only_once(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as folder:
            bot = editor.Bot.__new__(editor.Bot)
            bot.bot_key = "123"
            bot._incoming_event = None
            bot.cfg = {"chats": {}}
            bot.current = None
            bot.pending_opts = {}
            bot.jobs = queue.Queue()
            bot.journal = JobJournal(Path(folder) / "jobs.sqlite3")
            bot.is_allowed = lambda *args: True
            bot.send = mock.Mock()
            update = dict(update_id=44, message=dict(chat=dict(id=1), text="Mara edit"))
            bot.dispatch_update(update)
            job = bot.jobs.get_nowait()
            bot.journal.finish(job["_queue_id"])
            bot.dispatch_update(update)
            self.assertTrue(bot.jobs.empty())
            self.assertIsNone(bot._incoming_event)

    def test_worker_finishes_journalled_jobs_and_drains(self):
        import editor_ai as editor
        from engine_bridge import DrainQueue
        with tempfile.TemporaryDirectory() as folder, \
             mock.patch.object(editor, "RUNNING_JOB", Path(folder) / "running.json"):
            bot = editor.Bot.__new__(editor.Bot)
            bot.jobs = DrainQueue()
            bot.journal = JobJournal(Path(folder) / "jobs.sqlite3")
            bot.current = None
            bot.cancel_flag = threading.Event()
            seen = []
            bot.run_job = lambda job: seen.append(job["text"])
            bot.send = mock.Mock()
            bot.submit_job(dict(chat=1, text="first"))
            bot.submit_job(dict(chat=1, text="second"))
            thread = threading.Thread(target=bot.worker, daemon=True)
            thread.start()
            bot.jobs.put(None)
            thread.join(10)
            self.assertFalse(thread.is_alive())
            self.assertEqual(seen, ["first", "second"])
            self.assertEqual(bot.journal.pending(), [])
            self.assertFalse(editor.RUNNING_JOB.exists())

    def test_killed_worker_restarts_running_and_queued_jobs_in_order(self):
        import editor_ai as editor
        from engine_bridge import DrainQueue
        with tempfile.TemporaryDirectory() as folder:
            script = """import queue,threading,time
import editor_ai as e
from studio.jobs import JobJournal
b=e.Bot.__new__(e.Bot)
b.jobs=queue.Queue()
b.journal=JobJournal(e.CACHE/'jobs.sqlite3')
b.current=None
b.cancel_flag=threading.Event()
b.send=lambda *args:None
def run(job):
    print('READY',flush=True)
    time.sleep(60)
b.run_job=run
b.submit_job(dict(chat=1,text='running'))
b.submit_job(dict(chat=1,text='queued'))
b.worker()
"""
            env = dict(os.environ, EDITOR_DATA=folder, EDITOR_AI="off", EDITOR_VISION="off",
                       PYTHONPATH=str(Path(__file__).resolve().parents[1]))
            proc = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True, env=env)
            ready = threading.Event()
            def read_until_ready():
                for line in proc.stdout:
                    if line.strip() == "READY":
                        ready.set()
                        return
            reader = threading.Thread(target=read_until_ready, daemon=True)
            reader.start()
            try:
                self.assertTrue(ready.wait(15), "worker did not start")
            finally:
                proc.kill()
                proc.communicate(timeout=10)
                reader.join(2)
            cache = Path(folder) / ".editor_cache"
            with mock.patch.object(editor, "RUNNING_JOB", cache / "running_job.json"), \
                 mock.patch.object(editor, "CRASH_GUARD", cache / "crash_guard.json"), \
                 mock.patch.object(editor, "CACHE", cache), mock.patch.object(editor, "apply_crash_guard"):
                bot = editor.Bot.__new__(editor.Bot)
                bot.cfg = {"chats": {}}
                bot.jobs = DrainQueue()
                bot.journal = JobJournal(cache / "jobs.sqlite3")
                bot.current = None
                bot.cancel_flag = threading.Event()
                bot.send = mock.Mock()
                seen = []
                bot.run_job = lambda job: seen.append(job["text"])
                bot.recover_after_crash()
                bot.restore_jobs()
                worker = threading.Thread(target=bot.worker, daemon=True)
                worker.start()
                bot.jobs.put(None)
                worker.join(10)
                self.assertFalse(worker.is_alive())
                self.assertEqual(seen, ["running", "queued"])
                self.assertEqual(bot.journal.pending(), [])

    def test_enqueue_failure_is_reported_and_not_queued(self):
        import editor_ai as editor
        bot = editor.Bot.__new__(editor.Bot)
        bot.jobs = queue.Queue()
        bot.journal = mock.Mock()
        bot.journal.add.side_effect = OSError("disk full")
        bot.send = mock.Mock()
        self.assertIsNone(bot.submit_job(dict(chat=1, text="request")))
        self.assertTrue(bot.jobs.empty())
        self.assertIn("could not save", bot.send.call_args.args[1])

    def test_crash_marker_restores_one_copy_and_stale_marker_does_not_retry(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as folder, \
             mock.patch.object(editor, "RUNNING_JOB", Path(folder) / "running.json"), \
             mock.patch.object(editor, "CRASH_GUARD", Path(folder) / "guard.json"), \
             mock.patch.object(editor, "CACHE", Path(folder)), \
             mock.patch.object(editor, "apply_crash_guard"):
            bot = editor.Bot.__new__(editor.Bot)
            bot.cfg = {"chats": {}}
            bot.jobs = queue.Queue()
            bot.journal = JobJournal(Path(folder) / "jobs.sqlite3")
            bot.send = mock.Mock()
            job = bot.journal.add(dict(chat=1, items=[], text="request"))
            bot.journal.claim(job["_queue_id"])
            job["stage"] = "render"
            bot.mark_running(job, "render")
            bot.recover_after_crash()
            bot.restore_jobs()
            self.assertEqual(bot.jobs.qsize(), 1)
            self.assertEqual(bot.jobs.get_nowait(), job)
            bot.journal.finish(job["_queue_id"])
            bot.mark_running(job, "render")
            bot.recover_after_crash()
            bot.restore_jobs()
            self.assertTrue(bot.jobs.empty())


if __name__ == "__main__":
    unittest.main()
