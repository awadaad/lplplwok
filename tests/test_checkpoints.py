"""Private stage checkpoint integrity and restart/delivery behavior."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest import mock
from studio import checkpoints
from studio.jobs import JobJournal


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.job=dict(_queue_id="a"*32,chat=1,text="edit",items=[],seed=4)
        self.key=checkpoints.request_key(self.job)
        self.cp=checkpoints.Checkpoint(self.home/"cp",self.job["_queue_id"],"engine")

    def test_source_stage_binds_request_engine_and_exact_bytes(self):
        f=self.home/"video.mp4";f.write_bytes(b"input")
        self.cp.save("sources",self.key,dict(paths=[str(f)],title="ref"),[f],roots=(self.home,))
        self.assertIsNotNone(self.cp.load("sources",self.key,roots=(self.home,)))
        self.assertIsNone(self.cp.load("sources",checkpoints.request_key(dict(self.job,text="different")),roots=(self.home,)))
        other=checkpoints.Checkpoint(self.home/"cp",self.job["_queue_id"],"new-engine")
        self.assertIsNone(other.load("sources",self.key,roots=(self.home,)))
        f.write_bytes(b"INPUT")
        self.assertIsNone(self.cp.load("sources",self.key,roots=(self.home,)))

    def test_request_key_binds_snapshot_and_origin_without_changing_legacy_key(self):
        legacy_payload={k:self.job.get(k) for k in ("_queue_id","chat","text","items","paths","seed")}
        old=hashlib.sha256(json.dumps(legacy_payload,sort_keys=True,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()
        self.assertEqual(self.key,old)
        job=dict(self.job,settings_snapshot=dict(v=1,length=12),
                 remake_context=dict(title="Original",name="A"))
        frozen=checkpoints.request_key(job)
        self.assertNotEqual(frozen,self.key)
        self.assertNotEqual(frozen,checkpoints.request_key(dict(job,settings_snapshot=dict(v=1,length=40))))
        self.assertNotEqual(frozen,checkpoints.request_key(dict(job,remake_context=dict(title="Other",name="B"))))

    def test_render_metadata_cannot_reference_unverified_file(self):
        master=self.home/"master.mp4";preview=self.home/"preview.mp4"
        master.write_bytes(b"master");preview.write_bytes(b"preview")
        self.cp.save("rendered",self.key,dict(result=dict(path=str(master),preview=str(preview))),
                     [master,preview],roots=(self.home,))
        self.assertIsNotNone(self.cp.load("rendered",self.key,roots=(self.home,)))
        record=self.cp.path("rendered")
        data=json.loads(record.read_text())
        data["payload"]["result"]["path"]=str(self.home/"unverified.mp4")
        record.write_text(json.dumps(data))
        self.assertIsNone(self.cp.load("rendered",self.key,roots=(self.home,)))

    def test_preserve_local_original_and_copy_temp_sources(self):
        source=self.home/"original.mp4";source.write_bytes(b"original")
        work=self.home/"work";work.mkdir()
        clip=work/"original.mp4";clip.write_bytes(b"temporary")
        kept=checkpoints.preserve_sources([source,clip],work,self.home/"last")
        self.assertEqual(Path(kept[0]),source.resolve())
        self.assertEqual(source.read_bytes(),b"original")
        self.assertEqual(Path(kept[1]).read_bytes(),b"temporary")
        self.assertTrue(clip.exists())

    def test_prune_does_not_remove_pending_job_workspace(self):
        import editor_ai as e
        work=self.home/"work";work.mkdir()
        j=JobJournal(self.home/"jobs.sqlite3")
        job=j.add(dict(chat=1,text="edit"))
        pending=work/("job_"+job["_queue_id"]);pending.mkdir()
        stale=work/("job_"+"b"*32);stale.mkdir()
        for p in (pending,stale): os.utime(p,(1,1))
        with mock.patch.object(e,"WORK",work),mock.patch.object(e,"CACHE",self.home):
            e.prune_work()
        self.assertTrue(pending.exists())
        self.assertFalse(stale.exists())

    def test_render_resume_does_not_rerender_or_redownload(self):
        import editor_ai as e
        data=self.home/"data"; data.mkdir()
        work=data/"work";work.mkdir();out=data/"edits";out.mkdir()
        inbox=data/"input";inbox.mkdir();last=data/"last";last.mkdir()
        durable=JobJournal(data/"jobs.sqlite3")
        job=durable.add(dict(chat=1,text="6s",items=[],seed=2))
        wd=work/("job_"+job["_queue_id"]);wd.mkdir()
        manifest=e.HERE/"SHA256SUMS"
        engine=e.VERSION+":"+hashlib.sha256((manifest if manifest.is_file() else Path(e.__file__)).read_bytes()).hexdigest()
        cp=checkpoints.Checkpoint(wd/"checkpoints",job["_queue_id"],engine)
        master=out/"master.mp4";master.write_bytes(b"master")
        preview=wd/"preview.mp4";preview.write_bytes(b"preview")
        result=dict(path=str(master),preview=str(preview),title="Test",hashtags=[],mode="montage",duration=6,shots=3,
                    music=False,sound=None,research=dict(shot=.6,bpm=None,bw=None,song="metadata only"),
                    source_review=[dict(input=0,speech_evidence="unavailable"),dict(input=1,speech_evidence="no recognized words")],
                    competition=dict(winner=0,trials=2,metrics=dict(silent=True),job="trial"),degraded=True)
        cp.save("rendered",checkpoints.request_key(job),dict(title="Test",result=result),[master,preview],roots=(out,wd))
        bot=e.Bot.__new__(e.Bot)
        bot.cfg={"chats":{}}
        bot.cancel_flag=threading.Event()
        bot.send=mock.Mock(return_value=None);bot.call=mock.Mock();bot.mark_running=mock.Mock()
        bot.hq=None;bot.is_allowed=lambda *a:True;bot.outbox=mock.Mock();bot.outbox.contains_master.return_value=False
        bot.send_preview=mock.Mock(return_value=True)
        bot.journal=durable
        with mock.patch.multiple(e,WORK=work,OUT_DIR=out,INBOX=inbox,LAST=last,CACHE=data,LIBRARY_DIR=data/"library"), \
             mock.patch.object(e,"make_edit",side_effect=AssertionError("unexpected rerender")), \
             mock.patch.object(e,"save_cfg"),mock.patch.object(e,"feedback_record"):
            bot.run_job(job)
        bot.send_preview.assert_called_once()
        self.assertEqual(bot.send_preview.call_args.args[1],str(preview))
        self.assertIn("Speech-derived timing unverified on 1 input(s)",bot.send_preview.call_args.args[2])
        self.assertTrue(master.exists())
        # Simulated restart after an acknowledged delivery but before the
        # journal cleanup boundary. Do not send the same preview again.
        wd.mkdir(exist_ok=True)
        preview.write_bytes(b"preview")
        cp=checkpoints.Checkpoint(wd/"checkpoints",job["_queue_id"],engine)
        key=checkpoints.request_key(job)
        cp.save("rendered",key,dict(title="Test",result=result),[master,preview],roots=(out,wd))
        cp.save("delivered",key,dict(master=str(master)),[])
        with mock.patch.multiple(e,WORK=work,OUT_DIR=out,INBOX=inbox,LAST=last,CACHE=data,LIBRARY_DIR=data/"library"), \
             mock.patch.object(e,"make_edit",side_effect=AssertionError("unexpected rerender")), \
             mock.patch.object(e,"save_cfg"):
            bot.run_job(job)
        bot.send_preview.assert_called_once()

    def test_rendered_snapshot_can_deliver_even_if_saved_upload_disappears(self):
        import editor_ai as e
        data=self.home/"data"; data.mkdir()
        work=data/"work";work.mkdir();out=data/"edits";out.mkdir()
        inbox=data/"input";inbox.mkdir();last=data/"last";last.mkdir()
        durable=JobJournal(data/"jobs.sqlite3")
        # A completed verified render should not need its original soundtrack
        # file again. These byte markers are never decoded as media.
        snapshot=dict(e.DEFAULTS,v=1,ai=False,music_upload="music_1_0123456789abcdef.ogg",
                      music_upload_sha256="a"*64,music_unavailable=False)
        job=durable.add(dict(chat=1,text="6s",items=[],seed=2,settings_snapshot=snapshot))
        wd=work/("job_"+job["_queue_id"]);wd.mkdir()
        manifest=e.HERE/"SHA256SUMS"
        engine=e.VERSION+":"+hashlib.sha256(manifest.read_bytes()).hexdigest()
        cp=checkpoints.Checkpoint(wd/"checkpoints",job["_queue_id"],engine)
        master=out/"master.mp4";master.write_bytes(b"master")
        preview=wd/"preview.mp4";preview.write_bytes(b"preview")
        result=dict(path=str(master),preview=str(preview),title="Test",hashtags=[],mode="montage",duration=6,shots=3,
                    music=False,sound=None,research=dict(shot=.6,bpm=None,bw=None,song="metadata only"),
                    competition=dict(winner=0,trials=2,metrics=dict(silent=True),job="trial"),degraded=True)
        cp.save("rendered",checkpoints.request_key(job),dict(title="Test",result=result),[master,preview],roots=(out,wd))
        bot=e.Bot.__new__(e.Bot)
        bot.cfg={"chats":{}}
        bot.cancel_flag=threading.Event()
        bot.send=mock.Mock(return_value=None);bot.call=mock.Mock();bot.mark_running=mock.Mock()
        bot.hq=None;bot.is_allowed=lambda *a:True;bot.outbox=mock.Mock();bot.outbox.contains_master.return_value=False
        def delivery(chat, source, *args, review=None):
            self.assertTrue(preview.samefile(source))
            self.assertIsNone(review)  # Legacy fixture has no verified bot identity.
            return True
        bot.send_preview=mock.Mock(side_effect=delivery)
        bot.journal=durable
        with mock.patch.multiple(e,WORK=work,OUT_DIR=out,INBOX=inbox,LAST=last,CACHE=data,LIBRARY_DIR=data/"library"), \
             mock.patch.object(e,"make_edit",side_effect=AssertionError("unexpected rerender")), \
             mock.patch.object(e,"save_cfg"),mock.patch.object(e,"feedback_record"):
            bot.run_job(job)
        bot.send_preview.assert_called_once()
        self.assertTrue(master.exists())

    def test_source_stage_resume_reuses_verified_download_and_preserves_input(self):
        import editor_ai as e
        data=self.home/"data"; data.mkdir()
        work=data/"work";work.mkdir();out=data/"edits";out.mkdir()
        inbox=data/"input";inbox.mkdir();last=data/"last";last.mkdir()
        durable=JobJournal(data/"jobs.sqlite3")
        job=durable.add(dict(chat=1,text="6s",items=[dict(kind="tg",name="source.mp4",file_id="fixture")],seed=2))
        wd=work/("job_"+job["_queue_id"]); (wd/"src").mkdir(parents=True)
        source=wd/"src"/"source.mp4";source.write_bytes(b"fixture")
        manifest=e.HERE/"SHA256SUMS"
        engine=e.VERSION+":"+hashlib.sha256((manifest if manifest.is_file() else Path(e.__file__)).read_bytes()).hexdigest()
        cp=checkpoints.Checkpoint(wd/"checkpoints",job["_queue_id"],engine)
        cp.save("sources",checkpoints.request_key(job),dict(paths=[str(source)],title="source",
                local_subject=False,src_meta={}),[source],roots=(wd/"src",))
        bot=e.Bot.__new__(e.Bot)
        bot.cfg={"chats":{}}
        bot.cancel_flag=threading.Event()
        bot.send=mock.Mock(return_value=None);bot.call=mock.Mock();bot.mark_running=mock.Mock();bot.download=mock.Mock(side_effect=AssertionError)
        bot.hq=None;bot.is_allowed=lambda *a:True;bot.outbox=mock.Mock();bot.outbox.contains_master.return_value=False
        bot.send_preview=mock.Mock(return_value=True)
        bot.journal=durable
        def render(paths,*a,**kw):
            self.assertEqual(paths,[str(source)])
            master=out/"master.mp4";master.write_bytes(b"master")
            preview=wd/"preview.mp4";preview.write_bytes(b"preview")
            return dict(path=str(master),preview=str(preview),title="Test",hashtags=[],mode="montage",
                        duration=6,shots=3,music=False,sound=None,
                        competition=dict(winner=0,trials=1,metrics=dict(silent=True),job="trial"),degraded=True)
        with mock.patch.multiple(e,WORK=work,OUT_DIR=out,INBOX=inbox,LAST=last,CACHE=data,LIBRARY_DIR=data/"library",AI_MODE="off"), \
             mock.patch.object(e,"make_edit",side_effect=render) as make, \
             mock.patch.object(e,"save_cfg"),mock.patch.object(e,"feedback_record"):
            bot.run_job(job)
        make.assert_called_once()
        bot.download.assert_not_called()
        bot.send_preview.assert_called_once()
        self.assertEqual(Path(bot.cfg["last"]["1"]["paths"][0]).read_bytes(),b"fixture")

    def test_delivered_receipt_and_pending_outbox_are_distinct(self):
        from studio.outbox import PreviewOutbox
        self.cp.save("delivered",self.key,dict(master="master"),[])
        self.assertEqual(self.cp.load("delivered",self.key),dict(master="master"))
        outbox=PreviewOutbox(self.home/"outbox")
        preview=self.home/"preview.mp4";preview.write_bytes(b"preview")
        ident=outbox.add(preview,dict(chat=1,caption="",width=360,height=640,duration=6,markup={},master="master"))
        self.assertTrue(outbox.contains_master(1,"master"))
        self.assertFalse(outbox.contains_master(2,"master"))
        outbox.complete(ident)
        self.assertFalse(outbox.contains_master(1,"master"))

    def test_revoked_recipient_is_not_sent_saved_preview(self):
        import editor_ai as e
        bot=e.Bot.__new__(e.Bot)
        bot.is_allowed=lambda *a:False
        bot.send=mock.Mock()
        with mock.patch.object(e,"make_edit",side_effect=AssertionError):
            bot.run_job(dict(chat=1,text="edit"))
        bot.send.assert_not_called()


class CandidateCheckpointTests(unittest.TestCase):
    def setUp(self):
        import numpy as np
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.work=self.root/"job";self.work.mkdir()
        self.src=self.root/"input.mp4";self.src.write_bytes(b"source")
        self.song=self.root/"recording.wav";self.song.write_bytes(b"authorized recording")
        self.cp=checkpoints.Checkpoint(self.work/"checkpoints","a"*32,"engine")
        self.ref=np.zeros((48000,2),np.float32)  # silent test fixture, no synthetic music
        self.trial=self.work/"trial_0";self.trial.mkdir()
        self.master=self.trial/"candidate.mp4";self.master.write_bytes(b"decoded-test master")
        self.result=dict(path=str(self.master),fps=30,duration=1.,mode="montage",music=True,
            sound={"title":"recording"},pace=.5,timeline=[],qc={"notes":[]},w=360,h=640,
            _music_path=str(self.song),_reference=self.ref,_revise=lambda _:None,
            excerpt=dict(start_sample=4,samples=len(self.ref),sha256=hashlib.sha256(self.ref.tobytes()).hexdigest()))
        self.proposal={"pace":"fast"}

    def store(self,opts=None,allowed=None,explicit=True):
        return checkpoints.CandidateStore(self.cp,"request",self.work,[self.src],opts or {"length":1},4,
                "subject",self.song if explicit else None,[self.song] if allowed is None else allowed,{"EDITOR_AI":"off"})

    def test_exact_record_recovery_with_fresh_authorized_reference_and_preview(self):
        store=self.store()
        store.save(0,self.result,self.proposal)
        loader=mock.Mock(return_value=self.ref)
        preview=mock.Mock(return_value="preview")
        restored,proposal=self.store().load(0,loader,preview)
        self.assertEqual(proposal,self.proposal)
        loader.assert_called_once_with(str(self.song.resolve()),4,48000)
        self.assertIsNone(restored["_revise"])
        self.assertEqual(restored["_preview"](restored["path"]),"preview")
        self.assertEqual(preview.call_args.args[1],self.trial.resolve())
        data=self.cp.path("candidate_0").read_text()
        self.assertNotIn("_reference",data)
        self.assertNotIn("_revise",data)
        self.assertIsNone(self.store(opts={"length":2}).load(0,loader,preview))
        wrong=self.ref.copy();wrong[0,0]=1
        self.assertIsNone(store.load(0,lambda *_:wrong,preview))
        self.master.write_bytes(b"tamper")
        self.assertIsNone(store.load(0,loader,preview))

    def test_changed_source_song_or_revoked_local_access_blocks_reuse(self):
        store=self.store(explicit=False)
        store.save(0,self.result,self.proposal)
        loader=mock.Mock(return_value=self.ref)
        self.assertIsNone(self.store(allowed=[],explicit=False).load(0,loader,lambda *_:None))
        self.song.write_bytes(b"changed recording")
        self.assertIsNone(store.load(0,loader,lambda *_:None))
        self.song.write_bytes(b"authorized recording")
        self.src.write_bytes(b"changed source")
        self.assertIsNone(self.store(explicit=False).load(0,loader,lambda *_:None))
        loader.assert_not_called()
