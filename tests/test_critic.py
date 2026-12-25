from contextlib import closing
import copy
import unittest
import numpy as np
from studio import score,critic


class CriticTests(unittest.TestCase):
    def test_selected_excerpt_not_just_any_sound(self):
        rng=np.random.default_rng(42)
        track=rng.normal(size=(48000*8,2)).astype('f')*.1
        effects=rng.normal(size=(48000*4,2)).astype('f')*.04
        music=dict(audio=track,start=4.)
        ref,proof=score.excerpt(music,4,dict(title='choice'))
        self.assertEqual(proof['start_sample'],192000)
        self.assertTrue(score.verify(ref,ref+effects)['verified'])
        for shift in (-96,96):
            shifted=np.roll(ref,shift,axis=0)
            self.assertFalse(score.verify(ref,shifted,exact=True)['verified'])
        for wrong in (effects,track[:len(ref)],np.zeros_like(effects)):
            self.assertFalse(score.verify(ref,wrong)['verified'])
        self.assertFalse(score.verify(None,effects)['verified'])

    def test_guard(self):
        old=dict(frames=120,av_length_gap_s=0,video_error_s=0,over_full_scale=0,
                 faults_s={'soft':[]},near_static_s=[],silent=False,audio_hash='a',
                 soundtrack=dict(verified=True),watch=dict(joins=[dict(index=1,cost=.7)],mean_cost=.7))
        new=copy.deepcopy(old)
        new['watch']=dict(joins=[dict(index=1,cost=.4)],mean_cost=.4)
        self.assertTrue(critic.accept(old,new,1))
        self.assertFalse(critic.accept(old,old,1))
        for change in (dict(audio_hash='b'),dict(frames=119),dict(over_full_scale=1),
                       dict(faults_s={'soft':[1]}),dict(soundtrack=dict(verified=False))):
            self.assertFalse(critic.accept(old,dict(new,**change),1))

    def test_intentional_silence_can_accept_only_audio_identical_visual_repair(self):
        old=dict(frames=120,av_length_gap_s=0,video_error_s=0,over_full_scale=0,
                 faults_s={'soft':[]},near_static_s=[],silent=True,intentional_silence=True,
                 audio_hash='a',soundtrack=dict(verified=False),
                 watch=dict(joins=[dict(index=1,cost=.7)],mean_cost=.7))
        new=dict(old,watch=dict(joins=[dict(index=1,cost=.4)],mean_cost=.4))
        self.assertTrue(critic.accept(old,new,1))
        self.assertFalse(critic.accept(old,dict(new,audio_hash='b'),1))
        self.assertFalse(critic.accept(old,dict(new,silent=False),1))
        self.assertFalse(critic.accept(old,dict(new,intentional_silence=False),1))

    def test_visible_washout(self):
        frames=np.tile(np.array([40,200],dtype='uint8'),(90,20,16))
        frames[30]=255
        track=np.zeros(144000*2)
        track[96000:96500]=.8
        report=critic.watch(frames,track,30,[{},dict(t0=1,tin='flash'),dict(t0=2,tin='zoom')])
        self.assertEqual(report['weak']['time_s'],1.)
        self.assertGreater(report['weak']['accent'],.9)


class ShotRepairTests(unittest.TestCase):
    def test_repair_must_improve_without_new_defects(self):
        from studio.critic import accept_shot_repair
        before = dict(frozen=[1], black=[], flashcut=[2], repeat=[], soft=[])
        self.assertTrue(accept_shot_repair(before, dict(before, frozen=[])))
        self.assertFalse(accept_shot_repair(before, dict(before)))
        self.assertFalse(accept_shot_repair(before, dict(before, frozen=[], black=[1])))
        self.assertFalse(accept_shot_repair(before, dict(before, frozen=[], flashcut=[3])))

    def test_partial_hold_reduction_never_trades_for_worse_hold(self):
        from studio.critic import accept_shot_repair, freeze_lengths
        before=dict(frozen=[0,1],freeze_causes=[(2,1.3,0,"static"),(4,.8,1,"pipeline")])
        shorter=dict(before,freeze_causes=[(2,.5,0,"static"),(4,.8,1,"pipeline")])
        self.assertTrue(accept_shot_repair(before,shorter))
        self.assertAlmostEqual(sum(freeze_lengths(shorter).values()),1.3)
        self.assertFalse(accept_shot_repair(before,dict(shorter,freeze_causes=[(2,.5,0,"static"),(4,.9,1,"pipeline")])))
        self.assertFalse(accept_shot_repair(before,dict(before,freeze_causes=[(2,1.25,0,"static"),(4,.8,1,"pipeline")])))
        self.assertFalse(accept_shot_repair(before,dict(before,frozen=[1],freeze_causes=[(4,1.6,1,"pipeline")])))


class DecodedBlackQCTests(unittest.TestCase):
    """Visual-only decoded matched controls, with no audio stream or model."""
    def setUp(self):
        import tempfile
        from pathlib import Path
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.fps=30
        rng=np.random.default_rng(42)
        texture=rng.integers(30,220,(16,16),dtype=np.uint8).repeat(8,0).repeat(8,1)
        self.frames=np.stack([np.roll(np.roll(texture,k*3,axis=1),k,axis=0) for k in range(120)])
        self.single=[dict(t0=0.,dur=4.,src=0,s=0.,speed=1.)]

    def check(self,name,black,plan=None,breaks=(),policy=None,pixels=None):
        import subprocess
        from unittest import mock
        import editor_ai as e
        path=self.root/(name+".mp4")
        data=(self.frames if pixels is None else pixels).copy()
        for a,b in black:
            data[a:b]=0
        subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","rawvideo","-pix_fmt","gray","-s","128x128",
                        "-r",str(self.fps),"-i","pipe:0","-an","-c:v","libx264","-pix_fmt","yuv420p",str(path)],
                       input=data.tobytes(),check=True,timeout=60)
        self.assertFalse(subprocess.check_output([e.FFPROBE,"-v","error","-select_streams","a","-show_entries",
                                                  "stream=index","-of","csv=p=0",str(path)]).strip())
        # Independently confirm the intended defect really survived encoding.
        decoded=np.frombuffer(subprocess.check_output([e.FFMPEG,"-v","error","-i",str(path),"-vf",
                     "scale=24:42:flags=area","-f","rawvideo","-pix_fmt","gray","-"]),np.uint8).reshape(-1,42,24)
        self.assertEqual(len(decoded),len(data))
        true_black=(decoded.mean((1,2))<5)&(decoded.reshape(len(decoded),-1).std(1)<3)
        expected=np.zeros(len(data),dtype=bool)
        for a,b in black:expected[a:b]=True
        np.testing.assert_array_equal(true_black,expected)
        # No source cuts in this fixture: inserted darkness is an output defect,
        # not a newly introduced source cut that would separately block repair.
        with mock.patch.object(e,"FPS",self.fps):
            qc=e.qc_render(path,plan if plan is not None else self.single,breaks,4.,
                           ans=[dict(cut_times=[])],black_policy=policy)
        return qc

    def test_planned_hit_does_not_hide_unrelated_blackout(self):
        plan=[dict(self.single[0],hits=[(1.,"black",6,None)])]
        good=self.check("planned-hit",[(30,36)],plan)
        bad=self.check("unplanned-later",[(30,36),(63,75)],plan)
        self.assertEqual(good["black"],[])
        self.assertEqual(bad["black"],[0])
        self.assertEqual(bad["black_spans"],[(2.1,.4,0)])
        self.assertEqual(bad["frozen"],[])
        self.assertEqual(bad["flashcut"],[])

    def test_fade_overrun_and_explicit_loop_policy(self):
        # Legacy caller uses its existing .5/.6s protected edge allowances.
        before=self.check("opening-overrun",[(0,27)])
        self.assertEqual(before["black_spans"],[(.5,.4,0)])
        self.assertEqual(self.check("legacy-intended-edges",[(0,12),(105,120)])["black"],[])
        # Production passes the actual style-specific renderer timing.
        fade=critic.black_timing(dict(loop=False,fade_in=.35))
        self.assertEqual(fade,(.35,.45,0.))
        self.assertEqual(self.check("actual-fades",[(0,10),(107,120)],policy=fade)["black"],[])
        self.assertEqual(self.check("fade-spill",[(0,27)],policy=fade)["black_spans"],[(.3667,.5333,0)])
        loop=critic.black_timing(dict(loop=True))
        self.assertEqual(loop,(0.,0.,0.))
        self.assertEqual(self.check("loop-has-no-fades",[(0,12)],policy=loop)["black_spans"],[(0.,.4,0)])
        self.assertEqual(critic.black_timing(dict(loop=True),True),(0.,1.4,0.))

    def test_card_break_and_template_darkness_respects_exact_scope(self):
        plan=[dict(t0=0.,dur=1.2,src=0,s=0.),dict(t0=1.2,dur=1.2,src=0,s=0.,card="intentional"),
              dict(t0=2.4,dur=1.6,src=0,s=0.)]
        self.assertEqual(self.check("planned-card",[(36,72)],plan)["black"],[])
        bad=self.check("card-spill",[(25,83)],plan)
        self.assertEqual(bad["black"],[0,2])
        self.assertEqual(bad["black_spans"],[(.8333,.3667,0),(2.4,.3667,2)])
        policy=critic.black_timing(dict(loop=True))
        self.assertEqual(self.check("planned-break",[(36,54)],breaks=[(1.2,1.8)],policy=policy)["black"],[])
        bad=self.check("break-spill",[(24,66)],breaks=[(1.2,1.8)],policy=policy)
        self.assertEqual(bad["black_spans"],[(.8,.4,0),(1.8,.4,0)])
        self.assertEqual(self.check("intentional-ref-dark",[(0,120)],[dict(self.single[0],ref_dark=True)])["black"],[])

    def test_low_light_detail_and_cut_spanning_duration_threshold(self):
        # Moving dark textured subject is intentionally dim but not uniform.
        dim=np.zeros_like(self.frames)
        for k in range(len(dim)):
            start=8+k%72
            dim[k,:,start:start+32]=14
        self.assertEqual(self.check("dark-visible-detail",[],pixels=dim)["black"],[])
        pair=[dict(t0=0.,dur=2.,src=0,s=0.),dict(t0=2.,dur=2.,src=0,s=0.)]
        self.assertEqual(self.check("short-cut-spill",[(58,63)],pair)["black"],[])
        bad=self.check("threshold-cut-spill",[(57,63)],pair)
        self.assertEqual(bad["black"],[0,1])
        self.assertEqual(bad["black_spans"],[(1.9,.1,0),(2.,.1,1)])
        # Fractional planned cut uses the actual cumulative frame allocation.
        fractional=[dict(t0=0.,dur=1.23,src=0,s=0.),dict(t0=1.23,dur=1.07,src=0,s=0.,
                     hits=[(.18,"black",6,None)]),dict(t0=2.3,dur=1.7,src=0,s=0.)]
        good=self.check("fractional-hit",[(43,49)],fractional)
        self.assertEqual(good["black"],[])
        self.assertEqual(self.check("fractional-hit-spill",[(43,49),(50,56)],fractional)["black_spans"],
                         [(1.6667,.2,1)])

    def test_decoded_shot_repair_rejects_longer_retained_blackout(self):
        pair=[dict(t0=0.,dur=2.,src=0,s=0.),dict(t0=2.,dur=2.,src=0,s=0.)]
        before=self.check("repair-before",[(33,42),(72,81)],pair)
        worse=self.check("repair-worse",[(63,96)],pair)
        good=self.check("repair-good",[(72,81)],pair)
        self.assertEqual(before["black"],[0,1])
        self.assertEqual(worse["black"],[1])
        self.assertEqual(good["black"],[1])
        self.assertAlmostEqual(critic.black_lengths(before)[1],.3)
        self.assertAlmostEqual(critic.black_lengths(worse)[1],1.1)
        # The previous index-only rule sees no new defects and one removed
        # defect, yet the residual black duration increased by .8s.
        for key in ("black","frozen","flashcut","repeat","soft"):
            self.assertFalse(set(worse[key])-set(before[key]))
        self.assertFalse(critic.accept_shot_repair(before,worse))
        self.assertTrue(critic.accept_shot_repair(before,good))


class TemporalEvidenceTests(unittest.TestCase):
    def test_motion_peak_offset_and_cut_not_counted_as_action(self):
        frames=np.zeros((60,10,12),np.uint8)
        frames[30:]=100
        track=np.zeros((96000,2),np.float32)
        track[46080:46560]=.8
        timeline=[dict(t0=0.,dur=2.)]
        evidence=critic.watch(frames,track.ravel(),30,timeline)["shot_evidence"][0]
        self.assertEqual(evidence["motion_peak_s"],1.)
        self.assertEqual(evidence["energy_onset_s"],.96)
        self.assertEqual(evidence["offset_ms"],40.)
        # Same pixels at a cut indicate neither internal action nor real sync.
        rows=critic.watch(frames,track.ravel(),30,[dict(t0=0.,dur=1.),dict(t0=1.,dur=1.)])["shot_evidence"]
        self.assertTrue(all(r["motion_peak_s"] is None for r in rows))

    def test_silence_does_not_invent_alignment(self):
        frames=np.zeros((60,10,12),np.uint8);frames[30:]=100
        row=critic.watch(frames,np.zeros(192000),30,[dict(t0=0,dur=2)])["shot_evidence"][0]
        self.assertIsNone(row["offset_ms"])
        self.assertEqual(row["motion_peak_s"],1.)

    def test_temporal_sheet_reuses_bounded_number_of_frames(self):
        from pathlib import Path
        import tempfile
        from PIL import Image
        frames=np.zeros((300,54,96),np.uint8)
        timeline=[dict(t0=i*.5,dur=.5) for i in range(20)]
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/"motion.jpg"
            self.assertEqual(critic.temporal_sheet(frames,30,timeline,out,max_rows=12),str(out))
            with Image.open(out) as image:
                self.assertEqual(image.size,(601,1241))

    def test_encoded_motion_sheet_preserves_display_shape_and_motion(self):
        from evaluation.review_geometry_probe import run
        rows=run()
        for name,row in rows.items():
            with self.subTest(case=name):
                self.assertEqual(row['frames'],12)
                self.assertTrue(row['silent'])
                self.assertTrue(row['same_numerical_qc'])
                self.assertLess(row['corrected']['max_circle_error'],.09)
                self.assertLess(row['corrected']['max_motion_coordinate_error'],.017)
        for key in ('portrait','rotated'):
            self.assertGreater(rows[key]['legacy']['circle_ratio'],2.8)
        self.assertGreater(rows['square']['legacy']['circle_ratio'],1.6)
        for key in ('landscape','anamorphic'):
            self.assertTrue(rows[key]['same_sheet_bytes'])

    def test_review_geometry_abstains_instead_of_guessing(self):
        import json,subprocess
        from types import SimpleNamespace
        from unittest.mock import patch
        from studio import competition
        for stream in (None,{'width':0,'height':8},{'width':9,'height':7,'sample_aspect_ratio':'1:0'},
                       {'width':9,'height':7,'sample_aspect_ratio':[]},
                       {'width':9,'height':7,'tags':{'rotate':'45'}},
                       {'width':9,'height':7,'side_data_list':[{'rotation':0},{'rotation':90}]}):
            with self.subTest(stream=stream), patch.object(subprocess,'run',return_value=SimpleNamespace(
                    stdout=json.dumps({'streams':[stream]}).encode())), self.assertRaises((ValueError,TypeError)):
                competition.review_display_aspect('not-read.mp4')
        args=dict(path='not-read.mp4',fps=12,duration=1.,qc={},intentional_silence=True,
                  timeline=[dict(t0=0.,dur=1.)],ai=True)
        with patch.object(competition,'decode_video',return_value=bytes(12*96*54)), \
                patch.object(subprocess,'check_output',return_value=bytes(48000*2*4)), \
                patch.object(competition,'review_display_aspect',side_effect=subprocess.TimeoutExpired('ffprobe',10)):
            metrics=competition.inspect_render(args)
        self.assertEqual(metrics['frames'],12)
        self.assertTrue(metrics['silent'])
        self.assertIsNone(args['_motion_sheet'])

    def test_repair_only_actual_eligible_decorated_join(self):
        joins=[dict(index=1,kind="zoom",cost=.3,time_s=1.),dict(index=2,kind=None,cost=.9,time_s=2.),
               dict(index=3,kind="flash",cost=.01,time_s=3.)]
        valid=dict(index=1,action="clean_transition",reason="loses detail")
        self.assertEqual(critic.validate_repair(valid,joins)["index"],1)
        for bad in (dict(valid,index=True),dict(valid,index=2),dict(valid,index=3),
                    dict(valid,action="delete"),dict(valid,reason="")):
            self.assertIsNone(critic.validate_repair(bad,joins))

    def test_ordered_temporal_review_and_bounded_model_proposal(self):
        import base64,tempfile
        from pathlib import Path
        from studio import competition
        seen=[]
        with tempfile.TemporaryDirectory() as td:
            paths=[Path(td)/f"{k}.jpg" for k in range(4)]
            for k,p in enumerate(paths): p.write_bytes(str(k).encode())
            a=dict(sheet=paths[0],_motion_sheet=paths[1],ai=True,timeline=[{}],pace=.5)
            b=dict(sheet=paths[2],_motion_sheet=paths[3],ai=True,timeline=[{}],pace=.5)
            def ask(prompt,images):
                seen.append([base64.b64decode(x) for x in images])
                return dict(winner=len(seen),reason="visible progression")
            decision,status=competition.review_pair(a,b,(0,.1),(0,.14),{},ask,True)
            self.assertEqual(status,"visual comparison")
            self.assertEqual(seen,[[b"0",b"1",b"2",b"3"],[b"2",b"3",b"0",b"1"]])
            joins=[dict(index=1,kind="zoom",cost=.3,time_s=1.,accent=.4,detail_loss=.2)]
            metrics=dict(watch=dict(joins=joins,shot_evidence=[]))
            reply=competition.propose_repair(a,metrics,{},lambda *args,**kw:dict(index=1,action="clean_transition",reason="weak join"))
            self.assertEqual(reply["index"],1)
            self.assertIsNone(competition.propose_repair(a,metrics,{},lambda *args,**kw:dict(index=99,action="clean_transition",reason="invented")))

    def test_multi_round_repair_preserves_best_and_audits_rejection(self):
        from pathlib import Path
        import tempfile,os,sqlite3,json
        from unittest import mock
        from studio import competition
        def metrics(costs,audio="same"):
            joins=[dict(index=i+1,cost=c,kind="zoom" if c>.22 else None,
                        time_s=i+1.,accent=.5,detail_loss=.1) for i,c in enumerate(costs)]
            return dict(soundtrack=dict(verified=True),watch=dict(joins=joins,weak=max(joins,key=lambda j:j["cost"]),
                mean_cost=sum(costs)/3),faults_s={k:[] for k in ("black","frozen","flashcut","soft","repeat")},
                frames=120,silent=False,av_length_gap_s=0,video_error_s=0,
                over_full_scale=0,near_static_s=[],audio_hash=audio)
        states=[metrics([.8,.7,.6]),metrics([.2,.7,.6]),metrics([.2,.1,.6],"changed"),metrics([.2,.7,.1])]
        calls=[]
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            def render(srcs,settings,progress,wd,**kw):
                wd.mkdir()
                kw["out_path"].write_bytes(b"original")
                def revise(index,prior=()):
                    calls.append((index,prior))
                    p=wd/f"attempt-{index}.mp4"
                    p.write_bytes(f"repair {index}".encode())
                    return p,{}
                return dict(path=kw["out_path"],mode="montage",timeline=[dict(t0=float(i),dur=1.,tin="zoom") for i in range(4)],
                            excerpt={},music=True,pace=1.,_preview=lambda p:p,_revise=revise,transitions={"zoom":3})
            with mock.patch.dict(os.environ,EDITOR_CANDIDATES="1",EDITOR_REPAIR="1",EDITOR_REPAIR_ROUNDS="3"), \
                 mock.patch.object(competition,"inspect_render",side_effect=states),mock.patch.object(competition,"refresh"):
                result=competition.compete(render,None,root,root,[],dict(ai=False,pace="fast",preview=False),None,root)
            self.assertEqual(calls,[(1,()),(2,(1,)),(3,(1,))])
            self.assertEqual(Path(result["path"]).read_bytes(),b"repair 3")
            self.assertEqual(result["competition"]["revision"]["accepted_indices"],[1,3])
            with closing(sqlite3.connect(root/"trials.sqlite3")) as db, db:
                report=json.loads(db.execute("SELECT report FROM trials").fetchone()[0])
            self.assertEqual([x["accepted"] for x in report["repairs"]],[True,False,True])
