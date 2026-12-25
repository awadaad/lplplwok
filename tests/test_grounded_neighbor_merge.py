"""Actual decoded silent identity fallback: keep an existing grounded event."""
from contextlib import ExitStack
from pathlib import Path
import copy
import json
import subprocess
import tempfile
import unittest
from unittest import mock

import cv2
import numpy as np

from studio import director


class GroundedNeighborMerge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import editor_ai as e
        cls.e=e;cls.tmp=tempfile.TemporaryDirectory();cls.wd=Path(cls.tmp.name)
        w,h=640,360
        tex=np.random.default_rng(42).integers(30,170,(h,w,3),dtype=np.uint8)
        bright=np.clip(tex.astype(np.int16)+55,0,255).astype(np.uint8)
        dark=np.clip(tex.astype(np.int16)-25,0,255).astype(np.uint8)
        def author(si,variant="normal"):
            path=cls.wd/f"src{si}-{variant}.mp4"
            out=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"mp4v"),30,(w,h))
            if not out.isOpened():raise AssertionError("Silent visual writer unavailable")
            try:
                for j in range(24 if si==2 and variant=="short" else (120,90,30,30)[si]):
                    if si==0:
                        if j<(24 if variant=="short" else 30):
                            im=np.roll(bright,j*9,axis=1).copy();color=(25,35,235)
                            present=(variant!="thin-identity" or j>=15)
                        elif j<90:
                            im=np.roll(dark,j*12,axis=1).copy();color=(215,35,25);present=False
                        else:
                            im=np.roll(bright,j*8,axis=1).copy();color=(25,235,25);present=True
                    elif si==1:
                        im=np.roll(tex,j*8,axis=1).copy();color=(215,35,180);present=False
                    else:
                        im=np.roll(tex,j*8,axis=1).copy();color=(20,220,235) if si==2 else (235,35,25);present=True
                    x=150+int(70*np.sin(j*.19+si))
                    cv2.rectangle(im,(x,85),(x+110,245),color,-1)
                    cv2.circle(im,(x+55,135),23,(185,175,140),-1)
                    if present:cv2.rectangle(im,(4,4),(30,30),(250,250,250),-1)
                    out.write(im)
            finally:out.release()
            return str(path)
        cls.paths=[author(si) for si in range(4)]
        cls.short=[author(0,"short"),*cls.paths[1:]]
        cls.thin=[author(0,"thin-identity"),*cls.paths[1:]]
        cls.both_short=[cls.short[0],cls.paths[1],author(2,"short"),cls.paths[3]]
        subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","lavfi","-i",
                        "anullsrc=r=48000:cl=stereo","-t","2.5","-c:a","aac",str(cls.wd/"audio_master.m4a")],check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @staticmethod
    def marker(im):
        f=im.astype(np.int16);B,G,R=f[:,:,0],f[:,:,1],f[:,:,2]
        return [float(((R-G>70)&(R-B>70)).mean()),
                float(((G-B>85)&(R-B>85)).mean()),
                float(((B-R>80)&(B-G>70)).mean()),
                float(((G-R>80)&(G-B>80)).mean())]

    @staticmethod
    def signature(frame):
        g=cv2.cvtColor(cv2.resize(frame,(160,90)),cv2.COLOR_BGR2GRAY).astype(np.float32).ravel()
        g-=g.mean()
        return g/(np.linalg.norm(g)+1e-8)

    def controls(self,stack):
        e=self.e
        stack.enter_context(mock.patch.object(e,"face_detector",return_value=None))
        stack.enter_context(mock.patch.object(e,"person_segmenter",return_value=None))
        stack.enter_context(mock.patch.object(e,"person_size",return_value=None))
        stack.enter_context(mock.patch.object(e,"scene_cuts",return_value=[])) # actual dense cuts still run
        stack.enter_context(mock.patch.object(e,"vision_describe",return_value=None))
        stack.enter_context(mock.patch.object(e,"aesthetic_scores",return_value=None))
        stack.enter_context(mock.patch.multiple(e,W=320,H=180,FPS=30,_ENC="libx264"))
        stack.enter_context(mock.patch.object(e,"master_audio",return_value="audio_master.m4a"))

    def plan(self,paths):
        e=self.e
        infos=[e.media_info(x) for x in paths];ans=[]
        for si,path in enumerate(paths):
            self.assertFalse(infos[si]["has_audio"])
            an=e.analyze(path,infos[si],None)
            # Independently authored identity stamp read from actual decoded
            # images; not a claim about a real person's face or a model.
            observed=list(e.ffmpeg_frames(path,320,180,fps=4))
            stamp=[float(f[4:12,4:12].mean())>225 for f in observed]
            an.update(person_mode=True,id_ref=True,needs_id=True,main=np.array(stamp[:an["n"]],float),
                      other=np.zeros(an["n"]),vis_ok=False)
            ans.append(an)
        colors=(0,1,2)
        sources=(0,2,3)
        frames=[e.grab_frame(paths[si],.625) for si in sources]
        cards=[dict(n=j+1,source=si,at=.625,fits=[phase]) for j,(si,phase) in enumerate(zip(sources,director.STORY_PHASES))]
        image=e.grid_jpeg(frames)
        def direct(prompt,images=None,**kwargs):
            self.assertEqual(images,[image])
            self.assertEqual(json.loads(prompt.split("Data: ",1)[1])["cards"],cards)
            for i,frame in enumerate(frames):self.assertGreater(self.marker(frame)[colors[i]],.02)
            return dict(hook=1,payoff=2,resolution=3,intent="grounded red arrival, gold payoff, blue resolution")
        story=director.story_treatment(cards,[.5,.5,.5],dict(brief="A red arrival, golden payoff and blue resolution"),direct,image)
        self.assertIsNotNone(story)
        story["status"]="directed"
        start=.4 if paths[0]==self.short[0] else .5 # original short scene still independently confirmed
        plan=[e.shot(0,start,.5,.6,t0=0.,story_phase="hook",story_target=story["anchors"]["hook"]),
              e.shot(1,.5,1.,1.3,t0=.5),
              e.shot(2,.4 if paths[2]==self.both_short[2] else .5,.5,.6,t0=1.5,story_phase="payoff",story_target=story["anchors"]["payoff"]),
              e.shot(3,.5,.5,.6,t0=2.,story_phase="resolution",story_target=story["anchors"]["resolution"])]
        self.assertTrue(all(x["retained"] for x in director.story_alignment(plan,story)))
        self.assertFalse(e.shot_is_them(ans[1],.5,1.8)[0])
        for p in (plan[0],*plan[2:]):
            self.assertTrue(e.shot_is_them(ans[p["src"]],p["s"],p["s"]+p["span"])[0])
            self.assertTrue(e.shot_is_clean(ans[p["src"]],p["s"],p["s"]+p["span"]))
        return plan,story,ans,infos

    def render(self,name,plan,story,paths,infos):
        e=self.e
        for p in plan:
            p.update(zoom="static",base=1.,zi=0.,no_track=True,hits=[],flash=False,rgb=False,
                     tin=None,tout=None,look="film")
        out=self.wd/f"{name}.mp4"
        neutral=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,vignette=False,sharpen=0.)
        e.render(plan,paths,infos,self.wd,"silent.wav",None,out,neutral,"crop",None,None)
        pictures=list(e.ffmpeg_frames(out,320,180,fps=30))
        self.assertEqual(len(pictures),75)
        self.assertEqual(e.qc_render(out,plan,[],2.5).get("notes"),[])
        return pictures,director.story_alignment(plan,story,rendered=True)

    def test_actual_safe_merge_preserves_grounded_neighbor(self):
        e=self.e
        with ExitStack() as stack:
            self.controls(stack)
            plan,story,ans,infos=self.plan(self.paths)
            self.assertEqual(ans[0]["cut_times"],[1.,3.])
            self.assertFalse(e.shot_is_clean(ans[0],.5,1.4))
            self.assertTrue(e.shot_is_clean(ans[0],.05,.95))
            self.assertTrue(e.shot_is_them(ans[0],.05,.95)[0])
            self.assertEqual(e.window_penalty(ans[0],.05,.95,False),0.)
            before=copy.deepcopy(plan);after=copy.deepcopy(plan)
            # Toggle only the new retention opportunity for an actual
            # paired render of the preceding generic enforcement.
            with mock.patch.object(e,"_retained_neighbor_merge_start",return_value=None):
                self.assertEqual(e.enforce_identity(before,ans),(0,1))
            self.assertEqual(e.enforce_identity(after,ans),(0,1))
            self.assertAlmostEqual(before[0]["s"],3.05)
            self.assertAlmostEqual(after[0]["s"],.06)
            self.assertEqual([(p["t0"],p["dur"],p["span"],p["speed"]) for p in before],
                             [(p["t0"],p["dur"],p["span"],p["speed"]) for p in after])
            self.assertEqual(before[1:],after[1:])
            for p in after:
                self.assertTrue(e.shot_is_them(ans[p["src"]],p["s"],p["s"]+p["span"])[0])
                self.assertTrue(e.shot_is_clean(ans[p["src"]],p["s"],p["s"]+p["span"]))
            self.assertEqual(sum(r["retained"] for r in director.story_alignment(before,story)),2)
            self.assertTrue(all(r["retained"] for r in director.story_alignment(after,story)))
            old,old_ev=self.render("generic-merge",before,story,self.paths,infos)
            new,new_ev=self.render("grounded-merge",after,story,self.paths,infos)
            self.assertEqual(sum(r["retained"] for r in old_ev),2)
            self.assertEqual(sum(r["retained"] for r in new_ev),3)
            old_color=np.mean([self.marker(f) for f in old[:45]],axis=0)
            new_color=np.mean([self.marker(f) for f in new[:45]],axis=0)
            self.assertLess(old_color[0],.001);self.assertGreater(old_color[3],.05)
            self.assertGreater(new_color[0],.05);self.assertLess(new_color[3],.001)
            event=new_ev[0];self.assertLess(event["source_error_s"],1/30)
            source=list(e.ffmpeg_frames(self.paths[0],320,180,fps=30))
            actual=new[event["output_frame"]]
            scores=[float(self.signature(f)@self.signature(actual)) for f in source]
            closest=int(np.argmax(scores))
            self.assertLessEqual(abs(closest-round(.625*30)),1)
            self.assertGreater(scores[closest],.90)
            self.assertGreater(scores[closest]-sorted(scores,reverse=True)[1],.10)
            self.assertEqual([(r["output_frame"],r["source_sample_s"]) for r in old_ev[1:]],
                             [(r["output_frame"],r["source_sample_s"]) for r in new_ev[1:]])
            print("grounded neighbour actual markers old/new:",old_color.tolist(),new_color.tolist(),
                  "event",event,"closest source frame",closest,"similarity",scores[closest])

    def test_local_impossibility_alternate_safe_direction_preserves_both_events(self):
        e=self.e
        with ExitStack() as stack:
            self.controls(stack)
            for label,paths in (("too-short",self.short),("thin-identity",self.thin)):
                with self.subTest(label=label):
                    plan,story,ans,infos=self.plan(paths)
                    if label=="too-short":
                        self.assertEqual(ans[0]["cut_times"],[.8,3.])
                    else:
                        self.assertEqual(np.flatnonzero(ans[0]["main"][:4]).tolist(),[2,3])
                    self.assertIsNone(e._retained_neighbor_merge_start(plan[0],plan[1],ans[0],.9,3.95,.5,[]))
                    before=copy.deepcopy(plan);after=copy.deepcopy(plan)
                    with mock.patch.object(e,"_prefer_following_grounded_merge",return_value=False):
                        self.assertEqual(e.enforce_identity(before,ans),(0,1))
                    self.assertEqual(e.enforce_identity(after,ans),(0,1))
                    self.assertAlmostEqual(before[0]["s"],3.05)
                    self.assertEqual(after[0],plan[0])
                    self.assertEqual(after[2],before[2])
                    self.assertEqual([p["src"] for p in after],[0,2,3])
                    self.assertAlmostEqual(after[1]["s"],0.)
                    self.assertEqual([(p["t0"],p["dur"]) for p in before],[(0.,1.5),(1.5,.5),(2.,.5)])
                    self.assertEqual([(p["t0"],p["dur"]) for p in after],[(0.,.5),(.5,1.5),(2.,.5)])
                    for p in after:
                        self.assertEqual(e.shot_is_them(ans[p["src"]],p["s"],p["s"]+p["span"]),(True,1.))
                        self.assertTrue(e.shot_is_clean(ans[p["src"]],p["s"],p["s"]+p["span"]))
                        self.assertEqual(e.window_penalty(ans[p["src"]],p["s"],p["s"]+p["span"],False),0.)
                    old,old_ev=self.render(label+"-before",before,story,paths,infos)
                    new,new_ev=self.render(label+"-alternate",after,story,paths,infos)
                    self.assertEqual(sum(r["retained"] for r in old_ev),2)
                    self.assertEqual(sum(r["retained"] for r in new_ev),3)
                    old_red=np.mean([self.marker(f)[0] for f in old[:15]])
                    new_red=np.mean([self.marker(f)[0] for f in new[:15]])
                    old_gold=np.mean([self.marker(f)[1] for f in old[15:60]])
                    new_gold=np.mean([self.marker(f)[1] for f in new[15:60]])
                    self.assertLess(old_red,.001);self.assertGreater(new_red,.05)
                    self.assertLess(old_gold,.035);self.assertGreater(new_gold,.05)
                    self.assertEqual(old_ev[1]["source_sample_s"],new_ev[1]["source_sample_s"])
                    self.assertEqual([old_ev[1]["output_frame"],new_ev[1]["output_frame"]],[51,46])
                    self.assertEqual(old_ev[2],new_ev[2])
                    self.assertTrue(all(r["source_error_s"]<1/30 for r in new_ev))
                    print("actual alternate grounded merge",label,"red",old_red,new_red,"gold",old_gold,new_gold,
                          "source receipts",new_ev)

    def test_both_directions_impossible_keeps_confirmed_safe_fallback(self):
        e=self.e
        with ExitStack() as stack:
            self.controls(stack)
            plan,story,ans,infos=self.plan(self.both_short)
            self.assertEqual(ans[0]["cut_times"],[.8,3.])
            self.assertAlmostEqual(ans[2]["dur"],.8)
            used=[(p["src"],p["s"],p["s"]+p["span"]) for p in plan]
            self.assertFalse(e._prefer_following_grounded_merge(plan,1,ans,used))
            self.assertEqual(e.enforce_identity(plan,ans),(0,1))
            self.assertAlmostEqual(plan[0]["s"],3.05)
            for p in plan:
                self.assertTrue(e.shot_is_them(ans[p["src"]],p["s"],p["s"]+p["span"])[0])
                self.assertTrue(e.shot_is_clean(ans[p["src"]],p["s"],p["s"]+p["span"]))
            images,evidence=self.render("both-impossible",plan,story,self.both_short,infos)
            self.assertEqual(sum(r["retained"] for r in evidence),2)
            self.assertLess(np.mean([self.marker(f)[0] for f in images[:45]]),.001)

    def test_alternate_direction_abstains_for_protected_timing_or_boundary(self):
        e=self.e
        with ExitStack() as stack:
            self.controls(stack)
            plan,_,ans,_=self.plan(self.short)
            def choose(p):
                used=[(q["src"],q["s"],q["s"]+q["span"]) for q in p]
                return e._prefer_following_grounded_merge(p,1,ans,used)
            self.assertTrue(choose(plan))
            for i,key,value in ((0,"beats",[.1]),(1,"is_drop",True),(2,"hit_sync",0.),
                                (2,"tin","flash"),(0,"title","Arrival"),(1,"story_phase","hook"),
                                (2,"story_target",None),(2,"t0",1.55),(0,"ramp",True)):
                other=copy.deepcopy(plan);other[i][key]=value
                self.assertFalse(choose(other),(i,key,value))
            impulse=copy.deepcopy(plan)
            impulse[2]["story_target"]["temporal"]={"source":2,"measured_impulse":.65}
            self.assertFalse(choose(impulse))

    def test_unverified_timed_or_occupied_neighbor_does_not_authorize_shift(self):
        e=self.e
        with ExitStack() as stack:
            self.controls(stack)
            plan,_,ans,_=self.plan(self.paths)
            q,p=plan[:2]
            def choose(a=q,b=p,occupied=()):
                return e._retained_neighbor_merge_start(a,b,ans[0],.9,3.95,.5,occupied)
            self.assertIsNotNone(choose())
            for key,value in (("story_target",None),("ramp",True),("pulse",True),("loop_tail",True),
                              ("ref_still",True),("beats",[.1]),("hit_sync",0.),("hits",[(.1,"rewind",1,None)])):
                self.assertIsNone(choose(dict(q,**{key:value})))
            self.assertIsNone(choose(b=dict(p,story_target=q["story_target"])))
            self.assertIsNone(choose(b=dict(p,story_phase="hook")))
            self.assertIsNone(choose(b=dict(p,beats=[.1])))
            self.assertIsNone(choose(occupied=[(0,.2,.3)]))
