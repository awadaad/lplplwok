"""Actual silent decoded controls for objective continuation, not creative preference."""
from contextlib import closing, ExitStack
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from unittest import mock

import numpy as np
from studio import competition, checkpoints, director
from studio.speech import Cancelled


def selection(root, records, kinds, sources, brief, fixed=None, store=None, restore=False):
    root.mkdir(exist_ok=True)
    calls=[]
    def provider(paths,settings,progress,work,**kw):
        if restore:raise AssertionError("verified trial was unexpectedly rerendered")
        seed=kw["seed"]
        calls.append(seed)
        if seed>=len(kinds):raise AssertionError("unnecessary candidate")
        kind=kinds[seed]
        if isinstance(kind,Exception):raise kind
        r=copy.deepcopy(records[kind])
        work.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(r["path"],kw["out_path"])
        r["path"]=str(kw["out_path"])
        return r
    opts=dict(ai=False,pace="normal",preview=False,original=True,automusic=False,_music_brief=brief)
    with mock.patch.dict(os.environ,EDITOR_AI="off",EDITOR_REPAIR="0"):
        os.environ.pop("EDITOR_CANDIDATES",None)
        if fixed is not None:os.environ["EDITOR_CANDIDATES"]=str(fixed)
        messages=[]
        def progress(message=None,**_):
            if message:messages.append(message)
        with mock.patch.object(competition,"refresh"):
            result=competition.compete(provider,None,root,root,sources,opts,progress,root,
                    candidate_store=store,reference_loader=lambda *_:None,preview_factory=lambda *_:None)
    with closing(sqlite3.connect(root/"trials.sqlite3")) as db:
        history=[(i,json.loads(report),bool(chosen)) for i,report,chosen in db.execute(
            "SELECT trial,report,chosen FROM trials WHERE job=? ORDER BY trial",(result["competition"]["job"],))]
    assert sum(row[2] for row in history)==1
    return result,calls,history,messages


class ActualStoryContinuationTests(unittest.TestCase):
    def setUp(self):
        import editor_ai as e
        import test_creative_status as fixture_module
        fixture=fixture_module.ExplicitStorySelectionTests
        self.e=e
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.multiple(e,W=fixture.W,H=fixture.H,FPS=fixture.FPS,_ENC="libx264"))
        self.enterContext(mock.patch.object(e,"master_audio",return_value="audio_master.m4a"))
        self.enterContext(mock.patch.dict(os.environ,EDITOR_AI="off",EDITOR_RIFE="off",EDITOR_SCENES="off",EDITOR_REPAIR="0"))
        self.sources=fixture.sources(e,self.root)
        self.source_hashes=[hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in self.sources]
        infos=[e.media_info(p) for p in self.sources];ans=[]
        for p,info in zip(self.sources,infos):
            self.assertFalse(info["has_audio"])
            with mock.patch.object(e,"face_detector",return_value=None),mock.patch.object(e,"person_segmenter",return_value=None), \
                 mock.patch.object(e,"person_size",return_value=None):
                analysis=e.analyze(p,info,None)
            info["box"]=analysis["box"];ans.append(analysis)
        subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","lavfi","-i","anullsrc=r=48000:cl=stereo",
                        "-t","6","-c:a","aac",str(self.root/"audio_master.m4a")],check=True)
        monotone,grounded=fixture.fixture(e,"complete")
        self.assertTrue(e.plan_source_progression(monotone,ans,grounded))
        self.records={};self.visible={};audio=set()
        for kind in ("backward","partial","partial-hook","complete","fallback"):
            plan,story=fixture.fixture(e,"complete" if kind=="partial-hook" else kind)
            if kind=="partial-hook":
                plan[0].pop("story_phase");plan[0].pop("story_target")
            if kind in ("complete","backward"):
                story["progression_policy"]=copy.deepcopy(grounded["progression_policy"])
                for p in plan:p["_audit_progression"]=True
            r,stages=fixture.actual_render(e,self.root,self.sources,infos,ans,plan,story,kind)
            m=competition.inspect_render(r)
            self.assertEqual(m["frames"],180)
            self.assertTrue(m["silent"]);self.assertFalse(any(m["faults_s"].values()))
            audio.add(m["audio_hash"])
            self.records[kind]=r;self.visible[kind]=stages
        self.assertEqual(len(audio),1)
        self.assertEqual(self.visible["backward"],[0,2,1,0,1,2])
        self.assertEqual(self.visible["complete"],[0,0,1,1,2,2])
        self.brief="Tell the story in chronological order"

    def test_paired_actual_story_rescue_fixed_stop_and_bound(self):
        kinds=["backward","partial","complete"]
        fixed,calls,hist,_=selection(self.root/"fixed",self.records,kinds,self.sources,self.brief,fixed=2)
        self.assertEqual(calls,[0,1])
        self.assertEqual(fixed["competition"]["metrics"]["chronology_tier"],1)
        self.assertEqual(fixed["competition"]["candidate_policy"]["mode"],"explicit fixed count")
        result,calls,hist,messages=selection(self.root/"adaptive",self.records,kinds,self.sources,self.brief)
        self.assertEqual(calls,[0,1,2])
        self.assertEqual(result["competition"]["winner"],2)
        m=result["competition"]["metrics"]
        self.assertEqual(m["required_story_evidence"]["anchors_verified"],3)
        self.assertEqual(m["chronology_tier"],0);self.assertEqual(m["frames"],180)
        self.assertEqual(m["audio_hash"],fixed["competition"]["metrics"]["audio_hash"])
        self.assertEqual(hashlib.sha256(Path(result["path"]).read_bytes()).hexdigest(),
                         hashlib.sha256(Path(self.records["complete"]["path"]).read_bytes()).hexdigest())
        self.assertEqual(hist[2][1]["objective_continuation"]["kind"],
                         "retained story anchors but verified chronology violation")
        self.assertEqual(result["competition"]["candidate_policy"]["attempted"],3)
        self.assertEqual(len(result["competition"]["candidate_policy"]["extensions"]),1)
        self.assertEqual(sum("Testing one more candidate" in s for s in messages),1)
        self.assertIn("objective gates clear",result["competition"]["candidate_policy"]["stop_reason"])
        # Exact complementary required phases, not nominal or guessed anchors.
        complement,calls,hist,_=selection(self.root/"complement",self.records,["partial","partial-hook","complete"],
                                         self.sources,"Tell a coherent story")
        self.assertEqual(calls,[0,1,2])
        self.assertEqual(complement["competition"]["metrics"]["required_story_evidence"]["anchors_verified"],3)
        self.assertEqual(hist[2][1]["objective_continuation"]["kind"],"complementary verified story anchors")
        # A crash/resume re-decodes all three saved masters, re-derives the
        # extension from first two actual outputs, and starts no extra render.
        resume=self.root/"resume";resume.mkdir()
        opts=dict(ai=False,pace="normal",preview=False,original=True,automusic=False,_music_brief=self.brief)
        cp=checkpoints.Checkpoint(resume/"checkpoints","a"*32,"adaptive-fixture")
        store=checkpoints.CandidateStore(cp,"fixture",resume,self.sources,opts,0,"",None,[],{})
        resume_kinds=["backward","backward","complete"]
        original,calls,_,_=selection(resume,self.records,resume_kinds,self.sources,self.brief,store=store)
        self.assertEqual(calls,[0,1,2]);self.assertTrue(all(cp.path(f"candidate_{i}").is_file() for i in range(3)))
        restored,calls,_,_=selection(resume,self.records,resume_kinds,self.sources,self.brief,store=store,restore=True)
        self.assertEqual(calls,[]);self.assertEqual(restored["competition"]["resumed_trials"],[0,1,2])
        self.assertEqual(restored["competition"]["winner"],original["competition"]["winner"])
        self.assertEqual(restored["competition"]["metrics"]["audio_hash"],original["competition"]["metrics"]["audio_hash"])
        # A completed clean alternative needs no objective rescue, even though
        # neither technical gate nor this fixture proves human preference.
        clean,calls,_,_=selection(self.root/"clean",self.records,["complete","backward"],self.sources,self.brief)
        self.assertEqual(calls,[0,1]);self.assertEqual(clean["competition"]["candidate_policy"]["extensions"],[])
        missing,calls,_,_=selection(self.root/"missing",self.records,["fallback","fallback"],self.sources,self.brief)
        self.assertEqual(calls,[0,1]);self.assertEqual(missing["competition"]["metrics"]["chronology_tier"],1)
        self.assertIn("no verified feasible",missing["competition"]["candidate_policy"]["stop_reason"])
        # No possible success in the bounded set: don't exceed four actual attempts.
        unresolved,calls,_,_=selection(self.root/"bounded",self.records,["backward","partial","backward","partial"],self.sources,self.brief)
        self.assertEqual(calls,[0,1,2,3])
        self.assertNotEqual(unresolved["competition"]["metrics"]["chronology_tier"],0)
        self.assertEqual(unresolved["competition"]["candidate_policy"]["stop_reason"],"bounded candidate limit reached")
        failed,calls,_,_=selection(self.root/"failed",self.records,["backward","partial",OSError("bounded")],self.sources,self.brief)
        self.assertEqual(calls,[0,1,2]);self.assertEqual(failed["competition"]["trials"],2)
        self.assertIn("did not complete",failed["competition"]["candidate_policy"]["stop_reason"])
        with self.assertRaises(Cancelled):
            selection(self.root/"cancel",self.records,["backward","partial",Cancelled()],self.sources,self.brief)
        self.assertEqual(self.source_hashes,[hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in self.sources])
        print("Actual chronology rescue",self.visible["backward"],"->",self.visible["complete"],
              "fixed tier",fixed["competition"]["metrics"]["chronology_tier"],"adaptive tier",m["chronology_tier"],
              "frames",m["frames"],"attempts",result["competition"]["candidate_policy"]["attempted"])


class ActualVisualContinuationTests(unittest.TestCase):
    """Two genuinely defective decoded masters have complementary clean slots."""
    def test_actual_silent_complementary_frozen_slots(self):
        import editor_ai as e
        import cv2
        w,h,fps=240,144,30
        with tempfile.TemporaryDirectory() as d, ExitStack() as stack:
            root=Path(d)
            stack.enter_context(mock.patch.multiple(e,W=w,H=h,FPS=fps,_ENC="libx264"))
            stack.enter_context(mock.patch.dict(os.environ,EDITOR_AI="off",EDITOR_RIFE="off",EDITOR_SCENES="off",EDITOR_REPAIR="0"))
            stack.enter_context(mock.patch.object(e,"master_audio",return_value="audio_master.m4a"))
            sources=[]
            for j in range(3):
                frames=[]
                for i in range(120):
                    f=np.full((h,w,3),(32+j*15,55,72),np.uint8)
                    x=16 if j==0 else 8+(i*3+j*9)%165
                    cv2.rectangle(f,(x,40),(x+50,86),(240,230,200),-1)
                    cv2.rectangle(f,(x+7,49),(x+25,70),(20,30,40),-1)
                    cv2.circle(f,(190,110),15+j*2,(215,180,90),-1)
                    frames.append(f)
                p=root/f"source-{j}.mkv";sources.append(str(p))
                subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","rawvideo","-pix_fmt","bgr24",
                    "-s",f"{w}x{h}","-r",str(fps),"-i","pipe:0","-an","-threads","1",
                    "-c:v","ffv1","-pix_fmt","bgr0",str(p)],input=np.stack(frames).tobytes(),check=True)
            infos=[e.media_info(p) for p in sources]
            self.assertTrue(all(not inf["has_audio"] for inf in infos))
            subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","lavfi","-i","anullsrc=r=48000:cl=stereo",
                            "-t","3","-c:a","aac",str(root/"audio_master.m4a")],check=True)
            records={};actual={}
            style=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,
                       vignette=False,sharpen=0.)
            for label,order in (("bad-first",(0,1)),("bad-last",(1,0)),("clean",(1,2)),("clean-alt",(2,1))):
                plan=[e.shot(si,.35,1.5,t0=i*1.5,no_track=True,zi=0.,zoom="static",base=1.)
                      for i,si in enumerate(order)]
                path=root/f"{label}.mp4"
                e.render(plan,sources,infos,root,"silent.wav",None,path,style,"crop",None,None)
                qc=e.qc_render(path,plan,[],3.,srcs=sources,black_policy=(0.,0.,0.))
                timeline=[{k:p.get(k) for k in ("t0","dur","src","s","span","speed","zoom","tin","tout","tr_in","story_phase")} for p in plan]
                r=dict(path=str(path),fps=fps,duration=3.,mode="montage",music=False,excerpt=None,sound=None,
                       pace=1.5,timeline=timeline,qc=qc,intentional_silence=True,transitions={},ai=None,w=w,h=h)
                m=competition.inspect_render(r);records[label]=r;actual[label]=m
                self.assertTrue(m["silent"]);self.assertEqual(m["frames"],90)
            self.assertEqual(actual["bad-first"]["faults_s"]["frozen"],[0.])
            self.assertEqual(actual["bad-last"]["faults_s"]["frozen"],[1.5])
            self.assertFalse(any(actual["clean"]["faults_s"].values()))
            self.assertEqual(len({m["audio_hash"] for m in actual.values()}),1)
            kinds=["bad-first","bad-last","clean"]
            fixed,_,_,_=selection(root/"fixed",records,kinds,sources,"A geometric montage",fixed=2)
            result,calls,hist,_=selection(root/"adaptive",records,kinds,sources,"A geometric montage")
            self.assertEqual(calls,[0,1,2]);self.assertEqual(result["competition"]["winner"],2)
            self.assertGreater(fixed["competition"]["metrics"]["freeze_duration"],0.)
            self.assertEqual(result["competition"]["metrics"]["freeze_duration"],0.)
            self.assertEqual(hist[2][1]["objective_continuation"]["kind"],"verified clean alternate output slots")
            # Actual fresh numeric scalar representation and JSON-restored
            # evidence must make the same bounded continuation decision.
            proof={i:copy.deepcopy(hist[i][1]) for i in (0,1)}
            for record in proof.values():
                for p in record["timeline"]:
                    p["src"]=np.int64(p["src"])
                    for k in ("t0","dur","s","span"):p[k]=np.float64(p[k])
                for kind,times in record["metrics"]["faults_s"].items():
                    record["metrics"]["faults_s"][kind]=[np.float64(t) for t in times]
            req=dict(narrative=False,chronology=False)
            fresh=competition.objective_continuation(proof,req)
            restored=competition.objective_continuation({int(k):v for k,v in json.loads(
                json.dumps(proof,default=lambda v:v.item())).items()},req)
            self.assertEqual(fresh,restored)
            self.assertEqual(fresh[0]["kind"],"verified clean alternate output slots")
            self.assertEqual(hashlib.sha256(Path(result["path"]).read_bytes()).hexdigest(),
                             hashlib.sha256(Path(records["clean"]["path"]).read_bytes()).hexdigest())
            no_alternative,calls,_,_=selection(root/"impossible",records,["bad-first","bad-first"],sources,"A geometric montage")
            self.assertEqual(calls,[0,1]);self.assertGreater(no_alternative["competition"]["metrics"]["freeze_duration"],0.)
            self.assertEqual(no_alternative["competition"]["candidate_policy"]["extensions"],[])
            self.assertFalse(any(actual["clean-alt"]["faults_s"].values()))
            self.assertNotEqual(actual["clean"]["decoded_picture_sha256"],actual["clean-alt"]["decoded_picture_sha256"])
            # Two exact copies are not a meaningful alternative. A third
            # independently decoded distinct master is available, but this
            # does not certify its aesthetic superiority or change ranking.
            duplicate,calls,dup_history,_=selection(root/"duplicate",records,["clean","clean","clean-alt"],
                                                    sources,"A geometric montage")
            self.assertEqual(calls,[0,1,2]);self.assertEqual(len(dup_history),3)
            self.assertEqual(dup_history[2][1]["objective_continuation"]["kind"],"exact duplicate completed masters")
            self.assertEqual(dup_history[2][1]["objective_continuation"]["master_sha256"],
                             hashlib.sha256(Path(records["clean"]["path"]).read_bytes()).hexdigest())
            self.assertIn("objective gates clear",duplicate["competition"]["candidate_policy"]["stop_reason"])
            # Equal low-resolution grayscale, audio and clock do not establish
            # exact picture/master identity: an actual metadata-only remux
            # is different bytes and must NOT trigger our exact duplicate guard.
            remux=root/"remux.mp4"
            subprocess.run([e.FFMPEG,"-v","error","-nostdin","-i",records["clean"]["path"],"-map","0",
                            "-c","copy","-metadata","comment=different-container",str(remux)],check=True)
            records["remux"]=dict(records["clean"],path=str(remux))
            remuxed=competition.inspect_render(records["remux"])
            self.assertEqual(remuxed["decoded_picture_sha256"],actual["clean"]["decoded_picture_sha256"])
            self.assertEqual(remuxed["audio_hash"],actual["clean"]["audio_hash"])
            self.assertNotEqual(hashlib.sha256(remux.read_bytes()).hexdigest(),
                                hashlib.sha256(Path(records["clean"]["path"]).read_bytes()).hexdigest())
            _,calls,_,_=selection(root/"equal-sampled",records,["clean","remux"],sources,"A geometric montage")
            self.assertEqual(calls,[0,1])
            # Treat a replaced file as unverified, even if stale decoded
            # metadata and its new byte count look plausible.
            copied=root/"copy.mp4";shutil.copyfile(records["clean"]["path"],copied)
            copies=[dict(records["clean"]),dict(records["clean"],path=str(copied))]
            observed={i:dict(degraded=False,metrics=competition.inspect_render(r),timeline=r["timeline"])
                      for i,r in enumerate(copies)}
            paths={i:(r["path"],r["_decoded_master_signature"]) for i,r in enumerate(copies)}
            self.assertIsNotNone(competition.exact_duplicate_continuation(observed,paths,req))
            shutil.copyfile(records["clean-alt"]["path"],copied)
            self.assertIsNone(competition.exact_duplicate_continuation(observed,paths,req))
            print("Actual complementary QC rescue",fixed["competition"]["metrics"]["freeze_duration"],"->",result["competition"]["metrics"]["freeze_duration"],
                  "frames",result["competition"]["metrics"]["frames"],"attempts",len(hist))


class AdaptiveMetadataGuards(unittest.TestCase):
    def test_missing_clock_soundtrack_or_unproved_faults_cannot_escalate(self):
        required=dict(narrative=False,chronology=False)
        row=dict(degraded=False,metrics=dict(soundtrack_quality_issue=None,frames=90,
                silent=True,intentional_silence=True,av_length_gap_s=0.,video_error_s=0.,over_full_scale=0,
                faults_s={k:[] for k in competition._OBJECTIVE_FAULTS}),timeline=[dict(t0=0.,dur=1.5)])
        bb=copy.deepcopy(row);bb["metrics"]["faults_s"]["frozen"]=[22.]  # no actual output row
        for rejected in (dict(bb,degraded=True),dict(bb,metrics=dict(bb["metrics"],soundtrack_quality_issue="missing")),
                         dict(bb,metrics=dict(bb["metrics"],av_length_gap_s=.5)),bb):
            self.assertIsNone(competition.objective_continuation({0:rejected,1:rejected},required)[0])
        self.assertIsNone(competition.objective_continuation({0:row,1:bb},required)[0])
