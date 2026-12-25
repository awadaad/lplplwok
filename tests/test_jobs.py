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


class DurableAlbumTests(unittest.TestCase):
    def setUp(self):
        import editor_ai as e
        self.e=e
        self.folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path=self.folder/'jobs.sqlite3'
        self.enterContext(mock.patch.object(e,'save_cfg'))

    def bot(self,uid=1,key='123'):
        b=self.e.Bot.__new__(self.e.Bot)
        b.cfg={'owner':uid,'owner_chat':uid,'chats':{}}
        b.bot_key=key;b._incoming_event=None
        b.allowed=set();b.pair_code=None
        b.current=None;b.pending_opts={};b.jobs=queue.Queue()
        b.journal=JobJournal(self.path);b.send=mock.Mock()
        b.cancel_flag=threading.Event()
        return b

    @staticmethod
    def update(n,caption='',group='album',uid=1):
        message={'chat':{'id':uid,'type':'private'},'from':{'id':uid,'is_bot':False},
                 'media_group_id':group,'video':{'file_id':f'file-{n}','file_name':f'{n}.mp4','file_size':50},
                 'caption':caption}
        return dict(update_id=n,message=message)

    def test_cold_restart_retains_acknowledged_parts_and_replay_is_idempotent(self):
        first=self.bot()
        first.dispatch_update(self.update(1,'12s fast'))
        self.assertTrue(first.album_pending())
        self.assertTrue(first.jobs.empty())
        # No Python-side album dictionary is carried into a new process.
        cold=self.bot()
        cold.restore_jobs()
        cold.dispatch_update(self.update(1,'12s fast'))
        cold.dispatch_update(self.update(2))
        cold.flush_albums(force=True)
        job=cold.jobs.get_nowait()
        self.assertEqual([x['file_id'] for x in job['items']],['file-1','file-2'])
        self.assertEqual(job['text'],'12s fast')
        self.assertFalse(cold.album_pending())
        self.assertEqual(cold.journal.pending(),[job])
        # Crash after promotion but before the volatile worker acts.
        third=self.bot()
        third.restore_jobs()
        third.dispatch_update(self.update(2))
        third.flush_albums(force=True)
        self.assertEqual(third.jobs.qsize(),1)
        self.assertEqual(third.jobs.get_nowait(),job)

    def test_process_kill_after_durable_admission(self):
        script="""import queue
from pathlib import Path
import sys,time
import editor_ai as e
b=e.Bot.__new__(e.Bot)
b.bot_key='123';b._incoming_event=None;b.cfg={'owner':1,'owner_chat':1,'chats':{}}
b.allowed=set();b.pair_code=None;b.current=None;b.pending_opts={};b.jobs=queue.Queue()
b.journal=e.JobJournal(Path(sys.argv[1]));b.send=lambda *a:None
b.dispatch_update({'update_id':5,'message':{'chat':{'id':1},'from':{'id':1},'media_group_id':'album',
                   'video':{'file_id':'file-5','file_name':'5.mp4','file_size':5},'caption':'7s'}})
print('ACK',flush=True)
time.sleep(60)
"""
        env=dict(os.environ,EDITOR_DATA=str(self.folder/'data'),EDITOR_AI='off',EDITOR_VISION='off',
                 PYTHONPATH=str(Path(__file__).resolve().parents[1]))
        proc=subprocess.Popen([sys.executable,'-c',script,str(self.path)],env=env,stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE,text=True)
        ready=threading.Event()
        def read():
            for line in proc.stdout:
                if line.strip()=='ACK':
                    ready.set()
                    return
        thread=threading.Thread(target=read,daemon=True);thread.start()
        try:
            self.assertTrue(ready.wait(15),"album dispatch did not acknowledge")
        finally:
            proc.kill();proc.communicate(timeout=10);thread.join(2)
        restarted=self.bot()
        restarted.dispatch_update(self.update(6))
        restarted.flush_albums(force=True)
        job=restarted.jobs.get_nowait()
        self.assertEqual([x['file_id'] for x in job['items']],['file-5','file-6'])
        self.assertEqual(job['text'],'7s')

    def test_member_and_update_id_commit_together(self):
        bot=self.bot()
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("CREATE TRIGGER reject_member BEFORE INSERT ON album_parts BEGIN SELECT RAISE(FAIL,'blocked'); END")
        with self.assertRaises(self.e.AlbumPersistenceError):
            bot.dispatch_update(self.update(1))
        self.assertFalse(bot.album_pending())
        with closing(sqlite3.connect(self.path)) as db,db:
            self.assertEqual(db.execute('SELECT count(*) FROM accepted').fetchone()[0],0)
            db.execute('DROP TRIGGER reject_member')
        bot.dispatch_update(self.update(1))
        self.assertTrue(bot.album_pending())

    def test_promotion_rolls_back_without_deleting_parts(self):
        bot=self.bot()
        bot.dispatch_update(self.update(1,'8s'))
        bot.dispatch_update(self.update(2))
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("CREATE TRIGGER reject_job BEFORE INSERT ON jobs BEGIN SELECT RAISE(FAIL,'blocked'); END")
        with self.assertRaises(self.e.AlbumPersistenceError):
            bot.flush_albums(force=True)
        self.assertTrue(bot.album_pending())
        self.assertEqual(bot.journal.pending(),[])
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute('DROP TRIGGER reject_job')
        cold=self.bot()
        cold.flush_albums(force=True)
        self.assertEqual(len(cold.jobs.get_nowait()['items']),2)

    def test_group_order_caption_and_user_scope(self):
        bot=self.bot()
        bot.dispatch_update(self.update(3,'20s'))
        bot.dispatch_update(self.update(1))
        bot.dispatch_update(self.update(2,'12s'))
        bot.dispatch_update(self.update(4,uid=2))
        other=self.bot(uid=2,key='124')
        other.dispatch_update(self.update(4,uid=2))
        bot.flush_albums(force=True)
        one=bot.jobs.get_nowait()
        self.assertEqual([p['file_id'] for p in one['items']],['file-1','file-2','file-3'])
        self.assertEqual(one['text'],'20s')
        self.assertTrue(other.album_pending())
        other.flush_albums(force=True)
        self.assertEqual(other.jobs.get_nowait()['chat'],2)

    def test_full_and_late_album_are_bounded_and_no_member_is_lost(self):
        bot=self.bot()
        for i in range(1,11):
            bot.dispatch_update(self.update(i))
        self.assertFalse(bot.album_pending())
        first=bot.jobs.get_nowait()
        self.assertEqual(len(first['items']),10)
        bot.dispatch_update(self.update(11))
        bot.flush_albums(force=True)
        late=bot.jobs.get_nowait()
        self.assertEqual([p['file_id'] for p in late['items']],['file-11'])
        self.assertTrue(late['album_split'])
        self.assertIn('Late or oversized',bot.send.call_args.args[1])
        self.assertEqual(len(bot.journal.pending()),2)

    def test_reference_caption_on_later_item_applies_to_entire_durable_album(self):
        bot=self.bot()
        bot.dispatch_update(self.update(1))
        bot.dispatch_update(self.update(2,'ref'))
        bot.flush_albums(force=True)
        job=bot.jobs.get_nowait()
        self.assertEqual(job['album_action'],'reference')
        bot.learn_reference=mock.Mock()
        bot.mark_running=mock.Mock()
        bot.run_job(job)
        self.assertEqual([c.args[1]['file_id'] for c in bot.learn_reference.call_args_list],['file-1','file-2'])
        self.assertEqual(bot.journal.pending()[0]['album_done'],2)

    def test_invalid_album_caption_does_not_render_partial_edit(self):
        bot=self.bot()
        bot.dispatch_update(self.update(1,'from 1:90'))
        bot.dispatch_update(self.update(2))
        bot.flush_albums(force=True)
        job=bot.jobs.get_nowait()
        self.assertEqual(len(job['items']),2)
        self.assertIn('album_error',job)
        with mock.patch.object(self.e,'make_edit') as render:
            bot.run_job(job)
        render.assert_not_called()
        self.assertIn('Resend the album',bot.send.call_args.args[1])

    def test_startup_cleanup_keeps_old_pending_workspace(self):
        bot=self.bot()
        work=self.folder/'work';work.mkdir()
        pending=bot.journal.add(dict(chat=1,text='unfinished'))
        keep=work/('job_'+pending['_queue_id']);keep.mkdir()
        stale=work/('job_'+'a'*32);stale.mkdir()
        (keep/'source.mp4').write_bytes(b'fake metadata only')
        for d in (keep,stale):
            os.utime(d,(1,1))
        # Exercise the actual Bot.run startup path, abort before any worker
        # transport or model/Telegram communication.
        cache=self.folder/'cache';cache.mkdir()
        # prune_work looks for the standard jobs.sqlite3 file under CACHE.
        cache_journal=JobJournal(cache/'jobs.sqlite3')
        record=cache_journal.add(dict(chat=1,text='unfinished'))
        keep.rename(work/('job_'+record['_queue_id']))
        keep=work/('job_'+record['_queue_id'])
        os.utime(keep,(1,1))
        bot.call=mock.Mock(return_value=None)
        with mock.patch.multiple(self.e,CACHE=cache,WORK=work), \
                mock.patch.object(self.e,'bootstrap_reference_knowledge'),mock.patch.object(self.e,'apply_crash_guard',return_value=[]), \
                mock.patch.object(self.e,'torch_safe'),mock.patch('faulthandler.enable'), \
                mock.patch.dict(sys.modules,{'torch':None,'onnxruntime':None}):
            self.assertEqual(bot.run(),1)
        bot._fh.close()
        self.assertTrue((keep/'source.mp4').exists())
        self.assertFalse(stale.exists())

    def test_capacity_promotes_old_groups_instead_of_eviction(self):
        import studio.jobs as j
        bot=self.bot()
        with mock.patch.object(j,'ALBUM_MAX_GROUPS',2):
            # Keep two open, third promotes the oldest but preserves all IDs.
            for i in range(1,4):
                bot.dispatch_update(self.update(i,group=f'group-{i}'))
            self.assertEqual(bot.jobs.qsize(),1)
            bot.flush_albums(force=True)
        jobs=[bot.jobs.get_nowait() for _ in range(3)]
        self.assertEqual([x['items'][0]['file_id'] for x in jobs],['file-1','file-2','file-3'])
        self.assertTrue(jobs[0]['album_split'])
        self.assertFalse(bot.album_pending())

    def test_failed_album_admission_stops_the_poll_before_advancing_offset(self):
        bot=self.bot()
        bot.cfg['offset']=1
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("CREATE TRIGGER reject_member BEFORE INSERT ON album_parts BEGIN SELECT RAISE(FAIL,'blocked'); END")
        def transport(method,**kw):
            if method=='getMe':
                return {'username':'fixture'}
            if method=='setMyCommands':
                return True
            if method=='getUpdates':
                if bot.call.call_count>3:
                    raise AssertionError('unexpected second poll')
                return [self.update(12)]
            raise AssertionError('unexpected transport')
        bot.call=mock.Mock(side_effect=transport)
        cache=self.folder/'runtime';cache.mkdir()
        with mock.patch.multiple(self.e,CACHE=cache,AI_MODE='off'), \
                mock.patch.object(self.e,'bootstrap_reference_knowledge'),mock.patch.object(self.e,'prune_work'), \
                mock.patch.object(bot,'recover_after_crash'), \
                mock.patch.object(self.e,'apply_crash_guard',return_value=[]),mock.patch('threading.Thread'), \
                mock.patch('faulthandler.enable'),mock.patch.dict(sys.modules,{'torch':None,'onnxruntime':None}), \
                mock.patch.dict(os.environ,EDITOR_PUBLIC_HQ='0'):
            with self.assertRaises(self.e.AlbumPersistenceError):
                bot.run()
        bot._fh.close()
        self.assertEqual(bot.cfg['offset'],1)
        self.assertFalse(bot.album_pending())
        self.assertEqual([c.args[0] for c in bot.call.call_args_list],['getMe','setMyCommands','getUpdates'])
