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


class QueueControlJournalTests(unittest.TestCase):
    def test_exact_scoped_cancellation_survives_reopen_and_replay(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"jobs.sqlite3"
            journal = JobJournal(path)
            active = journal.add(dict(chat=1,text="running"),event=("123",1))
            queued = journal.add(dict(chat=1,text="waiting"),event=("123",2))
            other = journal.add(dict(chat=2,text="private other"),event=("123",3))
            self.assertTrue(journal.claim(active["_queue_id"]))
            self.assertFalse(journal.cancel_exact(active["_queue_id"],1,"queued"))
            self.assertFalse(journal.cancel_exact(other["_queue_id"],1,"queued"))
            with self.assertRaises(ValueError):
                journal.cancel_exact(queued["_queue_id"][:8],1,"queued")
            self.assertTrue(journal.cancel_exact(queued["_queue_id"],1,"queued"))
            self.assertFalse(journal.cancel_exact(queued["_queue_id"],1,"queued"))
            self.assertFalse(journal.cancel_exact(active["_queue_id"],2,"running"))
            self.assertTrue(journal.cancel_exact(active["_queue_id"],1,"running"))
            reopened = JobJournal(path)
            self.assertEqual(reopened.recover(),[other])
            self.assertEqual(reopened.jobs_for_chat(1),[])
            self.assertEqual(reopened.jobs_for_chat(2),[(other,"queued")])
            self.assertIsNone(reopened.add(dict(chat=1,text="retry active"),event=("123",1)))
            self.assertIsNone(reopened.add(dict(chat=1,text="retry queued"),event=("123",2)))


class QueueControlBotTests(unittest.TestCase):
    def setUp(self):
        import editor_ai as editor
        self.editor=editor
        self.folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.marker=self.folder/"running.json"
        self.enterContext(mock.patch.object(editor,"RUNNING_JOB",self.marker))
        self.enterContext(mock.patch.object(editor,"CRASH_GUARD",self.folder/"crash-guard.json"))
        self.kill=self.enterContext(mock.patch.object(editor,"kill_all",side_effect=AssertionError("broad kill")))
        self.bot=editor.Bot.__new__(editor.Bot)
        self.bot.cfg={"owner":1,"owner_chat":1,"chats":{}}
        self.bot.allowed=set()
        self.bot.pair_code=None
        self.bot.bot_key="123"
        self.bot._incoming_event=None
        self.bot.pending_opts={}
        self.bot.jobs=queue.Queue()
        self.bot.current=None
        self.bot.journal=JobJournal(self.folder/"jobs.sqlite3")
        self.bot.cancel_flag=threading.Event()
        self.bot.send=mock.Mock()
        self.editor.CANCEL.clear()
        self.addCleanup(self.editor.CANCEL.clear)
        self.uid=0

    def request(self,text,uid=1,chat=None,kind="private",**extra):
        self.uid+=1
        msg=dict(chat=dict(id=uid if chat is None else chat,type=kind),
                 **{"from":dict(id=uid,is_bot=False)},**extra)
        if text is not None:
            msg["text"]=text
        self.bot.dispatch_update(dict(update_id=1000+self.uid,message=msg))

    def submit(self,chat=1,name="Example"):
        job = self.bot.journal.add(dict(chat=chat,text=name,items=[dict(kind="person",name=name)]),
                                   event=("123",self.uid+1))
        self.uid+=1
        self.bot.jobs.put(job)
        return job

    def start_worker(self,fn):
        self.bot.run_job=fn
        thread=threading.Thread(target=self.bot.worker,daemon=True)
        thread.start()
        self.addCleanup(thread.join,5)
        self.addCleanup(self.bot.jobs.put,None)
        return thread

    def test_private_paginated_jobs_and_exact_ids(self):
        jobs=[self.submit(name=f"Subject {i}") for i in range(21)]
        private=self.submit(chat=2,name="Private other subject")
        self.request("/jobs")
        reply=self.bot.send.call_args.args[1]
        self.assertIn("21",reply)
        self.assertIn(jobs[0]["_queue_id"],reply)
        self.assertNotIn(jobs[-1]["_queue_id"],reply)
        self.assertNotIn(private["_queue_id"],reply)
        self.assertNotIn("Private other subject",reply)
        self.request("/jobs 2")
        self.assertIn(jobs[-1]["_queue_id"],self.bot.send.call_args.args[1])
        self.assertLess(len(reply),4000)
        self.bot.send.reset_mock()
        self.request("/jobs",uid=2)
        self.request("/jobs",kind="group")
        self.request("/jobs",forward_origin={})
        self.request(None,caption="/jobs",document={})
        self.bot.send.assert_not_called()

    def test_queued_cancel_is_exact_and_never_touches_current_worker(self):
        running=self.submit(name="Ongoing")
        waiting=self.submit(name="Remove me")
        other=self.submit(chat=2,name="Other")
        started,release=threading.Event(),threading.Event()
        seen=[]
        def work(job):
            seen.append(job["_queue_id"])
            if job["_queue_id"]==running["_queue_id"]:
                started.set()
                release.wait(5)
        worker=self.start_worker(work)
        self.addCleanup(release.set)
        self.assertTrue(started.wait(3))
        self.request("/cancel "+other["_queue_id"])
        self.assertTrue(self.bot.journal.contains(other["_queue_id"]))
        self.request("/cancel "+waiting["_queue_id"])
        self.assertFalse(self.bot.journal.contains(waiting["_queue_id"]))
        self.assertTrue(self.bot.journal.contains(running["_queue_id"]))
        self.assertIs(self.bot.current,running)
        self.assertFalse(self.bot.cancel_flag.is_set())
        self.assertFalse(self.editor.CANCEL.is_set())
        self.kill.assert_not_called()
        self.request("/status")
        self.assertIn("Queue: 0",self.bot.send.call_args.args[1])
        release.set()
        self.bot.jobs.put(None)
        worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(seen,[running["_queue_id"],other["_queue_id"]])

    def test_owner_cannot_cancel_other_chat_active_job(self):
        other=self.submit(chat=2,name="Other user's active edit")
        arrived,release=threading.Event(),threading.Event()
        def work(item):
            arrived.set()
            release.wait(5)
        worker=self.start_worker(work)
        self.addCleanup(release.set)
        self.assertTrue(arrived.wait(3))
        self.request("/cancel "+other["_queue_id"])
        self.assertIn("No matching cancellable job of yours",self.bot.send.call_args.args[1])
        self.request("/cancel")
        self.assertIn("No running job of yours",self.bot.send.call_args.args[1])
        self.request("/status")
        self.assertIn("No active job of yours",self.bot.send.call_args.args[1])
        self.assertNotIn(other["_queue_id"],self.bot.send.call_args.args[1])
        self.assertTrue(self.bot.journal.contains(other["_queue_id"]))
        self.assertFalse(self.bot.cancel_flag.is_set())
        self.kill.assert_not_called()
        release.set()
        self.bot.jobs.put(None)
        worker.join(5)
        self.assertFalse(worker.is_alive())

    def test_running_cancel_cannot_cross_next_job_or_resume_after_restart(self):
        first=self.submit(name="Cancel current")
        second=self.submit(name="Keep second")
        entered,seal_allowed=threading.Event(),threading.Event()
        outputs=[]
        def work(job):
            if job["_queue_id"]==first["_queue_id"]:
                entered.set()
                seal_allowed.wait(5)
            self.bot.seal_job(job)
            self.assertFalse(self.bot.cancel_flag.is_set())
            outputs.append(job["_queue_id"])
        worker=self.start_worker(work)
        self.addCleanup(seal_allowed.set)
        self.assertTrue(entered.wait(3))
        ident=first["_queue_id"]
        # Unauthorized or ambiguous messages cannot cancel any active job.
        self.request("/cancel "+ident,uid=2)
        self.request("/cancel "+ident,kind="group")
        self.request("/cancel "+ident,forward_origin={})
        self.request(None,caption="/cancel "+ident,photo={})
        self.request("/cancel@OtherBot "+ident)
        self.request("/cancel "+ident[:8])
        self.request("/cancel "+ident+" extra")
        self.assertFalse(self.bot.cancel_flag.is_set())
        self.assertTrue(self.bot.journal.contains(ident))
        self.request("/cancel "+ident)
        self.assertTrue(self.bot.cancel_flag.is_set())
        self.assertTrue(self.editor.CANCEL.is_set())
        self.assertFalse(self.bot.journal.contains(ident))
        crash_marker=self.marker.read_bytes()
        self.request("/jobs")
        self.assertIn("Cancelling",self.bot.send.call_args.args[1])
        self.assertIn(ident,self.bot.send.call_args.args[1])
        self.request("/cancel "+ident)
        self.assertIn("already requested",self.bot.send.call_args.args[1])
        self.kill.assert_not_called()
        seal_allowed.set()
        self.bot.jobs.put(None)
        worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(outputs,[second["_queue_id"]])
        self.assertFalse(self.bot.cancel_flag.is_set())
        # Replay of a killed process's stale marker cannot resurrect the
        # deliberately removed current row.
        self.marker.write_bytes(crash_marker)
        restarted=self.editor.Bot.__new__(self.editor.Bot)
        restarted.journal=JobJournal(self.bot.journal.path)
        restarted.cfg=self.bot.cfg
        restarted.send=mock.Mock()
        restarted.recover_after_crash()
        self.assertEqual(restarted.journal.recover(),[])
        restarted.send.assert_not_called()
        self.assertFalse(self.marker.exists())

    def test_job_already_sealed_for_delivery_cannot_be_cancelled(self):
        job=self.submit(name="Finalizing")
        arrived,release=threading.Event(),threading.Event()
        def work(item):
            self.bot.seal_job(item)
            arrived.set()
            release.wait(5)
        worker=self.start_worker(work)
        self.addCleanup(release.set)
        self.assertTrue(arrived.wait(3))
        self.request("/cancel "+job["_queue_id"])
        self.assertIn("already finalizing",self.bot.send.call_args.args[1])
        self.request("/cancel")
        self.assertIn("already finalizing",self.bot.send.call_args.args[1])
        self.request("/jobs")
        self.assertIn("Finalizing",self.bot.send.call_args.args[1])
        self.assertTrue(self.bot.journal.contains(job["_queue_id"]))
        self.assertFalse(self.bot.cancel_flag.is_set())
        self.kill.assert_not_called()
        release.set()
        self.bot.jobs.put(None)
        worker.join(5)
        self.assertFalse(worker.is_alive())

    def test_cancel_racing_claim_waits_for_current_and_cleared_flags(self):
        job=self.submit(name="Claim race")
        entered,release,completed=threading.Event(),threading.Event(),threading.Event()
        claim=self.bot.journal.claim
        def delayed_claim(job_id):
            ok=claim(job_id)
            entered.set()
            release.wait(5)
            return ok
        self.enterContext(mock.patch.object(self.bot.journal,"claim",side_effect=delayed_claim))
        def work(item):
            self.bot.cancel_flag.wait(5)
            self.bot.seal_job(item)
        worker=self.start_worker(work)
        self.addCleanup(release.set)
        self.assertTrue(entered.wait(3))
        def cancel():
            try:
                self.request("/cancel "+job["_queue_id"])
            finally:
                completed.set()
        t=threading.Thread(target=cancel,daemon=True)
        t.start()
        self.addCleanup(t.join,5)
        self.assertFalse(completed.wait(.05))
        release.set()
        self.assertTrue(completed.wait(3))
        self.assertIn("Cancellation requested",str(self.bot.send.call_args_list))
        self.assertFalse(self.bot.journal.contains(job["_queue_id"]))
        self.bot.jobs.put(None)
        worker.join(5)
        self.assertFalse(worker.is_alive())
        self.kill.assert_not_called()

    def test_cancel_storage_error_does_not_set_running_flags(self):
        job=self.submit(name="Keep on disk failure")
        entered,release=threading.Event(),threading.Event()
        def work(item):
            entered.set()
            release.wait(5)
        worker=self.start_worker(work)
        self.addCleanup(release.set)
        self.assertTrue(entered.wait(3))
        with mock.patch.object(self.bot.journal,"cancel_exact",side_effect=sqlite3.OperationalError("locked")):
            self.request("/cancel "+job["_queue_id"])
        self.assertIn("No cancellation confirmed",self.bot.send.call_args.args[1])
        self.assertFalse(self.bot.cancel_flag.is_set())
        self.assertTrue(self.bot.journal.contains(job["_queue_id"]))
        self.kill.assert_not_called()
        release.set()
        self.bot.jobs.put(None)
        worker.join(5)
        self.assertFalse(worker.is_alive())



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
