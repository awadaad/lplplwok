from contextlib import closing
import copy
import unittest
import numpy as np
from studio import score,critic


class DecodedDetailQCTests(unittest.TestCase):
    """Paired exact intended/decoded visual samples; no audio or model."""
    def setUp(self):
        from pathlib import Path
        import tempfile
        import cv2
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.fps=30;self.n=30
        rng=np.random.default_rng(42);self.pictures=[]
        for j in range(7):
            if j==3:
                yy,xx=np.mgrid[:128,:128];fs=[]
                for i in range(self.n):
                    x=44+i;g=40+25*xx/127+10*yy/127
                    mask=((xx-x)/29)**2+((yy-64)/42)**2<1
                    g[mask]=160+20*yy[mask]/127
                    f=np.clip(g,0,255).astype(np.uint8)
                    cv2.circle(f,(x-8,56),2,55,-1);cv2.circle(f,(x+8,56),2,55,-1)
                    fs.append(f)
                seq=np.stack(fs)
            else:
                tex=rng.integers(30,220,(32,32),dtype=np.uint8).repeat(4,0).repeat(4,1)
                seq=np.stack([np.roll(np.roll(tex,k*3,axis=1),k,axis=0) for k in range(self.n)])
            self.pictures.append(seq)

    def plan(self, intended, matched=True):
        plan=[dict(t0=float(i),dur=1.,src=i,s=0.,span=1.,speed=1.,zoom="static") for i in range(len(intended))]
        if matched:
            for k,shot in enumerate(plan):
                if 0<k<len(plan)-1:
                    shot["_qc_detail_sample"]=critic.detail_reference(intended[k][self.n//2],k*self.n+self.n//2,self.fps,shot)
        return plan

    def check(self,name,pictures,plan):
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
        with mock.patch.object(e,"FPS",self.fps):
            qc=e.qc_render(path,plan,[],float(len(plan)),ans=[dict(cut_times=[])]*len(plan))
        return qc

    def test_same_picture_preserves_clean_low_texture_subject(self):
        from studio import director
        legacy=self.plan(self.pictures,False)
        old=self.check("legacy-clean-low-texture",self.pictures,legacy)
        self.assertEqual(old["soft"],[3])
        self.assertEqual(director.repair_targets(old,legacy),[3])
        plan=self.plan(self.pictures)
        qc=self.check("matched-clean-low-texture",self.pictures,plan)
        row=next(x for x in qc["soft_review"] if x["shot"]==3)
        self.assertEqual(row["status"],"matched detail preserved")
        self.assertEqual(row["frame"],105)
        self.assertTrue(row["legacy_relative"])
        self.assertGreater(row["retention"],.95)
        self.assertEqual(qc["soft"],[])
        self.assertEqual(director.repair_targets(qc,plan),[])

    def test_severe_same_picture_loss_without_cross_shot_median(self):
        import cv2
        from studio import director
        intended=[self.pictures[i] for i in (0,1,2)]
        degraded=list(intended)
        degraded[1]=np.stack([cv2.GaussianBlur(frame,(21,21),5.) for frame in intended[1]])
        plan=self.plan(intended)
        qc=self.check("actual-degraded-decode",degraded,plan)
        row=qc["soft_review"][0]
        self.assertEqual(row["status"],"severe matched detail loss")
        self.assertFalse(row["legacy_relative"])  # fewer than five comparable shots
        self.assertLess(row["retention"],.2)
        self.assertEqual(qc["soft"],[1])
        self.assertIn(1,director.repair_targets(qc,plan))
        self.assertEqual(self.check("actual-clean-decode",intended,plan)["soft"],[])

    def test_intended_motion_softness_and_contrast_change_do_not_become_faults(self):
        import cv2
        # First control: intentionally softened final picture, before encode.
        intended=list(self.pictures)
        intended[3]=np.stack([cv2.GaussianBlur(frame,(11,11),2.5) for frame in self.pictures[2]])
        plan=self.plan(intended)
        plan[3]["tin"]="blur"
        qc=self.check("intentional-soft-effect",intended,plan)
        row=next(x for x in qc["soft_review"] if x["shot"]==3)
        self.assertTrue(row["legacy_relative"])
        self.assertEqual(row["status"],"matched detail preserved")
        self.assertNotIn(3,qc["soft"])
        # Second control: an intentional post-encode-input contrast scale
        # substantially lowers raw edge variance without new blur.
        intended=list(self.pictures);graded=list(intended)
        graded[3]=(intended[3].astype(float)*.45+65).astype(np.uint8)
        qc=self.check("contrast-not-blur",graded,self.plan(intended))
        row=next(x for x in qc["soft_review"] if x["shot"]==3)
        self.assertLess(row["after"]["laplacian"],.3*row["before"]["laplacian"])
        self.assertGreater(row["retention"],.75)
        self.assertEqual(row["status"],"matched detail preserved")
        self.assertNotIn(3,qc["soft"])

    def test_unverified_reference_does_not_authorise_preservation(self):
        for key,value in (("frame",106),("source",99),("size",[1920,1080])):
            plan=self.plan(self.pictures)
            plan[3]["_qc_detail_sample"][key]=value
            qc=self.check("unverified-"+key,self.pictures,plan)
            row=next(x for x in qc["soft_review"] if x["shot"]==3)
            self.assertEqual(row["status"],"legacy relative detail")
            self.assertNotIn("frame",row)
            self.assertEqual(qc["soft"],[3])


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

    def test_verified_source_only_revision_needs_identical_window_proof_and_output_audio(self):
        # Numeric/mocked attestations only; no non-silent audio is generated.
        proof=dict(verified=True,sha256='a'*64,windows=2,has_signal=True)
        old=dict(frames=120,av_length_gap_s=0,video_error_s=0,over_full_scale=0,
                 faults_s={'soft':[]},near_static_s=[],silent=False,audio_hash='b'*64,
                 soundtrack_required=False,soundtrack=dict(verified=False),source_audio_proof=proof,
                 watch=dict(joins=[dict(index=1,cost=.7)],mean_cost=.7))
        new=dict(old,watch=dict(joins=[dict(index=1,cost=.4)],mean_cost=.4))
        self.assertTrue(critic.audio_preserved(old))
        self.assertTrue(critic.accept(old,new,1))
        for change in (dict(audio_hash='c'*64),dict(audio_hash=''),dict(silent=True),
                       dict(source_audio_proof=None),dict(soundtrack_required=True),
                       dict(source_audio_proof=dict(proof,has_signal=False)),
                       dict(source_audio_proof=dict(proof,sha256='d'*64)),
                       dict(source_audio_proof=dict(proof,windows=1)),
                       dict(source_audio_proof=dict(proof,verified=False)),
                       dict(source_audio_proof=dict(proof,sha256='invalid')),
                       dict(soundtrack_quality_issue="missing intended audio")):
            self.assertFalse(critic.accept(old,dict(new,**change),1))
        self.assertFalse(critic.audio_preserved(dict(old,source_audio_proof=None)))
        self.assertFalse(critic.audio_preserved(dict(old,soundtrack_required=True)))
        self.assertFalse(critic.audio_preserved(dict(old,soundtrack_required=None)))

    def test_source_only_competition_revision_requires_fresh_proof(self):
        # Actual competition orchestration with mocked decoded measurements.
        # No audio or media is generated: placeholder masters carry only labels.
        import tempfile,os
        from pathlib import Path
        from unittest import mock
        from studio import competition
        proof=dict(verified=True,sha256='a'*64,windows=2,has_signal=True)
        for label in ('identical','missing','changed','audio changed'):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as td:
                root=Path(td)
                def render(srcs,settings,progress,wd,**kw):
                    wd.mkdir();kw['out_path'].write_bytes(b'original')
                    def revise(index,prior=()):
                        result=wd/'revised.mp4';result.write_bytes(b'revision')
                        checked={} if label=='missing' else dict(source_audio_proof=
                            dict(proof,sha256='d'*64) if label=='changed' else proof)
                        return result,checked
                    return dict(path=kw['out_path'],mode='montage',
                        timeline=[dict(t0=float(i),dur=1.,tin='zoom') for i in range(2)],
                        excerpt=None,music=False,pace=1.,_revise=revise,transitions={'zoom':1},
                        _source_audio_proof=proof)
                def inspect(candidate):
                    revised=Path(candidate['path']).read_bytes()==b'revision'
                    join=dict(index=1,cost=.1 if revised else .7,kind=None if revised else 'zoom',
                              time_s=1.,accent=0.,detail_loss=.1)
                    return dict(soundtrack=dict(verified=False),source_audio_proof=candidate.get('_source_audio_proof'),
                        audio_hash='c'*64 if revised and label=='audio changed' else 'b'*64,
                        watch=dict(joins=[join],weak=join,mean_cost=join['cost']),
                        faults_s={k:[] for k in ('black','frozen','flashcut','soft','repeat')},
                        frames=60,silent=False,av_length_gap_s=0,video_error_s=0,
                        over_full_scale=0,near_static_s=[])
                with mock.patch.dict(os.environ,EDITOR_CANDIDATES='1',EDITOR_REPAIR='1',EDITOR_REPAIR_ROUNDS='1'), \
                     mock.patch.object(competition,'inspect_render',side_effect=inspect), \
                     mock.patch.object(competition,'refresh'):
                    result=competition.compete(render,None,root,root,[],
                        dict(ai=False,pace='normal',original=True,automusic=False,preview=False),None,root)
                self.assertEqual(Path(result['path']).read_bytes(),
                    b'revision' if label=='identical' else b'original')
                self.assertEqual(result['competition']['revision']['accepted_indices'],
                    [1] if label=='identical' else [])

    def test_visible_washout(self):
        frames=np.tile(np.array([40,200],dtype='uint8'),(90,20,16))
        frames[30]=255
        track=np.zeros(144000*2)
        track[96000:96500]=.8
        report=critic.watch(frames,track,30,[{},dict(t0=1,tin='flash'),dict(t0=2,tin='zoom')])
        self.assertEqual(report['weak']['time_s'],1.)
        self.assertGreater(report['weak']['accent'],.9)


class DecodedFreezeQCTests(unittest.TestCase):
    """Use actual decoded silent pictures with a known integrated ramp clock."""

    def test_return_motion_does_not_replace_the_shot_but_real_holds_do(self):
        import subprocess
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest import mock
        import cv2
        import editor_ai as e
        from studio import director
        root=Path(self.enterContext(TemporaryDirectory()))
        y,x=np.mgrid[:256,:256]
        r=np.hypot(x-128,y-128); theta=np.arctan2(y-128,x-128)
        disk=(r>35)&(r<110)
        def wheel(phase):
            fr=np.full((256,256),65.,dtype=float)
            v=130+90*np.cos(3*(theta-phase))+25*np.cos(5*(theta-phase))
            fr[disk]=np.clip(v[disk],20,245); fr[r<35]=120
            return cv2.GaussianBlur(fr.astype(np.uint8),(9,9),2)
        legacy=lambda g,w:np.abs(g[w:]-g[:-w]).mean((1,2))
        for fps in (30,60):
            n=4*fps; wq=round(.25*fps)
            plan=[e.shot(0,0.,4.,t0=0.,ramp=True)]
            with mock.patch.object(e,"FPS",fps):
                tau,vel=e.time_map(plan[0],n)
            # The editor's actual slow plateau (0.28x) completes one
            # revolution in the old quarter-second QC lag. Otherwise the
            # source follows the real varying integrated speed curve.
            loop=np.stack([wheel(round(2*np.pi*t/(wq/fps*e.RAMP_LO),9)) for t in tau])
            a,b=round(1.35*fps),round(2.40*fps)
            held=loop.copy(); held[a:b]=held[a]
            transient=held.copy(); transient[(a+b)//2]=wheel(1.1)
            exposure=held.copy()
            exposure[a:b]=np.clip(held[a:b].astype(float)+10*np.sin(
                2*np.pi*np.arange(b-a)/wq)[:,None,None],0,255).astype(np.uint8)
            for label,pictures in (("returning",loop),("held",held),
                                   ("transient",transient),("exposure pulse",exposure)):
                with self.subTest(fps=fps,case=label):
                    path=root/(f"{fps}-{label}.mp4")
                    # Exact lossless encoding makes the same-pose control
                    # reproducible across FFmpeg builds. All are silent.
                    subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","rawvideo","-pix_fmt","gray",
                        "-s","256x256","-r",str(fps),"-i","pipe:0","-an","-c:v","libx264","-crf","0",
                        "-pix_fmt","yuv420p",str(path)],input=pictures.tobytes(),check=True,timeout=60)
                    self.assertFalse(subprocess.check_output([e.FFPROBE,"-v","error","-select_streams","a",
                        "-show_entries","stream=index","-of","csv=p=0",str(path)]).strip())
                    F=np.frombuffer(subprocess.check_output([e.FFMPEG,"-v","error","-i",str(path),"-vf",
                        "scale=24:42:flags=area","-f","rawvideo","-pix_fmt","gray","-"]),np.uint8).reshape(
                            -1,42,24).astype(np.float32)
                    self.assertEqual(len(F),n)
                    with mock.patch.object(e,"FPS",fps):
                        with mock.patch.object(critic,"quarter_motion_difference",side_effect=legacy):
                            before=e.qc_render(path,plan,[],4.,ans=[dict(cut_times=[])])
                        after=e.qc_render(path,plan,[],4.,ans=[dict(cut_times=[])])
                    self.assertEqual(before["frozen"],[0],before)
                    if label=="returning":
                        plateau=(vel[:-wq]==e.RAMP_LO)&(vel[wq:]==e.RAMP_LO)
                        self.assertLess(float(np.median(legacy(F,wq)[plateau])),.5)
                        self.assertGreater(float(np.median(legacy(F,1)[:len(plateau)][plateau])),25.)
                        self.assertEqual(after["frozen"],[],after)
                        self.assertEqual(director.repair_targets(after,plan),[])
                    else:
                        self.assertEqual(after["frozen"],[0],after)
                        self.assertIn(0,director.repair_targets(after,plan))
                    for key in ("black","flashcut","repeat","soft"):
                        self.assertEqual(before[key],after[key])

    def test_ambiguous_movement_and_grain_keep_the_legacy_gate(self):
        gray=np.full((20,42,24),110.,dtype=np.float32)
        grid=np.indices((42,24)).sum(0)%2
        # Low-amplitude moving noise is not strong return evidence.
        for k in range(len(gray)):
            gray[k]+=((k%2)*2-1)*grid*.1
        for w in (3,8,15):
            np.testing.assert_array_equal(critic.quarter_motion_difference(gray,w),
                np.abs(gray[w:]-gray[:-w]).mean((1,2)))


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

    def check(self,name,black,plan=None,breaks=(),policy=None,pixels=None,no_flash=False):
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
                           ans=[dict(cut_times=[])],black_policy=policy,no_flash=no_flash)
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


    def test_explicit_no_flash_recurrence_preserves_planned_and_ambiguous_controls(self):
        # Slow spatially textured shoulders give independent return evidence.
        base=self.frames[0]
        pixels=np.stack([np.roll(base,k//2,axis=1) for k in range(120)])
        runs=[(33,34),(61,62),(85,86)]
        policy=(0.,0.,0.)
        strict=dict(policy=policy,pixels=pixels,no_flash=True)
        default=self.check("ordinary-flashes",runs,policy=policy,pixels=pixels)
        self.assertEqual(default["black"],[])
        recurrent=self.check("no-flash-brief",runs,**strict)
        self.assertEqual(recurrent["black"],[0])
        self.assertEqual(critic.black_flicker_counts(recurrent),{0:3})
        self.assertEqual(recurrent["black_flicker_spans"],[(1.1,.0333,0),(2.0333,.0333,0),(2.8333,.0333,0)])
        self.assertEqual(recurrent["flashcut"],default["flashcut"])
        self.assertEqual(self.check("single-ambiguous",runs[:1],**strict)["black"],[])
        hits=[(a/30,"black",b-a,None) for a,b in runs]
        planned=[dict(self.single[0],hits=hits)]
        self.assertEqual(self.check("exact-black-hits",runs,planned,**strict)["black"],[])
        mixed=self.check("one-planned-two-residual",runs,[dict(self.single[0],hits=hits[:1])],**strict)
        self.assertEqual(critic.black_flicker_counts(mixed),{0:2})
        self.assertEqual(mixed["black_flicker_spans"],recurrent["black_flicker_spans"][1:])
        self.assertEqual(self.check("exact-breaks",runs,breaks=[(a/30,b/30) for a,b in runs[:2]],**strict)["black"],[])
        self.assertEqual(self.check("intentional-transition",runs,[dict(self.single[0],tin="zoom")],**strict)["black"],[])
        self.assertEqual(critic.black_flicker_counts(self.check("plain-hard-in",runs,
                         [dict(self.single[0],tin="hard",tout="hard")],**strict)),{0:3})
        # Repeated black at actual shot boundaries is not established as
        # a return within one ordinary shot.
        pair=[dict(t0=0.,dur=1.,src=0,s=0.),dict(t0=1.,dur=1.,src=1,s=0.),
              dict(t0=2.,dur=1.,src=2,s=0.),dict(t0=3.,dur=1.,src=3,s=0.)]
        self.assertEqual(self.check("known-cut-edges",[(29,31),(59,61),(89,91)],pair,**strict)["black"],[])
        other=pixels.copy()
        for a,b in runs:
            other[b:]=255-other[b:]
        ambiguous=self.check("different-scene-shoulders",runs,policy=policy,pixels=other,no_flash=True)
        self.assertEqual(ambiguous["black_flicker_spans"],[])
        self.assertEqual(ambiguous["black"],[])
        dim=np.zeros_like(pixels)
        for k in range(len(dim)):
            dim[k,:,8+k%72:40+k%72]=14
        self.assertEqual(self.check("visible-dark-texture",[],policy=policy,pixels=dim,no_flash=True)["black"],[])

    def test_repair_cannot_increase_recurrent_blanks_within_old_duration_tolerance(self):
        pixels=np.stack([np.roll(self.frames[0],k//2,axis=1) for k in range(120)])
        pair=[dict(t0=0.,dur=2.,src=0,s=0.),dict(t0=2.,dur=2.,src=0,s=2.)]
        options=dict(plan=pair,policy=(0.,0.,0.),pixels=pixels,no_flash=True)
        before=self.check("recurrence-before",[(12,20),(70,71),(85,86)],**options)
        worse=self.check("recurrence-worse",[(70,71),(85,86),(100,101)],**options)
        good=self.check("recurrence-good",[(70,71),(85,86)],**options)
        self.assertEqual(before["black"],[0,1])
        self.assertEqual(worse["black"],[1])
        self.assertEqual(critic.black_flicker_counts(before),{1:2})
        self.assertEqual(critic.black_flicker_counts(worse),{1:3})
        self.assertLess(critic.black_lengths(worse)[1]-critic.black_lengths(before)[1],.04)
        self.assertFalse(critic.accept_shot_repair(before,worse))
        self.assertTrue(critic.accept_shot_repair(before,good))
        # The independent transition acceptance also receives the actual
        # decoded counts; a cheaper join cannot excuse an extra blink.
        old=dict(watch=dict(joins=[dict(index=1,cost=.8)],mean_cost=.8),
                 intentional_silence=True,silent=True,frames=120,av_length_gap_s=0.,
                 over_full_scale=0,video_error_s=0.,near_static_s=[],audio_hash="same",
                 faults_s=dict(black=[0.,2.]),black_flicker_counts=critic.black_flicker_counts(before))
        revised=dict(old,watch=dict(joins=[dict(index=1,cost=.2)],mean_cost=.2),
                     faults_s=dict(black=[2.]),black_flicker_counts=critic.black_flicker_counts(worse))
        self.assertFalse(critic.accept(old,revised,1))
        self.assertTrue(critic.accept(old,dict(revised,black_flicker_counts=critic.black_flicker_counts(good)),1))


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
                patch.object(competition,'stream_clock',return_value=(competition.Fraction(0),competition.Fraction(1),competition.Fraction(1))), \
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
        import base64,tempfile,hashlib
        from pathlib import Path
        from studio import competition
        seen=[]
        with tempfile.TemporaryDirectory() as td:
            paths=[Path(td)/f"{k}.jpg" for k in range(4)]
            for k,p in enumerate(paths): p.write_bytes(str(k).encode())
            from test_studio import synthetic_review
            a=dict(synthetic_review(paths[0],paths[1]),_motion_sheet=paths[1],timeline=[{}],pace=.5)
            b=dict(synthetic_review(paths[2],paths[3]),_motion_sheet=paths[3],timeline=[{}],pace=.5)
            def ask(prompt,images):
                seen.append([base64.b64decode(x) for x in images])
                return dict(winner=len(seen),reason="visible progression")
            decision,status=competition.review_pair(a,b,(0,.1),(0,.14),{},ask,True)
            self.assertEqual(status,"visual comparison")
            expected=[r[k].read_bytes() for r in (a,b) for k in ('_color_review_sheet','_sequence_sheet')]
            self.assertEqual(seen,[expected,expected[2:]+expected[:2]])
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


class BlackQCWriterClockIntegrationTests(unittest.TestCase):
    def test_fractional_join_does_not_hide_unplanned_post_break_frames(self):
        import numpy as np
        from studio import critic
        fps=60
        timeline=[dict(t0=0.,dur=.479),dict(t0=.479,dur=1.021)]
        dark=np.zeros(90,dtype=bool)
        # 12 frames just after an intended global break; earlier planned
        # floating t0 masked frame42 and lost the .2-second real blackout.
        dark[42:54]=True
        self.assertEqual(critic.unexpected_black_spans(dark,timeline,fps,1.5,
            [(0.48,.7)],policy=(0.,0.,0.)),[(.7,.2,1)])
        dark[:]=False;dark[29:42]=True
        self.assertEqual(critic.unexpected_black_spans(dark,timeline,fps,1.5,
            [(0.48,.7)],policy=(0.,0.,0.)),[])


class NoFlashSourceDropoutTests(unittest.TestCase):
    """Actual 60fps source sampling, plain writer, decoded QC, same-source alternate."""

    @staticmethod
    def source(e,path,frames,fps=60):
        import subprocess
        _,h,w,_=frames.shape
        subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","rawvideo","-pix_fmt","bgr24",
                        "-s",f"{w}x{h}","-r",str(fps),"-i","pipe:0","-an","-threads","1",
                        "-c:v","ffv1","-pix_fmt","bgr0",str(path)],input=frames.tobytes(),
                       check=True,stderr=subprocess.PIPE,timeout=60)

    @classmethod
    def missed_native_frames(cls,e,root,count):
        import subprocess
        # Determine actual lower-rate sampler omissions on this FFmpeg
        # build, including the container timestamp rounding. The native
        # 10-bit index is a procedural visible bar code, not metadata.
        clock=np.empty((count,30,100,3),np.uint8)
        for i in range(count):
            for bit in range(10):
                clock[i,:,10*bit:10*(bit+1)]=224 if i&(1<<bit) else 32
        path=root/"clock.mkv"
        cls.source(e,path,clock)
        seen=set()
        for rate in (30,4):
            raw=subprocess.check_output([e.FFMPEG,"-v","error","-i",str(path),"-vf",
                        f"fps={rate},scale=48:27,format=gray","-f","rawvideo","-"],timeout=60)
            decoded=np.frombuffer(raw,np.uint8).reshape(-1,27,48)
            ids=(decoded[:,13,[int((b+.5)*48/10) for b in range(10)]]>128)@(1<<np.arange(10))
            if not len(ids) or not np.all((0<=ids)&(ids<count)) or np.any(np.diff(ids)<=0):
                raise AssertionError("independent native frame marker decode failed")
            seen.update(map(int,ids))
        return [next(i for i in range(target-3,target+4) if i not in seen) for target in (57,135,189)]

    @staticmethod
    def actual_render(e,root,src,info,plan,label,brief):
        import subprocess
        from unittest.mock import patch
        popen,reader=e.subprocess.Popen,e.ShotReader
        samples,muxes=[],[]
        class Reader(reader):
            def get(self,*a,**kw):
                fr=super().get(*a,**kw)
                samples.append(self.sample_time)
                return fr
        def mux(cmd,*args,**kwargs):
            cmd=list(cmd)
            if "-map" in cmd and "1:a" in cmd:
                i=cmd.index("-i",cmd.index("-i")+1)
                del cmd[i:i+2]
                for flag,value in (("-map","1:a"),("-c:a","copy")):
                    i=next(i for i in range(len(cmd)-1) if cmd[i:i+2]==[flag,value])
                    del cmd[i:i+2]
                cmd.insert(-1,"-an")
                assert "unused-no-audio" not in cmd
                muxes.append(True)
            return popen(cmd,*args,**kwargs)
        style=dict(contrast=1.,sat=1.,looks=True,grade=False,sharpen=0.,
                   vignette=False,grain=0.,loop=True,glow=0.,no_flash=brief["no_flash"])
        out=root/(label+".mp4")
        with patch.object(e,"master_audio",return_value="unused-no-audio"), \
             patch.object(e,"pick_encoder",return_value="libx264"),patch.object(e,"ShotReader",Reader), \
             patch.object(e.subprocess,"Popen",side_effect=mux),patch.dict(e.os.environ,EDITOR_RIFE="off"):
            e.render(plan,[str(src)],[info],root,None,None,out,style,"crop",None,None)
        assert muxes==[True]
        assert not subprocess.check_output([e.FFPROBE,"-v","error","-select_streams","a",
            "-show_entries","stream=index","-of","csv=p=0",str(out)]).strip()
        raw=subprocess.check_output([e.FFMPEG,"-v","error","-i",str(out),"-vf",
                        "scale=24:42:flags=area","-f","rawvideo","-pix_fmt","gray","-"],timeout=60)
        frames=np.frombuffer(raw,np.uint8).reshape(-1,42,24)
        assert len(frames)==len(samples)==240 and all(t is not None for t in samples)
        return out,frames,samples

    def test_real_source_sampling_miss_is_caught_only_for_explicit_no_flash_brief(self):
        import hashlib
        import json
        from pathlib import Path
        import tempfile
        from unittest.mock import patch
        import cv2
        import editor_ai as e
        w,h,fps=180,320,60
        with tempfile.TemporaryDirectory() as td,patch.multiple(e,W=w,H=h,FPS=fps):
            root=Path(td)
            blanks=self.missed_native_frames(e,root,540)
            rng=np.random.default_rng(42)
            texture=cv2.resize(rng.integers(55,200,(20,12),dtype=np.uint8),(w,h),interpolation=cv2.INTER_NEAREST)
            frames=[]
            for i in range(270):
                g=np.roll(texture,i//2,axis=1).copy()
                cv2.rectangle(g,(30+(i//3)%85,110),(50+(i//3)%85,145),229,-1)
                frames.append(cv2.cvtColor(g,cv2.COLOR_GRAY2BGR))
            clean=np.stack(frames)
            source=np.concatenate((clean,clean))
            source[blanks]=0
            src=root/"same-source.mkv"
            self.source(e,src,source)
            digest=hashlib.sha256(src.read_bytes()).hexdigest()
            info=e.media_info(str(src))
            self.assertFalse(info["has_audio"])
            with patch.object(e,"face_detector",return_value=None),patch.object(e,"person_segmenter",return_value=None), \
                 patch.object(e,"person_size",return_value=None),patch.dict(e.os.environ,EDITOR_SCENES="off"):
                ana=e.analyze(str(src),info,None)
            info["box"]=ana["box"]
            self.assertTrue(all(not 0.<t<4. for t in (ana.get("cut_times") or [])))
            self.assertLess(e.window_penalty(ana,0.,4.,False),3.)
            _,brief=e.momentum.parse_brief("Visual montage edit no flashes")
            self.assertIs(brief["no_flash"],True)
            plan=[e.shot(0,0.,4.,t0=0.,zoom="static",base=1.,zi=0.,no_track=True)]
            repaired=[dict(plan[0],s=4.5)]
            before,bframes,bt=self.actual_render(e,root,src,info,plan,"before",brief)
            after,aframes,at=self.actual_render(e,root,src,info,repaired,"after",brief)
            # Same source identity, 240 real displayed frames on both
            # clocks; only the chosen source window differs.
            self.assertEqual(hashlib.sha256(src.read_bytes()).hexdigest(),digest)
            self.assertEqual(bt,at)
            def dark(f):
                return np.flatnonzero((f.mean((1,2))<5)&(f.reshape(len(f),-1).std(1)<3)).tolist()
            self.assertEqual(dark(bframes),blanks)
            self.assertEqual(dark(aframes),[])
            ordinary=e.qc_render(before,plan,[],4.,srcs=[str(src)],ans=[ana],black_policy=(0.,0.,0.))
            strict=e.qc_render(before,plan,[],4.,srcs=[str(src)],ans=[ana],black_policy=(0.,0.,0.),no_flash=brief["no_flash"])
            fixed=e.qc_render(after,repaired,[],4.,srcs=[str(src)],ans=[ana],black_policy=(0.,0.,0.),no_flash=brief["no_flash"])
            for key in ("black","flashcut","frozen","soft","repeat"):
                self.assertEqual(ordinary[key],[])
                self.assertEqual(fixed[key],[])
            self.assertEqual(strict["black"],[0])
            self.assertEqual(strict["black_flicker_spans"],[(round(i/60,4),.0167,0) for i in blanks])
            self.assertEqual(critic.black_flicker_counts(strict),{0:3})
            self.assertEqual(e.director.repair_targets(strict,plan),[0])
            self.assertTrue(critic.accept_shot_repair(strict,fixed))
            f=bframes.astype(np.float32)
            jump=[float(min(np.abs(f[i]-f[i-1]).mean(),np.abs(f[i+1]-f[i]).mean())) for i in blanks]
            returned=[float(np.abs(f[i+1]-f[i-1]).mean()) for i in blanks]
            print(json.dumps(dict(actual_unsampled_blacks=blanks,source_cuts=ana.get("cut_times",[]),
                  prior_hard_faults=ordinary["black"],strict_recurrent=strict["black_flicker_spans"],
                  actual_jump=jump,actual_return=returned,source_identity_preserved=True,
                  repaired_frame_count=len(aframes),repair_accepted=True)))
