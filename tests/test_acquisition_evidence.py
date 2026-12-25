"""Actual silent decoded source-window evidence; deterministic annotations only."""
import copy
import hashlib
import random
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np


class AcquisitionWindowEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import editor_ai as e
        cls.e=e
        cls.tmp=tempfile.TemporaryDirectory()
        cls.path=Path(cls.tmp.name)/"title-action.mp4"
        w,h=640,480
        out=cv2.VideoWriter(str(cls.path),cv2.VideoWriter_fourcc(*"mp4v"),30,(w,h))
        if not out.isOpened():
            raise AssertionError("Silent visual writer unavailable")
        rng=np.random.default_rng(42)
        tex=rng.integers(30,180,(h,w,3),dtype=np.uint8)
        try:
            for i in range(180):
                if i<30:
                    im=np.full((h,w,3),(10,10,20),np.uint8)
                    cv2.putText(im,"TITLE",(85,260),cv2.FONT_HERSHEY_SIMPLEX,3,(230,230,230),7)
                else:
                    im=np.roll(tex,i*7,axis=1).copy()
                    x=int((i-30)*9%440)
                    cv2.rectangle(im,(x,110),(x+140,360),(40,190,40),-1)
                    cv2.putText(im,"ACTION",(12,50),cv2.FONT_HERSHEY_SIMPLEX,1.4,(250,250,250),4)
                out.write(im)
        finally:
            out.release()
        cls.info=e.media_info(str(cls.path))
        assert not cls.info["has_audio"]
        with mock.patch.object(e,"face_detector",return_value=None), \
                mock.patch.object(e,"person_segmenter",return_value=None), \
                mock.patch.object(e.cv2,"HOGDescriptor",side_effect=RuntimeError()), \
                mock.patch.object(e,"scene_cuts",return_value=[]):
            cls.raw=e.analyze(str(cls.path),cls.info,lambda *a,**k:None)
        cls.meta=dict(vid="authored-control",sha256=hashlib.sha256(cls.path.read_bytes()).hexdigest())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_actual_sparse_title_label_cannot_discard_adjacent_action(self):
        e=self.e
        an=copy.deepcopy(self.raw)
        self.assertIn(1.,an["cut_times"])
        samples=list(e.ffmpeg_frames(self.path,320,240,fps="1/1.500"))
        self.assertEqual(len(samples),4)
        self.assertLess(float(samples[0].mean()),25)
        self.assertTrue(all(float(f.mean())>80 for f in samples[1:]))
        self.assertGreater(float(min(an["qbin"][4:8])),e.MIN_QUALITY)
        a,b=1.125,1.625
        self.assertTrue(e.shot_is_clean(an,a,b))
        old=copy.deepcopy(an)
        old["ai_bad"]=np.zeros(an["n"])
        old["ai_bad"][:6]=1 # actual previous projection (next label overwrites from 1.5s)
        self.assertEqual(e.window_penalty(old,a,b,True),3.)
        self.assertFalse(any(abs(c["t"]-1.375)<1e-8 for c in e.collect_cands([old],.5,random.Random(1))))
        reply=dict(tiles=[dict(n=i+1,bad=(i==0),hype=5,subject=(i==0),
                               type="face" if i==0 else "action") for i in range(len(samples))])
        # These labels are deterministic control inputs, not model inference;
        # bad title correct, subject-positive intentionally tests leakage.
        with mock.patch.dict(e.AI,dict(ok=True,pause_until=0)),mock.patch.object(e,"ai_json",return_value=reply):
            self.assertTrue(e.ai_label_footage([str(self.path)],[self.info],[an],"Action",None,lambda *a,**k:None))
        self.assertEqual(an["ai_bad"][:4].sum(),4)
        self.assertEqual(an["ai_bad"][4:6].sum(),0)
        self.assertTrue(np.all(np.isnan(an["ai_subject"][4:6])))
        self.assertEqual(an["ai_face"][4:6].sum(),0)
        self.assertEqual(e.window_penalty(an,a,b,True),0.)
        self.assertTrue(any(abs(c["t"]-1.375)<1e-8 for c in e.collect_cands([an],.5,random.Random(1))))
        self.assertGreaterEqual(e.window_penalty(an,.25,.75,True),3.)
        print("Actual title/action source cut 1.000s; correct sparse bad label penalty 3→0, strong action restored; title rejected, adjacent identity remains unknown.")

    def test_verified_receipt_only_counts_real_bounded_eligible_decoded_moments(self):
        e=self.e
        an=copy.deepcopy(self.raw)
        self.assertEqual(an["acquisition_quality_bins"],24)
        # Title text, heatmap, and declared relevance metadata aren't proof.
        meta=dict(self.meta,official=True,rel=1.,title="ACTION",preview_match_t=[2.5])
        r=e.acquisition_receipt(an,self.info,meta)
        self.assertEqual(r["quality"],"verified")
        self.assertEqual(r["identity"],"not_required")
        self.assertEqual(r["relevance"],"unavailable")
        self.assertEqual(r["windows"],[])
        # Ground truth of this authored fixture (not external/model media):
        # title before 1s, action from actual decoded cut to 6s.
        an["acquisition_relevance_windows"]=[dict(start=1.,end=6.,verified=True)]
        r=e.acquisition_receipt(an,self.info,meta)
        self.assertEqual(r["relevance"],"verified")
        self.assertTrue(r["windows"])
        self.assertTrue(all(1.<=w["start"]<w["end"]<=6. for w in r["windows"]))
        self.assertTrue(all(a["end"]<=b["start"] for a,b in zip(r["windows"],r["windows"][1:])))
        seconds=sum(w["end"]-w["start"] for w in r["windows"])
        self.assertGreater(seconds,3.)
        self.assertLessEqual(seconds,5.)
        print("Actual authorized fixture eligible sampled windows:",r["windows"],"seconds",seconds,"not raw",r["duration"])
        for bad in (dict(an,acquisition_quality_bins=0),dict(an,acquisition_quality_bins=4),
                    dict(an,qbin=np.zeros(an["n"])),dict(an,acquisition_relevance_windows=[]),
                    dict(an,acquisition_relevance_windows=[dict(start=1.,end=9.,verified=True)]),
                    dict(an,acquisition_relevance_windows=[dict(start=1.,end=6.,verified=False)])):
            self.assertEqual(e.acquisition_receipt(bad,self.info,meta)["windows"],[])
        self.assertEqual(e.acquisition_receipt(an,self.info,dict(meta,sha256="invalid"))["windows"],[])

    def test_identity_receipt_requires_confirmed_local_observations_not_padding(self):
        e=self.e
        an=copy.deepcopy(self.raw)
        an.update(person_mode=True,needs_id=True,id_ref=True,main=np.ones(an["n"]),
                  other=np.zeros(an["n"]))
        meta=dict(self.meta,person_name_only=True)
        self.assertEqual(e.acquisition_receipt(an,self.info,meta,True)["windows"],[])
        def track(indices,ident="confirmed"):
            # Controlled annotation of actual visible marker times, not
            # face detection or real-world identity accuracy evidence.
            return dict(si=0,lab="main",ident=ident,osims=[e.ID_SURE+.1]*len(indices),
                        obs=[(i,np.ones(4),(.5,.5,.3,.3),1.) for i in indices])
        # A positive observation in title shot at .625s cannot extend into
        # action at 1.0s; neighbouring action remains unknown.
        e.mark_tracks([an],[track([0,2])])
        self.assertEqual(an["main"][4:6].sum(),0)
        self.assertFalse(e.shot_is_them(an,1.,1.5)[0])
        self.assertEqual(e.acquisition_receipt(an,self.info,meta,True)["windows"],[])
        # Consecutive observed action marker times: bounded between actual
        # observations; a model-positive still or probable track isn't enough.
        e.mark_tracks([an],[track([6,8,10,12,14,16,18,20])])
        # A visual cluster can be an unrelated recurring co-star: require
        # explicit externally verified name/entity binding, not id_ref alone.
        self.assertTrue(an["acquisition_identity_windows"])
        self.assertFalse(an["acquisition_identity_reference_verified"])
        self.assertEqual(e.acquisition_receipt(an,self.info,meta,True)["windows"],[])
        an["acquisition_identity_reference_verified"]=True
        r=e.acquisition_receipt(an,self.info,meta,True)
        self.assertEqual((r["identity"],r["relevance"]),("verified","verified"))
        self.assertTrue(r["windows"])
        self.assertTrue(all(1.625<=w["start"]<w["end"]<=5.125 for w in r["windows"]))
        self.assertEqual(e.acquisition_receipt(an,self.info,self.meta,True)["windows"],[]) # scene unspecified verification
        e.mark_tracks([an],[track([6,8,10,12,14,16,18,20],"probable")])
        self.assertFalse(an["acquisition_identity_reference_verified"])
        an["acquisition_identity_reference_verified"]=True
        self.assertEqual(e.acquisition_receipt(an,self.info,meta,True)["windows"],[])
        print("Confirmed annotated track windows:",r["windows"],"unknown / probable / cross-cut positives not counted.")

    def test_coarse_uncertainty_does_not_inherit_a_label(self):
        e=self.e
        an=dict(dur=4.,n=16,scene=np.zeros(16))
        an["scene"][4]=1
        self.assertEqual(e._source_observation_bins(an,.75,0,9),(0,4))
        self.assertIsNone(e._source_observation_bins(an,1.1,0,9))
        self.assertEqual(e._source_observation_bins(an,1.6,0,9),(5,9))
        an["cut_times"]=[1.1]
        self.assertIsNone(e._source_observation_bins(an,1.1,0,9))
        self.assertEqual(e._source_observation_bins(an,.75,0,9),(0,4))


class MixedCadenceEvidence(unittest.TestCase):
    def test_decoded_local_smooth_chapter_does_not_inherit_global_choppiness(self):
        import subprocess
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"mixed_cadence.mp4"
            w,h=640,480
            X,Y=np.meshgrid(np.arange(w),np.arange(h))
            rng=np.random.default_rng(42)
            # Fine non-block-aligned texture, large visible motion. Same
            # authored material in each chapter; only frame cadence changes.
            texture=rng.integers(-45,46,(h,w,3))
            waves=(30*np.sin(X/20)+18*np.cos((X+Y)/31))[:,:,None]
            base=np.clip(texture+waves+np.array([95,105,115]),0,255).astype(np.uint8)
            cmd=[e.FFMPEG,"-v","error","-nostdin","-y","-f","rawvideo","-pix_fmt","bgr24",
                 "-s",f"{w}x{h}","-r","30","-i","-","-an","-c:v","libx264","-threads","2",
                 "-preset","ultrafast","-crf","18",str(path)]
            with subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
                for i in range(360):
                    k=(i//5)*5 if i<270 else i
                    im=np.roll(base,k*11,axis=1).copy()
                    x=int(k*8%450)
                    cv2.rectangle(im,(x,70),(x+145,390),(20,230,60),-1)
                    cv2.putText(im,"ACTION",(12,50),cv2.FONT_HERSHEY_SIMPLEX,1.4,(250,250,250),4)
                    proc.stdin.write(im.tobytes())
                proc.stdin.close()
                err=proc.stderr.read()
                self.assertEqual(proc.wait(),0,err.decode("utf-8","replace"))
            info=e.media_info(path)
            self.assertFalse(info["has_audio"])
            self.assertAlmostEqual(info["duration"],12.)
            frames=list(e.ffmpeg_frames(path,64,36,fps=30))
            self.assertEqual(len(frames),360)
            differences=np.array([np.abs(b.astype(np.int16)-a).mean() for a,b in zip(frames,frames[1:])])
            early,late=float((differences[15:250]<.25).mean()),float((differences[285:340]<.25).mean())
            self.assertGreater(early,.7)
            self.assertLess(late,.05)
            self.assertGreater(float(differences[285:340].mean()),5.)
            with mock.patch.object(e,"face_detector",return_value=None), \
                    mock.patch.object(e,"person_segmenter",return_value=None), \
                    mock.patch.object(e.cv2,"HOGDescriptor",side_effect=RuntimeError()), \
                    mock.patch.object(e,"scene_cuts",return_value=[]):
                visual=e.analyze_video(path,info)
                with mock.patch.object(e,"analyze_video",return_value=visual):
                    an=e.analyze(path,info,lambda *a,**k:None)
            extra=an["qinfo"]
            self.assertLess(extra["block"],1.5)
            self.assertLess(extra["eff_fps"],15.)
            previous=dict(extra)
            local=previous.pop("local_smooth_cadence")
            old_q,old_clip,old_reasons=e.quality_scores(visual,previous,visual["box"])
            self.assertEqual(an["qclip"],old_clip)
            self.assertEqual(an["qreasons"],old_reasons)
            self.assertTrue(all(not v for v in local[:36]))
            self.assertTrue(all(local[37:42]))
            np.testing.assert_array_equal(an["qbin"][:36],old_q[:36])
            self.assertTrue(np.all(old_q[37:42]<e.MIN_QUALITY))
            self.assertTrue(np.all(an["qbin"][37:42]>e.MIN_QUALITY))
            # The clean known relevant chapter can now count; a whole-source
            # score or a raw duration cannot fabricate any usable interval.
            an["acquisition_relevance_windows"]=[dict(start=9.25,end=10.5,verified=True)]
            meta=dict(vid="authored-mixed-cadence",sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            old=dict(an,qbin=old_q)
            self.assertEqual(e.acquisition_receipt(old,info,meta)["windows"],[])
            result=e.acquisition_receipt(an,info,meta)
            self.assertEqual(result["windows"],[dict(start=9.25,end=10.5)])
            self.assertEqual(e.window_penalty(dict(old,strict_q=True),9.25,10.25),1.)
            self.assertEqual(e.window_penalty(dict(an,strict_q=True),9.25,10.25),0.)
            self.assertEqual(e.window_penalty(dict(an,strict_q=True),2.,3.),e.window_penalty(dict(old,strict_q=True),2.,3.))
            # Same actual decoded source ending. The former centered 1s
            # support had to stop at the clip boundary and lost the final
            # two bins even with a fully observed preceding second.
            self.assertTrue(all(local[-4:]))
            centered=list(local)
            centered[-2:]=[False,False]  # exact previously measured centered mask
            centered_q=e.quality_scores(visual,dict(extra,local_smooth_cadence=centered),visual["box"])[0]
            tail=dict(an,acquisition_relevance_windows=[dict(start=10.5,end=12.,verified=True)])
            before_tail=e.acquisition_receipt(dict(tail,qbin=centered_q),info,meta)
            after_tail=e.acquisition_receipt(tail,info,meta)
            self.assertEqual(before_tail["windows"],[dict(start=10.5,end=11.5)])
            self.assertEqual(after_tail["windows"],[dict(start=10.5,end=12.)])
            np.testing.assert_array_equal(an["qbin"][:36],centered_q[:36])
            print("Actual closing interval verified seconds 1.0→1.5, true source edge not padded.")
            # A quiet or incomplete decode cannot reclaim quality; fixed
            # codec/resolution/lighting/blur factors still dominate even
            # when the actual local cadence is smooth.
            with mock.patch.object(e,"ffmpeg_frames",return_value=iter(frames[:300])):
                self.assertIsNone(e._local_smooth_cadence(path,12.))
            with mock.patch.object(e,"ffmpeg_frames",return_value=iter([frames[0]]*360)):
                self.assertFalse(any(e._local_smooth_cadence(path,12.)))
            false_flag=dict(previous,local_smooth_cadence=[1]*len(local))
            np.testing.assert_array_equal(e.quality_scores(visual,false_flag,visual["box"])[0],old_q)
            for altered in (dict(extra,h_native=240),dict(extra,block=2.2)):
                degraded=e.quality_scores(visual,altered,visual["box"])[0]
                self.assertTrue(np.all(degraded[37:42]<e.MIN_QUALITY))
            dark=dict(visual,q_lum=[10.]*len(old_q),q_p95=[30.]*len(old_q))
            self.assertTrue(np.all(e.quality_scores(dark,extra,visual["box"])[0][37:42]<e.MIN_QUALITY))
            blur=dict(visual,q_ratio=[.15]*len(old_q),q_lap=[15.]*len(old_q),q_mf=[4.]*len(old_q))
            self.assertTrue(np.all(e.quality_scores(blur,extra,visual["box"])[0][37:42]<e.MIN_QUALITY))
            print("Actual decoded repeating/smooth shares",early,late,"global eff fps",extra["eff_fps"],
                  "clip quality unchanged",old_clip,"old/new smooth qbin",old_q[37],an["qbin"][37],
                  "verified local windows",result["windows"])


if __name__=="__main__":
    unittest.main()
