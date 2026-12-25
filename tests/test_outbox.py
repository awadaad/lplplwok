"""Offline checks for persistence and retries after a failed Telegram upload."""
from contextlib import closing
import hashlib
import json
import subprocess
import sys
import tempfile
import threading
import sqlite3
import unittest
from pathlib import Path
from unittest import mock

from studio.outbox import PreviewOutbox, build_review


class OutboxTests(unittest.TestCase):
    def test_persistence_backoff_and_completion(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "preview.mp4"
            source.write_bytes(b"fixture video")
            queue = PreviewOutbox(root)
            ident = queue.add(source, dict(chat=1, caption="hello", width=540, height=960, duration=8,
                                           markup={}, master="master.mp4"), now=100)
            source.unlink()
            restored = PreviewOutbox(root)
            self.assertEqual(restored.count(), 1)
            self.assertEqual(restored.due(now=129), [])
            first, = restored.due(now=130)
            self.assertEqual(first["payload"]["caption"], "hello")
            self.assertEqual(restored.path(ident).read_bytes(), b"fixture video")
            restored.defer(ident, first["attempts"], now=130)
            self.assertEqual(restored.due(now=159), [])
            self.assertEqual(restored.due(now=160)[0]["attempts"], 1)
            restored.complete(ident)
            self.assertEqual(restored.count(), 0)
            self.assertFalse(restored.path(ident).exists())

    def test_invalid_identifier_and_failed_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            queue = PreviewOutbox(folder)
            with self.assertRaises(ValueError):
                queue.path("../../other")
            with self.assertRaises(OSError):
                queue.add(Path(folder) / "missing.mp4", dict(chat=1, caption="", width=540, height=960,
                                                              duration=8, markup={}, master="master.mp4"))
            self.assertEqual(queue.count(), 0)


class BotOutboxTests(unittest.TestCase):
    def test_failed_upload_retries_after_restart_without_rerender(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.mp4"
            source.write_bytes(b"original preview")
            bot = editor.Bot.__new__(editor.Bot)
            bot.outbox = PreviewOutbox(root)
            bot.is_allowed = lambda *args: True
            bot.call = mock.Mock(return_value=None)
            bot.send = mock.Mock()
            markup = dict(inline_keyboard=[])
            self.assertFalse(bot.send_preview(1, source, "caption", 540, 960, 8, markup, "master.mp4"))
            self.assertEqual(bot.outbox.count(), 1)
            source.unlink()
            bot.outbox = PreviewOutbox(root)
            calls = []
            def upload(method, files, **kwargs):
                calls.append((method, files["video"][1].read(), kwargs))
                return {"message_id": 1}
            bot.call = mock.Mock(side_effect=upload)
            bot.retry_deliveries(now=10**12)
            self.assertEqual(bot.outbox.count(), 0)
            self.assertEqual(calls[0][0:2], ("sendVideo", b"original preview"))
            self.assertEqual((calls[0][2]["caption"], calls[0][2]["width"], calls[0][2]["height"]),
                             ("caption", 540, 960))

    def test_corrupt_pending_metadata_does_not_block_other_previews(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.mp4"
            source.write_bytes(b"preview")
            bot = editor.Bot.__new__(editor.Bot)
            bot.outbox = PreviewOutbox(root)
            bot.is_allowed = lambda *args: True
            bot.call = mock.Mock(return_value=None)
            bot.send = mock.Mock()
            bot.send_preview(1, source, "caption", 540, 960, 8, {}, "master.mp4")
            with closing(sqlite3.connect(bot.outbox.db)) as db, db:
                db.execute("INSERT INTO previews VALUES (?,?,?,?)", ("a"*32, "{", 0, 0))
            bot.call = mock.Mock(return_value={"message_id": 1})
            bot.retry_deliveries(now=10**12)
            self.assertEqual(bot.call.call_count, 1)
            self.assertEqual(bot.outbox.count(), 1)

    def test_retry_does_not_send_to_a_revoked_recipient(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.mp4"
            source.write_bytes(b"preview")
            bot = editor.Bot.__new__(editor.Bot)
            bot.outbox = PreviewOutbox(root)
            bot.is_allowed = lambda *args: False
            bot.call = mock.Mock(return_value=None)
            bot.send = mock.Mock()
            bot.send_preview(1, source, "caption", 540, 960, 8, {}, "master.mp4")
            bot.call.reset_mock()
            bot.retry_deliveries(now=10**12)
            bot.call.assert_not_called()
            self.assertEqual(bot.outbox.count(), 1)

    def test_repeated_failure_and_missing_file_are_deferred(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.mp4"
            source.write_bytes(b"preview")
            bot = editor.Bot.__new__(editor.Bot)
            bot.outbox = PreviewOutbox(root)
            bot.is_allowed = lambda *args: True
            bot.call = mock.Mock(return_value=None)
            bot.send = mock.Mock()
            bot.send_preview(1, source, "caption", 540, 960, 8, {}, "master.mp4")
            future = 10**12
            item, = bot.outbox.due(now=future)
            bot.retry_deliveries(now=future)
            self.assertEqual(bot.outbox.due(now=future), [])
            bot.outbox.path(item["id"]).unlink()
            bot.retry_deliveries(now=future+31)
            self.assertEqual(bot.outbox.count(), 1)
            self.assertEqual(bot.outbox.due(now=future+31), [])


class VerifiedReviewTests(unittest.TestCase):
    """Fake transport and non-media byte markers; real private SQLite/restart boundaries."""

    def setUp(self):
        import editor_ai as editor
        self.editor = editor
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.bot=self.new_bot()

    def new_bot(self):
        bot=self.editor.Bot.__new__(self.editor.Bot)
        bot.bot_key="123456"
        bot.cfg={"owner":1,"owner_chat":1,"chats":{}}
        bot.allowed={"1","2"}
        bot.outbox=PreviewOutbox(self.root)
        bot.send=mock.Mock(return_value=None)
        bot.call=mock.Mock(return_value=None)
        bot.is_allowed=lambda *a: a[0]==a[1] and str(a[0]) in bot.allowed
        return bot

    def result(self, ident, root=None):
        root=self.root if root is None else root
        root.mkdir(parents=True,exist_ok=True)
        source=root/(ident+".preview.mp4");source.write_bytes(("preview-"+ident).encode())
        master=root/(ident+".master.mp4");master.write_bytes(("master-"+ident).encode())
        return dict(path=str(master),preview=str(source),title="should-not-echo-title",hashtags=[],mode="montage",
                    duration=6,shots=3,music=False,sound=None,degraded=False,
                    research=dict(found=123,read=7,watched=3,summary="should-not-echo-reference-text"),
                    competition=dict(job=ident*32,winner=2,trials=2,failed_trials=[{}],revision=dict(accepted=True,time_s=2.5),
                      metrics=dict(frames=180,silent=True,intentional_silence=True,soundtrack=dict(verified=False),
                      av_length_gap_s=.002,story_lost=1,over_full_scale=0,
                      faults_s=dict(black=[],frozen=[2.5],flashcut=[],soft=[],repeat=[]))))

    def evidence(self,res,job,chat=1):
        return build_review(self.bot.bot_key,chat,job,res,(self.root,))

    @staticmethod
    def ack(message,chat=1):
        return dict(message_id=message,chat=dict(id=chat),date=12345678,video=dict(file_id="should-not-save-video-id"))

    def send(self,res,review,chat=1):
        return self.bot.send_preview(chat,res["preview"],"private caption",540,960,6,{},res["path"],review=review)

    def report(self,chat=1):
        self.bot.command(chat,{},"/review")
        return self.bot.send.call_args.args[1]

    def test_exact_verified_receipt_persists_across_process_while_live_history_is_wrong(self):
        res=self.result("a");review=self.evidence(res,"b"*32)
        self.bot.call.return_value=self.ack(41)
        self.assertTrue(self.send(res,review))
        self.assertEqual(self.bot.outbox.count(),0)
        # Read from a separate interpreter against the actual committed database;
        # production transport is never contacted and no media is decoded.
        proc=subprocess.run([sys.executable,"-c","import json,sys; from studio.outbox import PreviewOutbox; "
                             "print(json.dumps(PreviewOutbox(sys.argv[1]).latest_receipt(1,'123456')))",str(self.root)],
                             check=True,capture_output=True,text=True,timeout=10)
        receipt=json.loads(proc.stdout)
        self.assertEqual(receipt,dict(message=41,accepted=12345678,review=review))
        self.assertEqual(review["master_sha"],hashlib.sha256(Path(res["path"]).read_bytes()).hexdigest())
        self.assertEqual(review["preview_sha"],hashlib.sha256(Path(res["preview"]).read_bytes()).hexdigest())
        self.assertNotIn("should-not",proc.stdout);self.assertNotIn(str(self.root),proc.stdout)
        self.bot=self.new_bot()
        self.bot.cfg.update(last={"1":dict(path="different-edit")},outputs={"wrong":dict(chat=1,path="different-master")})
        text=self.report()
        for fragment in ("Message #41","b"*32,"slot 3; 2 completed, 1 failed", "frozen 1", "3 measured matches", "not proof it was watched"):
            self.assertIn(fragment,text)
        for fragment in ("different-edit","different-master","should-not",str(self.root)):
            self.assertNotIn(fragment,text)
        self.assertIn("verified owner",self.report(2))
        self.bot.bot_key="999"
        self.assertIn("not available",self.report())
        self.bot.call.assert_not_called()

    def test_failed_or_mismatched_response_stays_pending_and_old_retry_becomes_latest_only_after_accepted(self):
        old=self.result("a");old_review=self.evidence(old,"b"*32)
        self.bot.call.return_value=self.ack(10,chat=2)  # wrong recipient, despite truthy API result
        self.assertFalse(self.send(old,old_review));self.assertEqual(self.bot.outbox.count(),1)
        self.assertIn("not proof of delivery",self.report())
        Path(old["preview"]).unlink()
        self.bot=self.new_bot()
        self.bot.call.return_value={"message_id":10}  # incomplete acknowledgement
        self.bot.retry_deliveries(now=10**9*2)
        self.assertEqual(self.bot.outbox.count(),1);self.assertIn("not available",self.report())
        newer=self.result("c");newer_review=self.evidence(newer,"d"*32)
        self.bot.call.return_value=self.ack(12)
        self.assertTrue(self.send(newer,newer_review));self.assertIn("Message #12",self.report())
        def upload(method, files, **kwargs):
            self.assertEqual(method,"sendVideo");self.assertEqual(kwargs["chat_id"],1)
            self.assertEqual(files["video"][1].read(),b"preview-a")
            return self.ack(13)
        self.bot.call.side_effect=upload
        self.bot.retry_deliveries(now=10**9*2+31)
        self.assertEqual(self.bot.outbox.count(),0)
        latest=self.bot.outbox.latest_receipt(1,self.bot.bot_key)
        self.assertEqual(latest["review"],old_review);self.assertEqual(latest["message"],13)
        self.assertIn("b"*32,self.report())
        # A delayed local commit for a lower Telegram message ID cannot silently
        # displace the most recently acknowledged message in this chat.
        self.bot.outbox.record_delivery(1,newer_review,self.ack(11))
        self.assertIn("Message #13",self.report())

    def test_retry_atomic_rollback_and_success_only_after_commit(self):
        res=self.result("a");review=self.evidence(res,"b"*32)
        self.assertFalse(self.send(res,review))
        with closing(sqlite3.connect(self.bot.outbox.db)) as db,db:
            db.execute("CREATE TRIGGER fail_dequeue BEFORE DELETE ON previews BEGIN SELECT RAISE(ABORT,'test fault'); END")
        self.bot.call.return_value=self.ack(10)
        self.bot.retry_deliveries(now=2*10**9)
        self.bot=self.new_bot()
        self.assertEqual(self.bot.outbox.count(),1)
        self.assertIsNone(self.bot.outbox.latest_receipt(1,self.bot.bot_key))
        self.assertIn("not available",self.report())
        with closing(sqlite3.connect(self.bot.outbox.db)) as db,db:
            db.execute("DROP TRIGGER fail_dequeue")
        self.bot.call.return_value=self.ack(11)
        self.bot.retry_deliveries(now=2*10**9+31)
        self.assertEqual(self.bot.outbox.count(),0)
        self.assertEqual(self.bot.outbox.latest_receipt(1,self.bot.bot_key)["message"],11)

    def test_changed_bytes_chat_and_rotated_bot_never_fake_delivery(self):
        res=self.result("a");review=self.evidence(res,"b"*32)
        self.assertFalse(self.send(res,review))
        item,=self.bot.outbox.due(now=2*10**9)
        payload=item["payload"]
        changed=dict(payload,chat=2)
        with closing(sqlite3.connect(self.bot.outbox.db)) as db,db:
            db.execute("UPDATE previews SET payload=?",(json.dumps(changed),))
        self.bot.call.reset_mock();self.bot.call.return_value=self.ack(10,chat=2)
        self.bot.retry_deliveries(now=2*10**9)
        self.bot.call.assert_not_called();self.assertIsNone(self.bot.outbox.latest_receipt(2,self.bot.bot_key))
        with closing(sqlite3.connect(self.bot.outbox.db)) as db,db:
            db.execute("UPDATE previews SET payload=?,next_time=0",(json.dumps(payload),))
        self.bot.bot_key="999";self.bot.retry_deliveries(now=2*10**9)
        self.bot.call.assert_not_called();self.bot.bot_key="123456"
        self.bot.outbox.path(item["id"]).write_bytes(b"corrupt-preview")
        with closing(sqlite3.connect(self.bot.outbox.db)) as db,db:
            db.execute("UPDATE previews SET next_time=0")
        self.bot.retry_deliveries(now=2*10**9)
        self.bot.call.assert_not_called();self.assertIn("not available",self.report())
        self.assertEqual(self.bot.outbox.count(),1)

    def test_direct_ack_with_failed_local_receipt_is_not_represented_as_verified_or_retried(self):
        res=self.result("a");review=self.evidence(res,"b"*32)
        with closing(sqlite3.connect(self.bot.outbox.db)) as db,db:
            db.execute("CREATE TRIGGER fail_receipt BEFORE INSERT ON deliveries BEGIN SELECT RAISE(ABORT,'test fault'); END")
        self.bot.call.return_value=self.ack(10)
        self.assertTrue(self.send(res,review))  # Telegram accepted, local evidence unavailable
        self.assertEqual(self.bot.outbox.count(),0)
        self.assertIn("not available",self.report())

    def test_legacy_untracked_preview_cannot_infer_review_from_ack_or_history(self):
        res=self.result("a")
        self.assertFalse(self.send(res,None))
        self.bot.call.return_value=self.ack(10)
        self.bot.retry_deliveries(now=2*10**9)
        self.assertEqual(self.bot.outbox.count(),0)
        self.bot.cfg['last']={'1':dict(path=res['path'])}
        self.assertIn("not proof of delivery",self.report())

    def test_run_job_queued_handoff_is_not_a_review_until_real_retry_acknowledgement(self):
        from studio.jobs import JobJournal
        import queue
        e=self.editor
        work=self.root/"work";out=self.root/"edits";inbox=self.root/"input";last=self.root/"last"
        for path in (work,out,inbox,last): path.mkdir()
        bot=self.bot;bot.hq=None;bot.cancel_flag=threading.Event();bot.mark_running=mock.Mock()
        bot.journal=JobJournal(self.root/"jobs.sqlite3");bot.jobs=queue.Queue()
        job=bot.journal.add(dict(chat=1,text="6s",items=[dict(kind="local",path=str(inbox/"source.mp4"))],seed=2))
        (inbox/"source.mp4").write_bytes(b"not-media")
        bot.jobs.put(job);bot.jobs.put(None)
        def render(paths,*a,**kw):
            res=self.result("a",work/("job_"+job["_queue_id"]))
            master=out/"master.mp4";Path(res["path"]).rename(master);res["path"]=str(master)
            return res
        with mock.patch.multiple(e,WORK=work,OUT_DIR=out,INBOX=inbox,LAST=last,CACHE=self.root,LIBRARY_DIR=self.root/"library",AI_MODE="off",RUNNING_JOB=self.root/"running.json"), \
             mock.patch.object(e,"make_edit",side_effect=render) as make,mock.patch.object(e,"save_cfg"),mock.patch.object(e,"feedback_record"):
            bot.worker()
        make.assert_called_once()
        self.assertEqual(bot.outbox.count(),1)
        self.assertIn("not proof of delivery",self.report())
        self.assertFalse((work/("job_"+job["_queue_id"])).exists())
        self.bot=self.new_bot()
        self.bot.call.return_value=self.ack(31)
        self.bot.retry_deliveries(now=2*10**9)
        self.assertEqual(self.bot.outbox.count(),0)
        latest=self.bot.outbox.latest_receipt(1,self.bot.bot_key)
        self.assertEqual(latest["review"]["job"],job["_queue_id"])
        self.assertEqual(latest["review"]["trial"],"a"*32)
        self.assertEqual(latest["review"]["preview_sha"],hashlib.sha256(b"preview-a").hexdigest())
        self.assertIn("Message #31",self.report())

    def test_already_acknowledged_render_resume_does_not_send_duplicate_before_handoff_checkpoint(self):
        from studio import checkpoints
        from studio.jobs import JobJournal
        e=self.editor
        work=self.root/"work";out=self.root/"edits";inbox=self.root/"input";last=self.root/"last"
        for path in (work,out,inbox,last): path.mkdir()
        bot=self.bot;bot.hq=None;bot.cancel_flag=threading.Event();bot.mark_running=mock.Mock()
        bot.journal=JobJournal(self.root/"jobs.sqlite3")
        job=bot.journal.add(dict(chat=1,text="6s",items=[],seed=2))
        wd=work/("job_"+job["_queue_id"])
        res=self.result("a",wd)
        master=out/"master.mp4";Path(res["path"]).rename(master);res["path"]=str(master)
        res["competition"]["metrics"]["silent"]=True
        manifest=e.HERE/"SHA256SUMS"
        engine=e.VERSION+":"+hashlib.sha256((manifest if manifest.is_file() else Path(e.__file__)).read_bytes()).hexdigest()
        cp=checkpoints.Checkpoint(wd/"checkpoints",job["_queue_id"],engine)
        cp.save("rendered",checkpoints.request_key(job),dict(title="Test",result=res),[master,res["preview"]],roots=(out,wd))
        bot.call.return_value=self.ack(42)
        # Real immediate upload path commits before its caller can write the
        # preexisting handoff marker. Simulate restart at exactly that boundary.
        self.assertTrue(self.send(res,self.evidence(res,job["_queue_id"])))
        self.assertIsNone(cp.load("delivered",checkpoints.request_key(job)))
        bot=self.new_bot();bot.hq=None;bot.cancel_flag=threading.Event();bot.mark_running=mock.Mock()
        bot.journal=JobJournal(self.root/"jobs.sqlite3");bot.send_preview=mock.Mock(side_effect=AssertionError("duplicate upload"))
        with mock.patch.multiple(e,WORK=work,OUT_DIR=out,INBOX=inbox,LAST=last,CACHE=self.root,LIBRARY_DIR=self.root/"library"), \
             mock.patch.object(e,"make_edit",side_effect=AssertionError("unexpected rerender")),mock.patch.object(e,"save_cfg"):
            bot.run_job(job)
        bot.send_preview.assert_not_called();bot.call.assert_not_called()
        self.assertTrue(master.exists());self.assertEqual(bot.outbox.latest_receipt(1,bot.bot_key)["message"],42)


    def test_worker_retains_completed_checkpoint_until_durable_finish_and_restart_does_not_duplicate(self):
        import queue
        from studio import checkpoints
        from studio.jobs import JobJournal
        e=self.editor
        work=self.root/"work";out=self.root/"edits";inbox=self.root/"input";last=self.root/"last"
        for path in (work,out,inbox,last): path.mkdir()
        journal_path=self.root/"jobs.sqlite3"
        bot=self.bot;bot.hq=None;bot.cancel_flag=threading.Event();bot.mark_running=mock.Mock()
        bot.journal=JobJournal(journal_path);bot.jobs=queue.Queue()
        source=inbox/"source.mp4";source.write_bytes(b"not-media")
        job=bot.journal.add(dict(chat=1,text="6s",items=[dict(kind="local",path=str(source))],seed=2))
        wd=work/("job_"+job["_queue_id"])
        bot.jobs.put(job);bot.jobs.put(None)
        at_transport=[]
        def transport(method,**kw):
            if method=="sendVideo":
                binding=JobJournal(journal_path).preview_state(job["_queue_id"],1)
                self.assertEqual(binding["phase"],"attempted")
                self.assertEqual(binding["review"]["preview_sha"],hashlib.sha256(kw["files"]["video"][1].read()).hexdigest())
                self.assertEqual(binding["review"]["preview_dimensions"],[1280,720])
                self.assertEqual((kw["width"],kw["height"]),(1280,720))
                kw["files"]["video"][1].seek(0)
                at_transport.append(binding)
                return self.ack(77)
        bot.call.side_effect=transport
        def render(paths,*a,**kw):
            res=self.result("a",wd);master=out/"master.mp4"
            Path(res["path"]).rename(master);res["path"]=str(master)
            res.update(w=1920,h=1080,preview_geometry=dict(width=1280,height=720,
                sha256=hashlib.sha256(Path(res["preview"]).read_bytes()).hexdigest()))
            return res
        # Interrupt the real worker at its durable DELETE boundary. No
        # manufactured checkpoint restoration, network or media decoding.
        with closing(sqlite3.connect(journal_path)) as db,db:
            db.execute("CREATE TRIGGER fail_finish BEFORE DELETE ON jobs BEGIN SELECT RAISE(ABORT,'interrupted finish'); END")
        with mock.patch.multiple(e,WORK=work,OUT_DIR=out,INBOX=inbox,LAST=last,CACHE=self.root,
                                 LIBRARY_DIR=self.root/"library",AI_MODE="off",RUNNING_JOB=self.root/"running.json"), \
             mock.patch.object(e,"make_edit",side_effect=render) as make,mock.patch.object(e,"save_cfg"),mock.patch.object(e,"feedback_record"):
            with self.assertRaisesRegex(sqlite3.IntegrityError,"interrupted finish"):
                bot.worker()
        make.assert_called_once()
        self.assertEqual(len(at_transport),1)
        self.assertEqual(bot.journal.preview_state(job["_queue_id"],1),at_transport[0])
        self.assertTrue(bot.journal.contains(job["_queue_id"]))
        self.assertEqual(bot.outbox.latest_receipt(1,bot.bot_key)["message"],77)
        self.assertTrue((wd/"checkpoints"/"rendered.json").exists(),"resume evidence was deleted before the durable job commit")
        self.assertTrue((wd/"checkpoints"/"delivered.json").exists())
        with closing(sqlite3.connect(journal_path)) as db,db:
            db.execute("DROP TRIGGER fail_finish")
        restored=self.new_bot();restored.hq=None;restored.cancel_flag=threading.Event();restored.mark_running=mock.Mock()
        restored.journal=JobJournal(journal_path);restored.jobs=queue.Queue()
        restored.restore_jobs();restored.jobs.put(None)
        with mock.patch.multiple(e,WORK=work,OUT_DIR=out,INBOX=inbox,LAST=last,CACHE=self.root,
                                 LIBRARY_DIR=self.root/"library",AI_MODE="off",RUNNING_JOB=self.root/"running.json",VERSION="new-engine-fixture"), \
             mock.patch.object(e,"make_edit",side_effect=AssertionError("unexpected rerender")) as make, \
             mock.patch.object(e,"save_cfg"),mock.patch.object(e,"feedback_record"):
            restored.worker()
        make.assert_not_called();restored.call.assert_not_called()
        self.assertFalse(restored.journal.contains(job["_queue_id"]))
        self.assertEqual(restored.outbox.latest_receipt(1,restored.bot_key)["message"],77)
        self.assertFalse(wd.exists())
        self.assertTrue((out/"master.mp4").is_file());self.assertEqual(source.read_bytes(),b"not-media")


    def test_exact_journal_bound_ack_survives_engine_change_and_missing_work(self):
        import queue
        from studio.jobs import JobJournal
        e=self.editor
        work=self.root/"work";out=self.root/"edits";inbox=self.root/"input";last=self.root/"last"
        for path in (work,out,inbox,last): path.mkdir()
        journal_path=self.root/"jobs.sqlite3"
        journal=JobJournal(journal_path)
        job=journal.add(dict(chat=1,text="6s",items=[],seed=2))
        self.assertTrue(journal.claim(job["_queue_id"]))
        res=self.result("a",out)
        review=self.evidence(res,job["_queue_id"])
        journal.prepare_preview(job["_queue_id"],1,self.bot.bot_key,review)
        journal.attempt_preview(job["_queue_id"],1,self.bot.bot_key,review)
        self.bot.call.return_value=self.ack(78)
        self.assertTrue(self.send(res,review))
        Path(res["preview"]).unlink()
        self.assertFalse((work/("job_"+job["_queue_id"])).exists())
        restored=self.new_bot();restored.hq=None;restored.cancel_flag=threading.Event();restored.mark_running=mock.Mock()
        restored.journal=JobJournal(journal_path);restored.jobs=queue.Queue()
        restored.restore_jobs();restored.jobs.put(None)
        with mock.patch.multiple(e,WORK=work,OUT_DIR=out,INBOX=inbox,LAST=last,CACHE=self.root,
                                 LIBRARY_DIR=self.root/"library",AI_MODE="off",RUNNING_JOB=self.root/"running.json",
                                 VERSION="new-engine-fixture"), \
             mock.patch.object(e,"make_edit",side_effect=e.UserError("unexpected rerender")) as make, \
             mock.patch.object(e,"save_cfg"):
            restored.worker()
        make.assert_not_called();restored.call.assert_not_called()
        self.assertFalse(restored.journal.contains(job["_queue_id"]))
        self.assertEqual(restored.outbox.latest_receipt(1,restored.bot_key)["message"],78)
        self.assertEqual(Path(res["path"]).read_bytes(),b"master-a")


    def test_preview_binding_transitions_cannot_be_forged_by_generic_update_or_new_job(self):
        from studio.jobs import JobJournal
        journal=JobJournal(self.root/"jobs.sqlite3")
        job=journal.add(dict(chat=1,text="6s",items=[],seed=2));job_id=job["_queue_id"]
        review=self.evidence(self.result("a"),job_id)
        changed=self.evidence(self.result("b"),job_id)
        self.assertTrue(journal.update(dict(job,preview_delivery=dict(v=1,phase="attempted",review=review))))
        self.assertIsNone(journal.preview_state(job_id,1))
        with self.assertRaises(ValueError):journal.attempt_preview(job_id,1,self.bot.bot_key,review)
        for bad in (dict(review,chat=2),dict(review,job="c"*32),dict(review,bot="999")):
            with self.assertRaises(ValueError):journal.prepare_preview(job_id,1,self.bot.bot_key,bad)
        first=journal.prepare_preview(job_id,1,self.bot.bot_key,review)
        self.assertEqual(first["phase"],"prepared")
        with self.assertRaises(ValueError):journal.attempt_preview(job_id,1,self.bot.bot_key,changed)
        self.assertEqual(journal.preview_state(job_id,1),first)
        self.assertEqual(journal.prepare_preview(job_id,1,self.bot.bot_key,changed)["phase"],"prepared")
        attempted=journal.attempt_preview(job_id,1,self.bot.bot_key,changed)
        self.assertEqual(attempted["phase"],"attempted")
        self.assertTrue(journal.update(dict(job,text="new stage",preview_delivery=first)))
        self.assertEqual(JobJournal(journal.path).preview_state(job_id,1),attempted)
        with self.assertRaises(ValueError):journal.prepare_preview(job_id,1,self.bot.bot_key,review)
        with self.assertRaises(ValueError):journal.attempt_preview(job_id,1,self.bot.bot_key,changed)
        with self.assertRaises(ValueError):journal.preview_state(job_id,2)
        new=journal.add(dict(job,preview_delivery=attempted))
        self.assertIsNone(journal.preview_state(new["_queue_id"],1))

    def test_prepared_without_attempt_can_recover_new_engine_and_rebind_exact_new_render(self):
        from studio.jobs import JobJournal
        e=self.editor
        work=self.root/"work";out=self.root/"edits";inbox=self.root/"input";last=self.root/"last"
        for path in (work,out,inbox,last): path.mkdir()
        journal=JobJournal(self.root/"jobs.sqlite3")
        job=journal.add(dict(chat=1,text="6s",items=[],seed=2));job_id=job["_queue_id"]
        prior=self.evidence(self.result("a",out),job_id)
        journal.prepare_preview(job_id,1,self.bot.bot_key,prior)
        restored=self.new_bot();restored.hq=None;restored.cancel_flag=threading.Event();restored.mark_running=mock.Mock()
        restored.journal=JobJournal(journal.path)
        saved=restored.journal.recover()[0]
        wd=work/("job_"+job_id)
        def render(paths,*a,**kw):
            res=self.result("b",wd);master=out/"new-master.mp4"
            Path(res["path"]).rename(master);res["path"]=str(master)
            return res
        at_send=[]
        def transport(method,**kw):
            if method=="sendVideo":
                state=journal.preview_state(job_id,1)
                self.assertEqual(state["phase"],"attempted")
                self.assertNotEqual(state["review"],prior)
                self.assertEqual(state["review"]["master_sha"],hashlib.sha256(b"master-b").hexdigest())
                self.assertEqual(state["review"]["preview_sha"],hashlib.sha256(b"preview-b").hexdigest())
                at_send.append(state)
                return self.ack(79)
        restored.call.side_effect=transport
        with mock.patch.multiple(e,WORK=work,OUT_DIR=out,INBOX=inbox,LAST=last,CACHE=self.root,
                                 LIBRARY_DIR=self.root/"library",AI_MODE="off",VERSION="new-engine-fixture"), \
             mock.patch.object(e,"make_edit",side_effect=render) as make,mock.patch.object(e,"save_cfg"),mock.patch.object(e,"feedback_record"):
            restored.run_job(saved)
        make.assert_called_once();self.assertEqual(len(at_send),1)
        self.assertEqual(restored.outbox.latest_receipt(1,restored.bot_key)["review"],at_send[0]["review"])
        self.assertNotIn("previous preview upload was attempted",str(restored.send.call_args_list))

    def test_matching_pending_retry_is_preserved_and_corrupt_pending_never_claims_delivery(self):
        from studio.jobs import JobJournal
        e=self.editor
        journal=JobJournal(self.root/"jobs.sqlite3")
        job=journal.add(dict(chat=1,text="6s",items=[],seed=2));job_id=job["_queue_id"]
        res=self.result("a");review=self.evidence(res,job_id)
        journal.prepare_preview(job_id,1,self.bot.bot_key,review);journal.attempt_preview(job_id,1,self.bot.bot_key,review)
        self.assertFalse(self.send(res,review))
        item,=self.bot.outbox.due(now=2*10**9)
        for corrupt in (False,True):
            with self.subTest(corrupt=corrupt):
                restored=self.new_bot();restored.journal=JobJournal(journal.path)
                if corrupt:restored.outbox.path(item["id"]).write_bytes(b"corrupt-private-marker")
                with mock.patch.object(e,"make_edit",side_effect=AssertionError("unexpected rerender")) as make:
                    restored.run_job(restored.journal.recover()[0])
                make.assert_not_called();restored.call.assert_not_called();self.assertEqual(restored.outbox.count(),1)
                self.assertIsNone(restored.outbox.latest_receipt(1,restored.bot_key))
                text=restored.send.call_args.args[1]
                self.assertIn("won't automatically resend" if corrupt else "delivery is not yet confirmed",text)

    def test_unrelated_or_mismatched_asset_receipt_never_confirms_attempted_job(self):
        from studio.jobs import JobJournal
        e=self.editor
        journal=JobJournal(self.root/"jobs.sqlite3")
        job=journal.add(dict(chat=1,text="6s",items=[],seed=2));job_id=job["_queue_id"]
        expected=self.evidence(self.result("a"),job_id)
        journal.prepare_preview(job_id,1,self.bot.bot_key,expected);journal.attempt_preview(job_id,1,self.bot.bot_key,expected)
        wrong=self.evidence(self.result("b"),job_id)
        for message,bad in enumerate((wrong,dict(expected,chat=2),dict(expected,job="c"*32),dict(expected,bot="999")),80):
            self.bot.outbox.record_delivery(bad["chat"],bad,self.ack(message,bad["chat"]))
        self.assertFalse(self.bot.outbox.has_receipt(1,expected))
        restored=self.new_bot();restored.journal=JobJournal(journal.path)
        with mock.patch.object(e,"make_edit",side_effect=AssertionError("unexpected rerender")) as make:
            restored.run_job(restored.journal.recover()[0])
        make.assert_not_called();restored.call.assert_not_called()
        self.assertIn("no matching verified acknowledgement",restored.send.call_args.args[1])
        self.assertIn("won't automatically resend",restored.send.call_args.args[1])
        # The exact review JSON alone is not receipt proof if persisted positive
        # Telegram acknowledgement fields have become invalid.
        self.bot.outbox.record_delivery(1,expected,self.ack(99))
        with closing(sqlite3.connect(self.bot.outbox.db)) as db,db:
            db.execute("UPDATE deliveries SET accepted=0 WHERE message=99")
        self.assertFalse(self.bot.outbox.has_receipt(1,expected))

    def test_failed_attempt_commit_remains_prepared_and_never_opens_transport(self):
        from studio.jobs import JobJournal
        e=self.editor
        work=self.root/"work";out=self.root/"edits";inbox=self.root/"input";last=self.root/"last"
        for path in (work,out,inbox,last): path.mkdir()
        bot=self.bot;bot.hq=None;bot.cancel_flag=threading.Event();bot.mark_running=mock.Mock()
        bot.journal=JobJournal(self.root/"jobs.sqlite3")
        job=bot.journal.add(dict(chat=1,text="6s",items=[],seed=2));job_id=job["_queue_id"];wd=work/("job_"+job_id)
        def render(paths,*a,**kw):
            res=self.result("a",wd);master=out/"master.mp4"
            Path(res["path"]).rename(master);res["path"]=str(master)
            return res
        with closing(sqlite3.connect(bot.journal.path)) as db,db:
            db.execute("CREATE TRIGGER fail_attempt BEFORE UPDATE ON jobs WHEN json_extract(NEW.payload,'$.preview_delivery.phase')='attempted' BEGIN SELECT RAISE(ABORT,'test attempted fault'); END")
        with mock.patch.multiple(e,WORK=work,OUT_DIR=out,INBOX=inbox,LAST=last,CACHE=self.root,
                                 LIBRARY_DIR=self.root/"library",AI_MODE="off"), \
             mock.patch.object(e,"make_edit",side_effect=render),mock.patch.object(e,"save_cfg"),mock.patch.object(e,"feedback_record"):
            bot.run_job(job)
        bot.call.assert_not_called();self.assertEqual(bot.outbox.count(),0)
        self.assertEqual(bot.journal.preview_state(job_id,1)["phase"],"prepared")
        self.assertIn("No preview was sent",bot.send.call_args.args[1])
        self.assertTrue((out/"master.mp4").is_file())


    def test_preview_or_master_mutation_after_preparation_does_not_mark_attempted(self):
        from studio.jobs import JobJournal
        e=self.editor
        work=self.root/"work";out=self.root/"edits";inbox=self.root/"input";last=self.root/"last"
        for path in (work,out,inbox,last): path.mkdir()
        for mutate in ("master","preview"):
            with self.subTest(mutate=mutate):
                bot=self.new_bot();bot.hq=None;bot.cancel_flag=threading.Event();bot.mark_running=mock.Mock()
                bot.journal=JobJournal(self.root/"jobs.sqlite3")
                job=bot.journal.add(dict(chat=1,text="6s",items=[],seed=2));job_id=job["_queue_id"];wd=work/("job_"+job_id)
                def render(paths,*a,**kw):
                    res=self.result("a",wd);master=out/(job_id+".mp4")
                    Path(res["path"]).rename(master);res["path"]=str(master)
                    return res
                real_send=bot.send_preview
                def change_before_transport(chat,source,caption,width,height,duration,markup,master,**kw):
                    self.assertEqual(bot.journal.preview_state(job_id,1)["phase"],"prepared")
                    Path(master if mutate=="master" else source).write_bytes(b"changed fixture")
                    return real_send(chat,source,caption,width,height,duration,markup,master,**kw)
                bot.send_preview=change_before_transport
                with mock.patch.multiple(e,WORK=work,OUT_DIR=out,INBOX=inbox,LAST=last,CACHE=self.root,
                                         LIBRARY_DIR=self.root/"library",AI_MODE="off"), \
                     mock.patch.object(e,"make_edit",side_effect=render),mock.patch.object(e,"save_cfg"),mock.patch.object(e,"feedback_record"):
                    bot.run_job(job)
                bot.call.assert_not_called();self.assertEqual(bot.outbox.count(),0)
                self.assertEqual(bot.journal.preview_state(job_id,1)["phase"],"prepared")
                self.assertNotIn("previous preview upload was attempted",str(bot.send.call_args_list))


    def test_optional_required_story_receipt_preserves_old_shape_and_labels_unknown(self):
        from studio.outbox import valid_review
        old=self.result("a");legacy=self.evidence(old,"b"*32)
        self.assertNotIn("required_story",legacy)
        self.assertTrue(valid_review(legacy))
        self.bot.call.return_value=self.ack(100)
        self.assertTrue(self.send(old,legacy))
        old_text=self.report()
        self.assertNotIn("Requested narrative anchor evidence",old_text)
        self.assertIn("story/chronology warnings 1",old_text)
        new=self.result("c")
        evidence=dict(narrative_requested=True,chronology_requested=True,status="not_directed",
                      anchors_required=3,anchors_verified=0,unverified_checks=3,impulses_required=0,
                      impulses_verified=0,chronology_status="unverified")
        new["competition"]["metrics"].update(story_lost=0,required_story_evidence=evidence)
        review=self.evidence(new,"d"*32)
        self.assertEqual(review["required_story"],evidence)
        self.assertTrue(valid_review(review))
        self.assertFalse(valid_review(dict(review,required_story=dict(evidence,private_brief="must-not-save"))))
        self.bot.call.return_value=self.ack(101)
        self.assertTrue(self.send(new,review))
        self.bot=self.new_bot()
        report=self.report()
        self.assertIn("story/chronology warnings 0",report)  # measured losses, not a success claim
        self.assertIn("Requested narrative anchor evidence: 0/3 verified; 3 required checks unverified.",report)
        self.assertIn("Requested chronology: unverified",report)
        self.assertNotIn("should-not",report)
        self.assertEqual(self.bot.outbox.latest_receipt(1,"123456")["review"],review)


    def test_bound_preview_dimensions_persist_and_tampered_retry_metadata_cannot_send(self):
        from studio import checkpoints
        from studio.outbox import valid_review,preview_payload_matches
        res=self.result("a");res.update(w=1920,h=1080,preview_geometry=dict(width=1280,height=720,
            sha256=hashlib.sha256(Path(res["preview"]).read_bytes()).hexdigest()))
        self.assertEqual(checkpoints.result_summary(res)["preview_geometry"],res["preview_geometry"])
        review=self.evidence(res,"b"*32)
        self.assertTrue(valid_review(review));self.assertEqual(review["preview_dimensions"],[1280,720])
        self.assertFalse(valid_review(dict(review,preview_dimensions=[True,720])))
        with self.assertRaises(ValueError):
            self.evidence(dict(res,preview_geometry=dict(res["preview_geometry"],sha256="0"*64)),"b"*32)
        legacy=self.evidence(dict(self.result("c")),"c"*32)
        self.assertNotIn("preview_dimensions",legacy);self.assertTrue(valid_review(legacy))
        # Old bug sends HQ dimensions as preview dimensions. New receipt
        # refuses the mismatched metadata before transport or queueing.
        self.assertFalse(self.bot.send_preview(1,res["preview"],"caption",1920,1080,6,{},res["path"],review=review))
        self.bot.call.assert_not_called();self.assertEqual(self.bot.outbox.count(),0)
        expected_bytes=Path(res["preview"]).read_bytes()
        self.assertFalse(self.bot.send_preview(1,res["preview"],"caption",1280,720,6,{},res["path"],review=review))
        item,=self.bot.outbox.due(now=10**12)
        self.assertEqual(item["review"],review);self.assertTrue(preview_payload_matches(item["payload"],review))
        Path(res["preview"]).unlink()
        bot=self.new_bot()
        # Tamper the persisted payload separately from exact verified bytes
        # and original review: neither retry nor durable handoff is valid.
        with closing(sqlite3.connect(bot.outbox.db)) as db,db:
            db.execute("UPDATE previews SET payload=? WHERE id=?",(json.dumps(dict(item["payload"],width=1920,height=1080)),item["id"]))
        bot.retry_deliveries(now=10**12);bot.call.assert_not_called()
        self.assertEqual(bot.outbox.count(),1)
        self.assertFalse(bot.outbox.has_pending_review(1,review))
        with closing(sqlite3.connect(bot.outbox.db)) as db,db:
            db.execute("UPDATE previews SET payload=?,next_time=0 WHERE id=?",(json.dumps(item["payload"]),item["id"]))
        received=[]
        def upload(method,files,**kw):
            received.append((method,files["video"][1].read(),kw["width"],kw["height"]))
            return self.ack(999)
        bot.call.side_effect=upload;bot.retry_deliveries(now=10**12)
        self.assertEqual(received,[("sendVideo",expected_bytes,1280,720)])
        self.assertEqual(bot.outbox.count(),0)
        self.assertEqual(bot.outbox.latest_receipt(1,bot.bot_key)["review"],review)


if __name__ == "__main__":
    unittest.main()
