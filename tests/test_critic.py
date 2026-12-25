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


class DecodedRepeatQCTests(unittest.TestCase):
    """Independently decoded visual controls; never render or fetch audio."""
    def setUp(self):
        from pathlib import Path
        import tempfile
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.fps=30;self.n=45
        rng=np.random.default_rng(42)
        self.texture=rng.integers(30,200,(16,16),dtype=np.uint8).repeat(8,0).repeat(8,1)
        other=rng.integers(30,225,(16,16),dtype=np.uint8).repeat(8,0).repeat(8,1)
        self.middle=np.stack([np.roll(other,i*3,axis=1) for i in range(self.n)])

    def movement(self,size):
        frames=[]
        for i in range(self.n):
            fr=self.texture.copy();x=12+round(80*i/(self.n-1))
            fr[56:56+size,x:x+size]=245
            frames.append(fr)
        return np.stack(frames)

    def plan(self,count=3):
        return [dict(t0=1.5*i,dur=1.5,src=i,s=0.,span=1.5,speed=1.) for i in range(count)]

    def check(self,name,pictures,plan=None):
        import subprocess
        from unittest import mock
        import editor_ai as e
        path=self.root/(name+".mp4")
        combined=np.concatenate(pictures)
        subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","rawvideo","-pix_fmt","gray","-s","128x128",
                        "-r",str(self.fps),"-i","pipe:0","-an","-c:v","libx264","-pix_fmt","yuv420p",str(path)],
                       input=combined.tobytes(),check=True,timeout=60)
        self.assertFalse(subprocess.check_output([e.FFPROBE,"-v","error","-select_streams","a","-show_entries",
                                                  "stream=index","-of","csv=p=0",str(path)]).strip())
        decoded=np.frombuffer(subprocess.check_output([e.FFMPEG,"-v","error","-i",str(path),"-vf",
                     "scale=24:42:flags=area","-f","rawvideo","-pix_fmt","gray","-"]),np.uint8).reshape(-1,42,24).astype(float)
        self.assertEqual(len(decoded),len(combined))
        plan=plan if plan is not None else self.plan(len(pictures))
        with mock.patch.object(e,"FPS",self.fps):
            qc=e.qc_render(path,plan,[],len(combined)/self.fps,ans=[dict(cut_times=[])]*len(pictures))
        return decoded,qc,plan

    @staticmethod
    def cosine(a,b):
        a=(a-a.mean()).ravel();b=(b-b.mean()).ravel()
        return float(a@b/(np.linalg.norm(a)*np.linalg.norm(b)))

    def test_decoded_same_midpoint_is_not_repeated_motion(self):
        from studio import director
        a=self.movement(16)
        distinct,qc,plan=self.check("opposite-direction",[a,self.middle,a[::-1]])
        self.assertGreater(self.cosine(distinct[22],distinct[112]),.999)
        self.assertEqual(qc["repeat"],[])
        self.assertEqual(qc["repeat_review"]["midpoint_candidates"],1)
        self.assertEqual(qc["repeat_review"]["unconfirmed"],1)
        self.assertEqual(director.repair_targets(qc,plan),[])
        # True duplicate must still be detected, including a mild grade change.
        for label,b in (("exact",a),("graded",(a.astype(float)*.8+20).astype(np.uint8))):
            _,qc,plan=self.check(label,[a,self.middle,b])
            self.assertEqual(qc["repeat_pairs"],[(0,2)])
            self.assertEqual(director.repair_targets(qc,plan),[2])

    def test_small_subject_motion_cannot_be_overruled_by_background(self):
        a=self.movement(6)
        frames,qc,_=self.check("small-opposite-direction",[a,self.middle,a[::-1]])
        positions=np.array([round((self.n-1)*f) for f in (.1,.3,.5,.7,.9)])
        first,second=frames[positions],frames[positions+2*self.n]
        # Whole-picture similarity at every selected time is misleading.
        self.assertTrue(all(self.cosine(x,y)>.96 for x,y in zip(first,second)))
        self.assertTrue(all(self.cosine(x,y)<.4 for x,y in zip(np.diff(first,axis=0),np.diff(second,axis=0))))
        self.assertEqual(qc["repeat_pairs"],[])
        self.assertEqual(qc["repeat_review"]["unconfirmed"],1)
        _,same,_=self.check("small-true-repeat",[a,self.middle,a])
        self.assertEqual(same["repeat_pairs"],[(0,2)])

    def test_exact_planner_callback_exemption_and_hard_fault(self):
        from studio import director
        a=self.movement(16);plan=self.plan()
        plan[2]["src"]=0
        self.assertTrue(critic.mark_callback(plan[0],plan[2],0))
        _,qc,plan=self.check("chosen-callback",[a,self.middle,a],plan)
        self.assertEqual(qc["repeat"],[])
        self.assertEqual(qc["repeat_review"]["intentional_callbacks"],[(0,2)])
        self.assertEqual(director.repair_targets(qc,plan),[])
        # A stale marker cannot exempt a reassigned source window.
        stale=copy.deepcopy(plan);stale[2]["s"]=.2
        _,bad,_=self.check("stale-callback",[a,self.middle,a],stale)
        self.assertEqual(bad["repeat_pairs"],[(0,2)])
        # An actually corrupted deliberate callback still enters hard repair.
        broken=a.copy();broken[6:17]=0
        _,fault,plan=self.check("broken-callback",[a,self.middle,broken],plan)
        self.assertIn(2,fault["black"])
        self.assertIn(2,director.repair_targets(fault,plan))

    def test_ambiguous_stills_short_samples_and_duplicate_markers_abstain(self):
        a=self.movement(16);static=np.repeat(a[22:23],self.n,axis=0)
        _,qc,_=self.check("same-pose-hold",[static,self.middle,static])
        self.assertEqual(qc["repeat_pairs"],[])
        self.assertEqual(qc["repeat_review"]["unconfirmed"],1)
        short=[dict(t0=0.,dur=.1,src=0,s=0.,span=.1),dict(t0=.1,dur=1.5,src=1,s=0.,span=1.5),
               dict(t0=1.6,dur=.1,src=2,s=0.,span=.1)]
        _,qc,_=self.check("three-frame-hold",[static[:3],self.middle,static[:3]],short)
        self.assertEqual(qc["repeat_pairs"],[])
        self.assertEqual(qc["repeat_review"]["unconfirmed"],1)
        # Copied origin tokens cannot accidentally whitelist other repetitions.
        plan=self.plan(4);plan[2]["src"]=plan[3]["src"]=0
        self.assertTrue(critic.mark_callback(plan[0],plan[2],0))
        plan[3]["_callback_origin"]=plan[2]["_callback_origin"]
        _,qc,_=self.check("ambiguous-marker",[a,self.middle,a,a],plan)
        self.assertEqual(qc["repeat_review"]["intentional_callbacks"],[])
        self.assertIn((0,2),qc["repeat_pairs"])
        self.assertIn((0,3),qc["repeat_pairs"])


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
