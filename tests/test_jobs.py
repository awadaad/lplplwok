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

    def test_cancel_during_local_inference_stops_at_response_and_status_shows_actual_wait(self):
        import time
        import requests
        from test_ai_requests import response
        e=self.editor
        first=self.submit(name="Current job")
        second=self.submit(name="Next job")
        entered,release=threading.Event(),threading.Event()
        first_calls=[];completed=[]
        def post(_url,**kw):
            body=kw['json']
            content=body['messages'][0]['content']
            if 'FIRST_PRIVATE_PROMPT' in content:
                first_calls.append(1)
                if len(first_calls)==1:
                    entered.set()
                    if not release.wait(8): raise OSError('fixture timed out')
                    # No valid final; normally retries with larger budget.
                    return response(thinking='PRIVATE_DRAFT_SENTINEL',done='length')
            return response('{"valid":true}',tokens=100)
        def work(job):
            job['stage']='Planning local edit'
            prompt='FIRST_PRIVATE_PROMPT' if job is first else 'NEXT_PRIVATE_PROMPT'
            value=e.ai_json(prompt,['PRIVATE_IMAGE_SENTINEL'])
            completed.append((job['_queue_id'],value))
        with mock.patch.object(e,'AI',dict(ok=True,model='qwen3-vl:8b',fails=0)), \
             mock.patch.object(requests,'post',side_effect=post):
            worker=self.start_worker(work)
            self.addCleanup(release.set)
            try:
                self.assertTrue(entered.wait(3))
                self.request('/status')
                status1=self.bot.send.call_args.args[1]
                time.sleep(1.1)
                self.request('/status')
                status2=self.bot.send.call_args.args[1]
                self.request('/cancel '+first['_queue_id'])
                self.request('/status')
                cancelling=self.bot.send.call_args.args[1]
                # Other/background callers must not inherit this job's cancel.
                self.assertEqual(e.ai_json('UNRELATED_REQUEST',optional=True),{'valid':True})
            finally:
                release.set()
                self.bot.jobs.put(None)
                worker.join(8)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(first_calls),1,'cancelled edit retried the model after its safe response boundary')
        self.assertEqual(completed,[(second['_queue_id'],{'valid':True})])
        self.assertIn('Local AI visual request 1/2',status1)
        self.assertIn('Local AI visual request 1/2',status2)
        import re
        def seconds(text):
            match=re.search(r"waited (\d+):(\d{2})",text)
            self.assertIsNotNone(match)
            return int(match.group(1))*60+int(match.group(2))
        self.assertGreaterEqual(seconds(status2)-seconds(status1),1)
        self.assertIn('progress unknown',status2)
        self.assertIn('Cancellation requested',cancelling)
        self.assertIn('Local AI visual request 1/2',cancelling)
        for secret in ('FIRST_PRIVATE_PROMPT','PRIVATE_DRAFT_SENTINEL','PRIVATE_IMAGE_SENTINEL'):
            self.assertNotIn(secret,status1+status2+cancelling)
        self.assertEqual(self.bot.journal.pending(),[])
        self.kill.assert_not_called()
        self.request('/status')
        self.assertNotIn('Local AI visual request',self.bot.send.call_args.args[1])

    def test_inference_wait_is_visible_in_real_running_edit_heartbeat(self):
        import requests
        from test_ai_requests import response
        e=self.editor
        source=self.folder/'local-source.mp4';source.write_bytes(b'local metadata marker; never decoded')
        work=self.folder/'work';work.mkdir();inbox=self.folder/'inbox';inbox.mkdir()
        job=self.bot.journal.add(dict(chat=1,text='edit',paths=[str(source)],items=[],seed=4))
        self.bot.jobs.put(job)
        self.bot.send=mock.Mock(return_value={'message_id':7})
        entered,heartbeat,release=threading.Event(),threading.Event(),threading.Event()
        messages=[]
        def edit(chat,mid,text):
            messages.append((chat,mid,text))
            if 'Local AI visual request 1/2' in text:
                heartbeat.set()
            return True
        self.bot.edit=mock.Mock(side_effect=edit)
        def infer(*args,**kwargs):
            entered.set()
            if not release.wait(8): raise OSError('fixture timed out')
            return response('{"valid":true}',tokens=100)
        def render(paths,opts,progress,wd,**kwargs):
            progress('Planning local edit',frac=.5,stage=True)
            self.assertEqual(e.ai_json('HEARTBEAT_PRIVATE_PROMPT',['PRIVATE_IMAGE']),{'valid':True})
            raise e.UserError('controlled stop before rendering')
        self.bot.is_allowed=lambda *a:True
        with mock.patch.multiple(e,WORK=work,INBOX=inbox,LAST=self.folder/'last',LIBRARY_DIR=self.folder/'library',
                                 OUT_DIR=self.folder/'out',CACHE=self.folder,AI_MODE='off'), \
             mock.patch.object(e,'AI',dict(ok=True,model='qwen3-vl:8b',fails=0)), \
             mock.patch.object(e,'save_cfg'),mock.patch.object(e,'make_edit',side_effect=render), \
             mock.patch.object(requests,'post',side_effect=infer):
            worker=self.start_worker(self.bot.run_job)
            self.addCleanup(release.set)
            try:
                self.assertTrue(entered.wait(4),'model request did not start')
                self.assertTrue(heartbeat.wait(4),'real reporter did not show an in-flight model request')
                chat,mid,text=messages[-1]
                self.assertEqual((chat,mid),(1,7))
                self.assertIn('progress unknown',text)
                self.assertIn('Elapsed ',text)
                self.assertNotIn('HEARTBEAT_PRIVATE_PROMPT',text)
                self.assertNotIn('PRIVATE_IMAGE',text)
                self.assertNotIn('%',text)
            finally:
                release.set();self.bot.jobs.put(None);worker.join(8)
        self.assertFalse(worker.is_alive())
        self.assertEqual(self.bot.journal.pending(),[])

    def test_running_cancel_interrupts_only_exact_native_job_child_and_keeps_other_jobs(self):
        e=self.editor
        first=self.submit(name="Native blocked fixture")
        cancelled_waiting=self.submit(name="Cancel waiting")
        next_job=self.submit(name="Keep next")
        entered=threading.Event();first_done=threading.Event();next_done=threading.Event()
        children=[];helpers=[];outputs=[]
        # A harmless sleeping Python subprocess stands in for a blocked
        # native executable. No actual footage, model, or user process.
        cmd=[sys.executable,'-I','-c','import time;time.sleep(30)']
        unrelated=subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        def cleanup_unrelated():
            if unrelated.poll() is None:unrelated.kill()
            unrelated.wait(timeout=5)
        self.addCleanup(cleanup_unrelated)
        def work(job):
            if job['_queue_id']==first['_queue_id']:
                # Explicit alternate-executable calls are not native-media
                # ownership, even if a test uses the same harmless binary.
                helper=e.subprocess.Popen(cmd,executable=sys.executable,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                helpers.append(helper)
                with e.subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as child:
                    children.append(child);entered.set();child.wait()
                first_done.set()
                if self.bot.cancel_flag.is_set():raise e.Cancelled()
            else:
                r=e.sh([sys.executable,'-I','-c','print("next retained")'],timeout=5)
                self.assertEqual(r.returncode,0);outputs.append(job['_queue_id']);next_done.set()
        with mock.patch.object(e,'FFMPEG',sys.executable):
            worker=self.start_worker(work)
            try:
                self.assertTrue(entered.wait(5))
                child,=children
                self.request('/cancel '+cancelled_waiting['_queue_id'])
                self.assertFalse(self.bot.journal.contains(cancelled_waiting['_queue_id']))
                self.assertIsNone(child.poll());self.assertIsNone(unrelated.poll());self.assertIsNone(helpers[0].poll())
                kill=child.kill
                def committed_signal():
                    # Observe the actual reopened durable row at signal time.
                    self.assertFalse(JobJournal(self.bot.journal.path).contains(first['_queue_id']))
                    kill()
                with mock.patch.object(child,'kill',side_effect=committed_signal) as signal:
                    self.request('/cancel '+first['_queue_id'])
                    self.assertTrue(first_done.wait(3),'native child remained blocked after durable running cancellation')
                    self.assertTrue(signal.called)
                self.assertIsNotNone(child.returncode);self.assertIsNone(unrelated.poll());self.assertIsNone(helpers[0].poll())
                self.assertTrue(next_done.wait(5));self.assertEqual(outputs,[next_job['_queue_id']])
                self.assertFalse(self.bot.journal.contains(first['_queue_id']))
                self.kill.assert_not_called()
            finally:
                for child in children+helpers:
                    if child.poll() is None:child.kill()
                    child.wait(timeout=5)
                self.bot.jobs.put(None);worker.join(5)
        self.assertFalse(worker.is_alive());self.assertEqual(self.bot.journal.pending(),[])
        self.assertFalse(self.bot.cancel_flag.is_set())

    def test_cancel_between_native_spawn_and_registration_reaps_exact_child(self):
        e=self.editor
        job=self.submit(name="Spawn race")
        spawned,allow_registration=threading.Event(),threading.Event()
        children=[];after=[]
        real_class=e._TrackedPopen.__bases__[0];launch=real_class.__init__
        cmd=[sys.executable,'-I','-c','import time;time.sleep(30)']
        def delayed_init(child,*a,**kw):
            launch(child,*a,**kw)
            if a and a[0]==cmd:
                children.append(child);spawned.set();allow_registration.wait(8)
        def work(item):
            e.sh(cmd,timeout=30)
            after.append(item['_queue_id'])
        with mock.patch.object(e,'FFMPEG',sys.executable),mock.patch.object(real_class,'__init__',delayed_init):
            worker=self.start_worker(work)
            try:
                self.assertTrue(spawned.wait(5))
                child,=children
                # The actual child exists but the tracked constructor is
                # paused before it can register the exact handle.
                with self.bot.job_lock():
                    self.assertEqual(self.bot._worker_ai_activity['media_children'],set())
                self.request('/cancel '+job['_queue_id'])
                self.assertFalse(JobJournal(self.bot.journal.path).contains(job['_queue_id']))
                self.assertIsNone(child.poll())
                allow_registration.set();self.bot.jobs.put(None);worker.join(5)
                self.assertFalse(worker.is_alive(),'late registered child remained blocked')
                self.assertIsNotNone(child.returncode);self.assertEqual(after,[])
                self.assertIn('Job cancelled',str(self.bot.send.call_args_list))
            finally:
                allow_registration.set()
                for child in children:
                    if child.poll() is None:child.kill()
                    child.wait(timeout=5)
                self.bot.jobs.put(None);worker.join(5)
        self.kill.assert_not_called();self.assertEqual(self.bot.journal.pending(),[])

    def test_blocked_native_sh_reports_cancelled_and_never_uses_ended_child_output(self):
        import time
        e=self.editor
        job=self.submit(name="Blocked probe fixture")
        ready=self.folder/'probe-ready';consumed=[]
        code=f'from pathlib import Path;import time;Path({str(ready)!r}).touch();time.sleep(30)'
        def work(item):
            result=e.sh([sys.executable,'-I','-c',code],timeout=30)
            consumed.append(result.returncode)
        with mock.patch.object(e,'FFPROBE',sys.executable):
            worker=self.start_worker(work)
            try:
                until=time.monotonic()+5
                while not ready.exists() and time.monotonic()<until:time.sleep(.01)
                self.assertTrue(ready.exists())
                with self.bot.job_lock():
                    child,=self.bot._worker_ai_activity['media_children']
                self.request('/cancel '+job['_queue_id']);self.bot.jobs.put(None);worker.join(5)
                self.assertFalse(worker.is_alive());self.assertIsNotNone(child.returncode)
                self.assertEqual(consumed,[]);self.assertIn('Job cancelled',str(self.bot.send.call_args_list))
                self.assertNotIn('Edit stopped during',str(self.bot.send.call_args_list))
            finally:
                if 'child' not in locals():
                    with self.bot.job_lock():
                        activity=self.bot._worker_ai_activity or {}
                        cleanup=tuple(activity.get('media_children',()))
                else:cleanup=(child,)
                for process in cleanup:
                    if process.poll() is None:process.kill()
                    process.wait(timeout=5)
                self.bot.jobs.put(None);worker.join(5)
        self.kill.assert_not_called()

    def test_native_render_failure_after_durable_cancel_is_reported_as_cancelled_not_error(self):
        e=self.editor
        source=self.folder/'local-source.mp4';source.write_bytes(b'fixture-only-no-media')
        job=self.bot.journal.add(dict(chat=1,text='6s',items=[dict(kind='local',path=str(source))],seed=2))
        self.bot.jobs.put(job);self.bot.jobs.put(None);self.bot.send=mock.Mock(return_value=None);self.bot.hq=None
        entered=threading.Event();children=[]
        def render(*a,**kw):
            with e.subprocess.Popen([sys.executable,'-I','-c','import time;time.sleep(30)'],stderr=subprocess.DEVNULL) as child:
                children.append(child);entered.set();child.wait()
            raise RuntimeError('fixture native pipe broke after cancellation')
        with mock.patch.multiple(e,WORK=self.folder/'work',OUT_DIR=self.folder/'out',INBOX=self.folder,
                                 LAST=self.folder/'last',CACHE=self.folder,LIBRARY_DIR=self.folder/'library',
                                 AI_MODE='off',FFMPEG=sys.executable),mock.patch.object(e,'make_edit',side_effect=render), \
             mock.patch.object(e,'save_cfg'):
            worker=threading.Thread(target=self.bot.worker,daemon=True);worker.start()
            try:
                self.assertTrue(entered.wait(5))
                self.request('/cancel '+job['_queue_id']);worker.join(5)
                self.assertFalse(worker.is_alive());self.assertEqual(len(children),1)
                self.assertIsNotNone(children[0].returncode)
                notices=str(self.bot.send.call_args_list)
                self.assertIn('Edit cancelled',notices);self.assertNotIn('Edit stopped',notices)
                self.assertNotIn('native pipe broke',notices);self.assertNotIn('error_site',self.bot.chat_cfg(1))
            finally:
                for child in children:
                    if child.poll() is None:child.kill()
                    child.wait(timeout=5)
                self.bot.jobs.put(None);worker.join(5)
        self.kill.assert_not_called();self.assertEqual(self.bot.journal.pending(),[])
        self.assertEqual(source.read_bytes(),b'fixture-only-no-media')

    def test_cancelled_worker_reaps_abandoned_native_handle_and_does_not_spawn_again(self):
        e=self.editor
        job=self.submit(name="Abandoned native reader")
        next_job=self.submit(name="Next native fixture")
        entered=threading.Event();children=[];activity_seen=[];outputs=[]
        forbidden=self.folder/'forbidden-post-cancel-spawn'
        def work(item):
            if item['_queue_id']==job['_queue_id']:
                # Simulate an interrupted direct reader which leaves its
                # handle to the worker's cancellation cleanup, without wait().
                child=e.subprocess.Popen([sys.executable,'-I','-c','import time;time.sleep(30)'],stderr=subprocess.DEVNULL)
                children.append(child);activity_seen.append(e._WORKER_AI.activity)
                entered.set();self.bot.cancel_flag.wait(5)
                e.sh([sys.executable,'-I','-c',f'from pathlib import Path;Path({str(forbidden)!r}).touch()'],timeout=5)
                outputs.append('incorrect post-cancel subprocess')
            else:
                outputs.append(item['_queue_id'])
        with mock.patch.object(e,'FFMPEG',sys.executable):
            worker=self.start_worker(work)
            try:
                self.assertTrue(entered.wait(5))
                self.request('/cancel '+job['_queue_id']);self.bot.jobs.put(None);worker.join(5)
                self.assertFalse(worker.is_alive());self.assertEqual(outputs,[next_job['_queue_id']])
                self.assertFalse(forbidden.exists());self.assertIsNotNone(children[0].returncode)
                self.assertEqual(activity_seen[0]['media_children'],set())
                self.assertIn('Job cancelled',str(self.bot.send.call_args_list))
            finally:
                for child in children:
                    if child.poll() is None:child.kill()
                    child.wait(timeout=5)
                self.bot.jobs.put(None);worker.join(5)
        self.kill.assert_not_called();self.assertEqual(self.bot.journal.pending(),[])

    def test_cancelled_album_native_reference_read_does_not_log_false_failure_or_continue_members(self):
        import time
        e=self.editor
        job=self.bot.journal.add(dict(chat=1,text='reference',album_action='reference',
            items=[dict(kind='tg',name='first.mp4',file_id='first-fixture'),dict(kind='tg',name='second.mp4',file_id='second-fixture')],seed=2))
        self.bot.jobs.put(job);self.bot.jobs.put(None);self.bot.send=mock.Mock(return_value=None)
        ready=self.folder/'album-ready';downloaded=[];consumed=[]
        def download(ident,path):
            downloaded.append(ident);path.write_bytes(b'local-marker-not-media');return path
        self.bot.download=download
        def measure(*a,**kw):
            code=f'from pathlib import Path;import time;Path({str(ready)!r}).touch();time.sleep(30)'
            e.sh([sys.executable,'-I','-c',code],timeout=30)
            consumed.append('invalid reference')
            return {}
        with mock.patch.multiple(e,CACHE=self.folder,WORK=self.folder/'work',FFMPEG=sys.executable), \
             mock.patch.object(e,'measure_clip',side_effect=measure),mock.patch.object(self.bot,'absorb_ref') as absorb:
            worker=threading.Thread(target=self.bot.worker,daemon=True);worker.start()
            try:
                until=time.monotonic()+5
                while not ready.exists() and time.monotonic()<until:time.sleep(.01)
                self.assertTrue(ready.exists())
                with self.bot.job_lock():child,=self.bot._worker_ai_activity['media_children']
                self.request('/cancel '+job['_queue_id']);worker.join(5)
                self.assertFalse(worker.is_alive());self.assertIsNotNone(child.returncode)
                self.assertEqual(downloaded,['first-fixture']);self.assertEqual(consumed,[]);absorb.assert_not_called()
                notices=str(self.bot.send.call_args_list)
                self.assertIn('Job cancelled',notices);self.assertNotIn("Couldn't study",notices)
                self.assertEqual(self.bot.journal.pending(),[])
            finally:
                if 'child' not in locals():
                    with self.bot.job_lock():cleanup=tuple((self.bot._worker_ai_activity or {}).get('media_children',()))
                else:cleanup=(child,)
                for process in cleanup:
                    if process.poll() is None:process.kill()
                    process.wait(timeout=5)
                self.bot.jobs.put(None);worker.join(5)
        self.kill.assert_not_called()

    def test_cancelled_native_frame_read_is_not_reported_as_empty_decoding(self):
        import time
        e=self.editor
        job=self.submit(name="Blocked frame reader")
        ready=self.folder/'reader-ready';frames=[];completed=[]
        original=e._TrackedPopen
        code=f'from pathlib import Path;import time;Path({str(ready)!r}).touch();time.sleep(30)'
        def substitute(cmd,*a,**kw):
            if cmd[0]==sys.executable and '-pix_fmt' in cmd:
                cmd=[sys.executable,'-I','-c',code]
            return original(cmd,*a,**kw)
        def work(item):
            frames.extend(e.ffmpeg_frames('fixture-never-read',16,16));completed.append(True)
        with mock.patch.object(e,'FFMPEG',sys.executable),mock.patch.object(e.subprocess,'Popen',side_effect=substitute):
            worker=self.start_worker(work)
            try:
                until=time.monotonic()+5
                while not ready.exists() and time.monotonic()<until:time.sleep(.01)
                self.assertTrue(ready.exists())
                with self.bot.job_lock():child,=self.bot._worker_ai_activity['media_children']
                self.request('/cancel '+job['_queue_id']);self.bot.jobs.put(None);worker.join(5)
                self.assertFalse(worker.is_alive());self.assertIsNotNone(child.returncode)
                self.assertEqual(frames,[]);self.assertEqual(completed,[])
                self.assertIn('Job cancelled',str(self.bot.send.call_args_list))
            finally:
                if 'child' not in locals():
                    with self.bot.job_lock():cleanup=tuple((self.bot._worker_ai_activity or {}).get('media_children',()))
                else:cleanup=(child,)
                for process in cleanup:
                    if process.poll() is None:process.kill()
                    process.wait(timeout=5)
                self.bot.jobs.put(None);worker.join(5)
        self.kill.assert_not_called()

    def test_unreapable_cancelled_native_handle_fails_closed_before_next_job(self):
        e=self.editor
        first=self.submit(name="Unreapable fixture")
        next_job=self.submit(name="Waiting preserved")
        entered=threading.Event();errors=[];processed=[]
        # Only a synthetic process handle models an OS terminate/wait failure.
        child=mock.Mock();child.poll.return_value=None;child.kill.side_effect=OSError('fixture kill fault')
        child.wait.side_effect=subprocess.TimeoutExpired('fixture',5)
        def work(item):
            processed.append(item['_queue_id'])
            if item['_queue_id']==first['_queue_id']:
                with self.bot.job_lock():e._WORKER_AI.activity['media_children'].add(child)
                entered.set();self.bot.cancel_flag.wait(5);raise e.Cancelled()
        self.bot.run_job=work
        def run():
            try:self.bot.worker()
            except RuntimeError as err:errors.append(str(err))
        worker=threading.Thread(target=run,daemon=True);worker.start()
        try:
            self.assertTrue(entered.wait(5));self.request('/cancel '+first['_queue_id']);worker.join(5)
            self.assertFalse(worker.is_alive());self.assertEqual(processed,[first['_queue_id']])
            self.assertEqual(errors,['Cancelled native media child not reaped'])
            self.assertTrue(child.kill.called);child.wait.assert_called_once()
            self.assertEqual([j['_queue_id'] for j in JobJournal(self.bot.journal.path).pending()],[next_job['_queue_id']])
            self.assertIn('could not be verified stopped',str(self.bot.send.call_args_list))
            self.kill.assert_not_called()
        finally:self.bot.jobs.put(None);worker.join(5)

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
            committed = dict(job)
            job["stage"] = "render"
            bot.mark_running(job, "render")
            bot.recover_after_crash()
            bot.restore_jobs()
            self.assertEqual(bot.jobs.qsize(), 1)
            self.assertEqual(bot.jobs.get_nowait(), committed)
            self.assertEqual(json.loads(editor.CRASH_GUARD.read_text())["last_stage"],"render")
            bot.journal.finish(job["_queue_id"])
            bot.mark_running(job, "render")
            bot.recover_after_crash()
            bot.restore_jobs()
            self.assertTrue(bot.jobs.empty())

    def test_legacy_marker_without_job_id_still_recovers_one_copy(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as folder, \
             mock.patch.object(editor,"RUNNING_JOB",Path(folder)/"running.json"), \
             mock.patch.object(editor,"CRASH_GUARD",Path(folder)/"guard.json"), \
             mock.patch.object(editor,"CACHE",Path(folder)),mock.patch.object(editor,"apply_crash_guard"):
            bot=editor.Bot.__new__(editor.Bot)
            bot.cfg={"chats":{}};bot.jobs=queue.Queue();bot.send=mock.Mock()
            bot.journal=JobJournal(Path(folder)/"jobs.sqlite3")
            bot.mark_running(dict(chat=1,text="legacy",items=[]),"render")
            bot.recover_after_crash()
            bot.recover_after_crash()
            bot.restore_jobs()
            self.assertEqual(bot.jobs.qsize(),1)
            restored=bot.jobs.get_nowait()
            self.assertEqual(restored["text"],"legacy")
            self.assertTrue(bot.journal.contains(restored["_queue_id"]))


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

    def test_promoted_album_retains_snapshot_after_setting_change_and_restart(self):
        first=self.bot()
        first.chat_cfg(1)['length']=16
        first.dispatch_update(self.update(1,'fast'))
        first.dispatch_update(self.update(2))
        first.flush_albums(force=True)
        admitted=first.jobs.get_nowait()
        self.assertEqual(admitted['settings_snapshot']['length'],16)
        first.chat_cfg(1)['length']=45
        cold=self.bot()
        cold.chat_cfg(1)['length']=45
        cold.restore_jobs()
        cold.dispatch_update(self.update(1,'fast'))
        cold.dispatch_update(self.update(2))
        cold.flush_albums(force=True)
        self.assertEqual(cold.jobs.qsize(),1)
        self.assertEqual(cold.jobs.get_nowait(),admitted)
        fresh=cold.build_job(1,[],'new edit',seed=3)
        self.assertEqual(fresh['settings_snapshot']['length'],45)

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

    def test_process_kill_after_album_commit_does_not_replay_completed_member(self):
        # The diagnostic running marker is written BEFORE learning each member;
        # the journal commits progress AFTER learning. Kill at that exact gap.
        first=self.bot()
        first.dispatch_update(self.update(1,'ref'))
        first.dispatch_update(self.update(2))
        first.flush_albums(force=True)
        admitted=first.jobs.get_nowait()
        script="""from pathlib import Path
import sys,time,threading
import editor_ai as e
b=e.Bot.__new__(e.Bot)
b.cfg={'owner':1,'owner_chat':1,'chats':{}};b.allowed=set();b.pair_code=None
b.journal=e.JobJournal(Path(sys.argv[1]));b.cancel_flag=threading.Event()
b.send=lambda *a,**k:None
b.learn_reference=lambda chat,item:None  # no media, just the completed member boundary
job=b.journal.pending()[0]
assert b.journal.claim(job['_queue_id'])
update=b.journal.update
def persist(job):
    ok=update(job)
    assert ok and job['album_done']==1
    print('COMMITTED',flush=True)
    time.sleep(60)
    return ok
b.journal.update=persist
b.run_job(job)
"""
        data=self.folder/'data'
        env=dict(os.environ,EDITOR_DATA=str(data),EDITOR_AI='off',EDITOR_VISION='off',
                 PYTHONPATH=str(Path(__file__).resolve().parents[1]))
        proc=subprocess.Popen([sys.executable,'-c',script,str(self.path)],env=env,stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE,text=True)
        ready=threading.Event()
        def read():
            for line in proc.stdout:
                if line.strip()=='COMMITTED':
                    ready.set()
                    return
        reader=threading.Thread(target=read,daemon=True);reader.start()
        try:
            self.assertTrue(ready.wait(15),"album member did not commit")
        finally:
            proc.kill();proc.communicate(timeout=10);reader.join(2)
        cache=data/'.editor_cache'
        marker=cache/'running_job.json'
        self.assertEqual(json.loads(marker.read_text(encoding='utf-8'))['job'].get('album_done',0),0)
        self.assertEqual(JobJournal(self.path).pending()[0]['album_done'],1)
        restarted=self.bot()
        with mock.patch.object(self.e,'RUNNING_JOB',marker), \
             mock.patch.object(self.e,'CRASH_GUARD',cache/'guard.json'), \
             mock.patch.object(self.e,'CACHE',cache),mock.patch.object(self.e,'apply_crash_guard'):
            restarted.recover_after_crash()
            restarted.restore_jobs()
            job=restarted.jobs.get_nowait()
            self.assertEqual(job['_queue_id'],admitted['_queue_id'])
            self.assertEqual(job['album_done'],1)
            self.assertTrue(restarted.journal.claim(job['_queue_id']))
            restarted.learn_reference=mock.Mock()
            restarted.run_job(job)
            self.assertEqual([x.args[1]['file_id'] for x in restarted.learn_reference.call_args_list],['file-2'])
            self.assertEqual(restarted.journal.pending()[0]['album_done'],2)
            self.assertTrue(restarted.jobs.empty())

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

    def test_failed_ordinary_admission_does_not_ack_even_if_warning_unavailable(self):
        bot=self.bot()
        bot.cfg['offset']=1
        # A plain video (not an album) exercises normal enqueue/submit_job.
        update=self.update(12,'8s fast')
        del update['message']['media_group_id']
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("CREATE TRIGGER reject_job BEFORE INSERT ON jobs BEGIN SELECT RAISE(FAIL,'blocked'); END")
        polls=[]
        class StopPoll(BaseException):
            pass
        def transport(method,**kw):
            if method=='getMe': return {'username':'fixture'}
            if method=='setMyCommands': return True
            if method=='getUpdates':
                polls.append(kw.get('offset'))
                if len(polls)>1: raise StopPoll()
                return [update]
            raise AssertionError('unexpected transport')
        bot.call=mock.Mock(side_effect=transport)
        bot.send=mock.Mock(return_value=None)  # Telegram warning not acknowledged.
        cache=self.folder/'runtime';cache.mkdir()
        with mock.patch.multiple(self.e,CACHE=cache,AI_MODE='off'), \
                mock.patch.object(self.e,'bootstrap_reference_knowledge'),mock.patch.object(self.e,'prune_work'), \
                mock.patch.object(bot,'recover_after_crash'), \
                mock.patch.object(self.e,'apply_crash_guard',return_value=[]),mock.patch('threading.Thread'), \
                mock.patch('faulthandler.enable'),mock.patch.dict(sys.modules,{'torch':None,'onnxruntime':None}), \
                mock.patch.dict(os.environ,EDITOR_PUBLIC_HQ='0'):
            try:
                with self.assertRaises(self.e.JobPersistenceError):
                    bot.run()
            finally:
                bot._fh.close()
        # The old implementation polled a second time with offset=13 although
        # the update had never entered the durable queue.
        self.assertEqual(polls,[1])
        self.assertEqual(bot.cfg['offset'],1)
        self.assertEqual(bot.journal.pending(),[])
        self.assertTrue(bot.jobs.empty())
        self.assertTrue(any('could not save' in str(c.args[1]).lower() for c in bot.send.call_args_list))
        with closing(sqlite3.connect(self.path)) as db,db:
            self.assertEqual(db.execute('SELECT count(*) FROM accepted').fetchone()[0],0)
            db.execute('DROP TRIGGER reject_job')
        restarted=self.bot()
        restarted.dispatch_update(update)
        restarted.dispatch_update(update)
        self.assertEqual(restarted.jobs.qsize(),1)
        queued=restarted.jobs.get_nowait()
        self.assertEqual(queued['items'][0]['file_id'],'file-12')
        self.assertEqual(queued['text'],'8s fast')
        self.assertEqual(restarted.journal.pending(),[queued])

    def test_uncertain_ordinary_commit_restarts_exactly_once_even_if_warning_raises(self):
        bot=self.bot()
        update=self.update(12,'8s fast')
        del update['message']['media_group_id']
        commit=bot.journal.add
        def uncertain(*args,**kwargs):
            self.assertIsNotNone(commit(*args,**kwargs))
            raise OSError('simulated lost commit confirmation')
        with mock.patch.object(bot.journal,'add',side_effect=uncertain), \
             mock.patch.object(bot,'send',side_effect=OSError('warning transport unavailable')):
            with self.assertRaises(self.e.JobPersistenceError):
                bot.dispatch_update(update)
        self.assertTrue(bot.jobs.empty())
        committed=JobJournal(self.path).pending()
        self.assertEqual(len(committed),1)
        restarted=self.bot()
        restarted.restore_jobs()
        restarted.dispatch_update(update)
        self.assertEqual(restarted.jobs.qsize(),1)
        self.assertEqual(restarted.jobs.get_nowait(),committed[0])
        self.assertEqual(restarted.journal.pending(),committed)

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
