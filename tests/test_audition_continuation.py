"""Pure local-catalog and automatic-route controls, not actual media."""
import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from types import SimpleNamespace
import numpy as np

import editor_ai as editor
from studio import picker,competition,checkpoints


class AuditionContinuationTests(unittest.TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.library=self.home/"music-library"
        self.library.mkdir()
        self.rows=[(self.library/f"r{i:02}.wav",
                   dict(title=f"r{i:02}",artist="",tags=[],source="authorized local library",
                        filename=f"r{i:02}.wav")) for i in range(32)]
        self.enterContext(mock.patch.dict(os.environ,EDITOR_MUSIC_LIBRARY=str(self.library)))
        self.attempted=[]
        self.messages=[]
        self.outcome={}
        self.good=None

    @staticmethod
    def fingerprint(path):
        return hashlib.sha256(("metadata only "+str(path)).encode()).hexdigest()

    def prepare(self,path,seconds):
        self.attempted.append(path)
        if path!=self.good:
            return None
        return dict(path=str(path),dur=60.,bpm=110.,period=.5,rms=np.full(120,-20.),
                    beats_abs=np.arange(0.,60.,.5),strength_abs=np.full(120,.8),
                    downbeats_abs=np.array([]),phrases_abs=np.array([]),drop_abs=None,acc=None)

    def call(self,**kwargs):
        return picker.pick(self.home,self.home,"Central Cee edit",.5,None,[],30.,[],False,
                           self.prepare,editor.track_fit,{},self.messages.append,7,outcome=self.outcome,**kwargs)

    def test_actual_picker_continues_after_twenty_failed_distinct_candidates(self):
        with mock.patch.object(picker,"inventory",return_value=self.rows), \
             mock.patch.object(picker,"fingerprint",side_effect=self.fingerprint) as hashed:
            self.assertEqual(self.call(),(None,None))
            initial=set(self.attempted[:20])
            self.assertEqual(len(initial),20)
            self.assertEqual(set(self.attempted),{p for p,_ in self.rows})
            self.assertEqual(self.outcome,dict(status="exhausted",indexed=32,checked=32,auditioned=32))
            self.good=next(p for p,r in self.rows if p not in initial)
            self.attempted.clear();hashed.reset_mock()
            mus,sound=self.call()
            self.assertEqual(Path(mus["path"]),self.good)
            self.assertEqual(sound["id"],self.fingerprint(self.good))
            self.assertEqual(sound["section"],0.)
            self.assertEqual(len(sound["auditions"]),32)
            self.assertEqual(sum(r.get("selected",False) for r in sound["auditions"]),1)
            self.assertEqual(len(set(self.attempted)),32)
            self.assertEqual(hashed.call_count,32)
            self.assertEqual(self.outcome["status"],"selected")

    def test_valid_initial_batch_keeps_previous_budget_and_order(self):
        self.good=self.rows[0][0]
        with mock.patch.object(picker,"inventory",return_value=self.rows), \
             mock.patch.object(picker,"fingerprint",side_effect=self.fingerprint):
            mus,sound=self.call()
        self.assertEqual(Path(mus["path"]),self.good)
        self.assertEqual(len(self.attempted),20)
        self.assertEqual(len(sound["auditions"]),20)
        self.assertEqual(self.outcome["checked"],20)

    def test_missing_empty_and_exhausted_diagnostics_are_distinct(self):
        self.library.rmdir()
        self.assertEqual(self.call(),(None,None))
        self.assertEqual(self.outcome["status"],"library-missing")
        self.assertIn("add recordings",picker.search_failure_reason(self.outcome))
        self.library.mkdir()
        self.assertEqual(self.call(),(None,None))
        self.assertEqual(self.outcome["status"],"no-eligible-files")
        self.assertIn("no eligible local audio files",picker.search_failure_reason(self.outcome))
        with mock.patch.object(picker,"inventory",return_value=self.rows), \
             mock.patch.object(picker,"fingerprint",side_effect=self.fingerprint):
            self.assertEqual(self.call(),(None,None))
        self.assertEqual(self.outcome["status"],"exhausted")
        self.assertIn("32 distinct",picker.search_failure_reason(self.outcome))

    def test_unreadable_catalog_is_not_reported_as_empty_or_complete_quality_search(self):
        def unreadable_inventory(root,*,check,errors):
            errors.append("PermissionError")
            return []
        with mock.patch.object(picker,"inventory",side_effect=unreadable_inventory):
            self.assertEqual(self.call(),(None,None))
        self.assertEqual(self.outcome["status"],"library-error")
        self.assertIn("could not be completely read",picker.search_failure_reason(self.outcome))
        self.outcome.clear()
        with mock.patch.object(picker,"inventory",return_value=self.rows), \
                mock.patch.object(picker,"fingerprint",side_effect=PermissionError("inert read failure")):
            self.assertEqual(self.call(),(None,None))
        self.assertEqual(self.outcome["auditioned"],0)
        self.assertEqual(self.outcome["unreadable_entries"],32)
        self.assertIn("32 catalog entries could not be read",picker.search_failure_reason(self.outcome))

    def test_cancellation_between_batches_propagates(self):
        def cancel():
            if len(self.attempted)>=20:
                raise editor.Cancelled()
        with mock.patch.object(picker,"inventory",return_value=self.rows), \
             mock.patch.object(picker,"fingerprint",side_effect=self.fingerprint):
            with self.assertRaises(editor.Cancelled):
                self.call(cancel_check=cancel)
        self.assertEqual(len(self.attempted),20)
        self.assertFalse(any("exhausting" in m for m in self.messages))

    def test_expired_or_mid_search_deadline_is_partial_not_exhaustion(self):
        with mock.patch.object(picker.time,"monotonic",side_effect=lambda:2. if len(self.attempted)>=20 else 0.), \
             mock.patch.object(picker,"inventory",return_value=self.rows), \
             mock.patch.object(picker,"fingerprint",side_effect=self.fingerprint):
            self.assertEqual(self.call(deadline=1.),(None,None))
        self.assertEqual(len(self.attempted),20)
        self.assertEqual(self.outcome["status"],"deadline")
        self.assertIn("incomplete",picker.search_failure_reason(self.outcome))
        self.assertFalse(any("exhausting" in m for m in self.messages))

    def test_full_catalog_is_not_silently_truncated_at_five_thousand(self):
        names=[f"r{i:05}.wav" for i in range(5001)]
        with mock.patch.object(picker.os,"walk",return_value=[(str(self.library),[],names)]), \
             mock.patch.object(Path,"is_dir",return_value=True), \
             mock.patch.object(Path,"is_symlink",return_value=False), \
             mock.patch.object(Path,"is_file",lambda p:p.suffix==".wav"), \
             mock.patch.object(Path,"stat",return_value=SimpleNamespace(st_size=1)):
            rows=picker.inventory(self.library)
        self.assertEqual(len(rows),5001)
        self.assertEqual(rows[-1][0].name,"r05000.wav")

    def test_optional_research_failure_does_not_block_local_auto_pick(self):
        self.good=self.rows[0][0]
        options=dict(inspire=True,pace="normal",_music_brief="Central Cee edit")
        self.assertNotIn("song",options)
        def progress(text,**kw):
            self.messages.append(text)
        with mock.patch.object(picker,"inventory",return_value=self.rows), \
             mock.patch.object(picker,"fingerprint",side_effect=self.fingerprint), \
             mock.patch.object(editor,"research_tracks",side_effect=ValueError("inert malformed index")), \
             mock.patch.object(editor,"prepare_music",side_effect=lambda p,L,**kw:self.prepare(p,L)), \
             mock.patch.object(editor,"CACHE",self.home):
            music,sound=editor.automatic_music(options,"Central Cee",dict(_category="rap",shot=1.),
                      [dict(motion=np.ones(4))],None,30.,self.home,7,progress)
        self.assertIsNotNone(music)
        self.assertEqual(sound["id"],self.fingerprint(self.good))
        self.assertEqual(options["_soundtrack_search"]["research_status"],"unavailable")
        self.assertEqual(options["_soundtrack_search"]["status"],"selected")
        self.assertTrue(any("Continuing with authorized local recordings" in m for m in self.messages))


class RequiredSoundtrackStatusTests(unittest.TestCase):
    def scenario(self,options,status,intentional):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            calls=[]
            def render(srcs,settings,progress,work,**kw):
                calls.append(settings.get("automusic"))
                work.mkdir()
                kw["out_path"].write_bytes(b"inert master fixture")
                return dict(path=str(kw["out_path"]),mode="montage",music=False,
                    soundtrack_search=dict(status=status,auditioned=20),
                    timeline=[],pace=.5,excerpt={},intentional_silence=intentional,ai=False)
            m=dict(soundtrack=dict(verified=False),watch=dict(joins=[],weak=None,mean_cost=.1),
                   faults_s={k:[] for k in ("black","frozen","flashcut","soft","repeat")},
                   frames=1800,silent=True,intentional_silence=intentional,
                   av_length_gap_s=0,video_error_s=0,over_full_scale=0,near_static_s=[])
            with mock.patch.dict(os.environ,EDITOR_CANDIDATES="1",EDITOR_REPAIR="0"), \
                 mock.patch.object(competition,"inspect_render",return_value=m), \
                 mock.patch.object(competition,"refresh"):
                res=competition.compete(render,None,root,root,[],dict(ai=False,pace="normal",preview=False,**options),
                                         None,root,meta_title="Central Cee edit")
        return calls,res

    def test_missing_older_automusic_default_is_required_and_reason_survives(self):
        # The renderer ignores None and uses DEFAULTS. The competition
        # must not accidentally interpret the same queued setting as off.
        for status in ("library-missing","no-eligible-files","library-error","exhausted","deadline","error"):
            with self.subTest(status=status):
                calls,res=self.scenario({"automusic":None},status,False)
                self.assertEqual(calls,[True])
                self.assertTrue(res["degraded"])
                self.assertTrue(res["competition"]["metrics"]["soundtrack_required"])
                self.assertEqual(res["competition"]["metrics"]["soundtrack_quality_issue"],
                                 picker.search_failure_reason({"status":status,"auditioned":20}))
                self.assertIn("soundtrack_search",checkpoints.RESULT_FIELDS)

    def test_explicit_disabled_or_original_and_silent_remains_intentional(self):
        for opts,status in (({"automusic":False},"disabled"),({"automusic":True,"original":True},"source-only")):
            calls,res=self.scenario(opts,status,True)
            self.assertFalse(res["degraded"])
            self.assertFalse(res["competition"]["metrics"]["soundtrack_required"])
            self.assertTrue(res["competition"]["metrics"]["intentional_silence"])


if __name__=="__main__":
    unittest.main()
