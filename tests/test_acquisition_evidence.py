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


if __name__=="__main__":
    unittest.main()
