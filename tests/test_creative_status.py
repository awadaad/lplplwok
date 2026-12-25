from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

from studio import checkpoints, competition, creative_status, director


class CreativeStatusTests(unittest.TestCase):
    def setUp(self):
        self.cards=[dict(n=i+1,source=i,at=1.,fits=list(director.STORY_PHASES)) for i in range(3)]
        self.reply=dict(hook=1,payoff=2,resolution=3,intent="A deliberate beginning, payoff and closing picture")

    def capture(self,result,requested=True,ready=True,paused=False,expected=True,**kw):
        result['creative_evidence']=creative_status.capture(result,model_requested=requested,model_ready=ready,
                        model_paused=paused,story_expected=expected,**kw)
        return result['creative_evidence']

    def story_result(self,reply=None,observed=3):
        treatment=director.story_treatment(self.cards,{},dict(brief='emotional'),
                        mock.Mock(return_value=reply),'numbered evidence')
        if treatment is None:
            return dict(ai='qwen3-vl:8b',story=dict(status='fallback: no valid grounded model treatment'),story_alignment=None)
        story=dict(status='directed',**treatment)
        plan=[dict(src=i,s=.5,span=1.,story_phase=phase,story_target=story['anchors'][phase])
              for i,phase in enumerate(director.STORY_PHASES)]
        for i,p in enumerate(plan[:observed]):
            director.observe_rendered_anchor(p,.99,30*i+15,30,30)
        return dict(ai='qwen3-vl:8b',story=story,story_alignment=director.story_alignment(plan,story,rendered=True))

    def test_installed_paused_model_is_not_creative_success(self):
        for reply in (None,dict(self.reply,hook=9),dict(self.reply,resolution=1)):
            result=self.story_result(reply)
            status=self.capture(result,paused=True)
            self.assertEqual(status['status'],'fallback')
            self.assertEqual(status['story']['retained'],0)
            self.assertEqual(status['validated_advice'],[])
            self.assertEqual(creative_status.message(result),
                'Creative direction fallback: local model paused after failed requests; built-in planning used.')
            self.assertEqual(result['ai'],'qwen3-vl:8b')  # readiness tag unchanged

    def test_validated_advice_is_partial_not_story_direction(self):
        result=self.story_result()
        proposal=dict(preset=sorted(director.PRESETS)[0],pace='slow',palette=sorted(director.PALETTES)[0])
        result['creative_direction']=director.suggest({},mock.Mock(return_value=proposal))
        status=self.capture(result)
        self.assertEqual(status['validated_advice'],['style_proposal'])
        self.assertEqual(status['status'],'partial')
        self.assertIn('no validated story treatment',creative_status.message(result))
        result['creative_direction']=director.suggest({},mock.Mock(return_value=dict(proposal,command='invalid')))
        self.assertEqual(self.capture(result)['status'],'fallback')
        valid_pace=competition.direction(dict(pace=.5,qc=dict(notes=[])),{},mock.Mock(return_value=dict(pace='slow',intent='Contrast')))
        paced=creative_status.update(result,proposal=valid_pace)
        self.assertEqual(paced['status'],'partial')
        self.assertEqual(paced['validated_advice'],['alternative_pace'])
        fallback_pace=competition.direction(dict(pace=.5,qc=dict(notes=[])),{},mock.Mock(return_value=None))
        self.assertEqual(creative_status.update(result,proposal=fallback_pace)['status'],'fallback')

    def test_complete_source_reader_evidence_vs_partial_and_nominal(self):
        complete=self.story_result(self.reply)
        status=self.capture(complete)
        self.assertEqual(status['status'],'directed')
        self.assertEqual(status['story']['retained'],3)
        self.assertIn('3/3 selected story anchors',creative_status.message(complete))
        self.assertIn('Quality is not certified',creative_status.message(complete))
        partial=self.story_result(self.reply,observed=2)
        self.assertEqual(self.capture(partial)['status'],'partial')
        self.assertIn('2/3 selected story anchors',creative_status.message(partial))
        nominal=dict(complete,story_alignment=[dict(phase=p,retained=True) for p in director.STORY_PHASES])
        self.assertEqual(self.capture(nominal)['story']['retained'],0)
        self.assertEqual(nominal['creative_evidence']['status'],'partial')
        # The retained candidate is re-measured after repair, not credited
        # with old source-reader evidence or a merely planned anchor.
        changed=dict(complete,story_alignment=partial['story_alignment'])
        self.assertEqual(creative_status.update(changed)['status'],'partial')
        self.assertEqual(creative_status.update(changed)['story']['retained'],2)
        reversed_=dict(complete,story_alignment=list(complete['story_alignment']))
        reversed_['story_alignment'][0]=dict(reversed_['story_alignment'][0],output_frame=100)
        self.assertEqual(creative_status.update(reversed_)['status'],'partial')

    def test_nonstory_disabled_and_legacy_results_are_usable_not_success_claims(self):
        result=self.story_result()
        self.assertEqual(self.capture(result,requested=False,ready=False)['status'],'no_ai')
        self.assertIn('off or unavailable',creative_status.message(result))
        # Short/talk/template jobs intentionally have no three-beat constraint.
        self.assertFalse(creative_status.expects_story("talk",None,5,None))
        self.assertFalse(creative_status.expects_story("montage",{"template":True},5,None))
        self.assertFalse(creative_status.expects_story("montage",None,2,None))
        self.assertTrue(creative_status.expects_story("montage",None,2,{"status":"fallback: no valid grounded model treatment"}))
        self.assertEqual(self.capture(result,requested=False,ready=False,expected=False)['status'],'not_applicable')
        self.assertEqual(creative_status.message(result),'Three-beat story direction not required for this edit.')
        old=self.story_result(self.reply)
        self.assertEqual(creative_status.update(old),dict(status='unverified'))
        self.assertIn('evidence unavailable',creative_status.message(old))
        saved=checkpoints.result_summary(result)
        recovered=json.loads(json.dumps(saved))
        self.assertEqual(creative_status.update(recovered)['status'],'not_applicable')
        self.assertIn('creative_evidence',checkpoints.CANDIDATE_FIELDS)

    def test_competition_retains_technical_silent_fallback_with_journal_evidence(self):
        metrics=dict(soundtrack=dict(verified=False),watch=dict(joins=[],weak=None,mean_cost=.1),
                    faults_s={k:[] for k in ('black','frozen','flashcut','soft','repeat')},frames=270,
                    silent=True,intentional_silence=True,av_length_gap_s=0,video_error_s=0,
                    over_full_scale=0,near_static_s=[])
        def render(srcs,settings,progress,work,**kw):
            work.mkdir();path=kw['out_path'];path.write_bytes(b'isolated placeholder master')
            sheet=work/'shots.jpg';sheet.write_bytes(b'fixture sheet')
            result=self.story_result()
            result.update(path=path,sheet=sheet,mode='montage',timeline=[dict(dur=3.) for _ in range(3)],
                          excerpt=None,music=False,pace=3.,intentional_silence=True)
            self.capture(result,paused=True)
            return result
        with tempfile.TemporaryDirectory() as d, mock.patch.dict('os.environ',{'EDITOR_AI':'auto','EDITOR_CANDIDATES':'2'}), \
             mock.patch.object(competition,'inspect_render',return_value=metrics), mock.patch.object(competition,'refresh'):
            root=Path(d)
            result=competition.compete(render,mock.Mock(return_value=None),root,root,[],
                dict(ai=True,pace='normal',automusic=False,original=True,preview=False),None,root)
            self.assertFalse(result['degraded'])
            self.assertEqual(result['ai'],'qwen3-vl:8b')
            self.assertEqual(result['creative_evidence']['status'],'fallback')
            self.assertEqual(result['competition']['visual_review_evidence'],'no_validated_pairwise_votes')
            with closing(sqlite3.connect(root/'trials.sqlite3')) as db:
                rows=db.execute('SELECT report,chosen FROM trials ORDER BY trial').fetchall()
            self.assertEqual(len(rows),2)
            self.assertEqual(sum(r[1] for r in rows),1)
            for report,_ in rows:
                report=json.loads(report)
                self.assertFalse(report['degraded'])
                self.assertEqual(report['creative_evidence']['status'],'fallback')


class ExplicitStorySelectionTests(unittest.TestCase):
    BRIEF="cinematic geometric shape study, establish action then resolution"
    ORDER=(2,0,1)
    W,H,FPS=240,144,30

    def test_only_positive_explicit_narrative_requirements(self):
        for brief in (self.BRIEF,"Tell a coherent story","Build a visual narrative",
                      "Tell a nonlinear story with flashbacks","Preserve natural chronology",
                      "Turn this into a story",'subject:"Named film" tell a story'):
            with self.subTest(brief=brief):
                self.assertTrue(director.story_brief_requirements(brief)["narrative"])
        for brief in ("A family story montage","Fast rap montage","Use a flashback montage",
                      "Do not tell a story","Don't tell a nonlinear story","No need to make it a story",
                      "Don't want to create a short narrative","No narrative, just clips","start wide then finish close-up",
                      "Do not establish action then resolution",'subject:"Tell a story" fast montage',
                      "subject: Tell a story","fast montage song: Tell a story",'"establish action then resolution" text hook'):
            with self.subTest(brief=brief):
                self.assertEqual(director.story_brief_requirements(brief),dict(narrative=False,chronology=False))
        self.assertEqual(director.story_brief_requirements("Tell a nonlinear story with flashbacks"),
                         dict(narrative=True,chronology=False))
        self.assertEqual(director.story_brief_requirements("No story, keep chronology"),
                         dict(narrative=False,chronology=True))

    @classmethod
    def sources(cls,e,root):
        import subprocess
        import cv2
        import numpy as np
        paths=[]
        labels=("APPROACH","CONTACT","COMPLETE")
        for si in range(3):
            stage=cls.ORDER.index(si)
            frames=[]
            for j in range(220):
                bg=45 if j<100 else 162
                fr=np.full((cls.H,cls.W,3),bg,np.uint8)
                y=5+stage*46;x=6+j%100
                cv2.rectangle(fr,(x,y),(x+50,y+22),(240,240,240),-1)
                cv2.rectangle(fr,(x+6,y+5),(x+10,y+17),(35,35,35),-1)
                cv2.putText(fr,labels[stage],(8,138),cv2.FONT_HERSHEY_SIMPLEX,.45,(218,218,218),1,cv2.LINE_AA)
                q=25+int(30*np.sin(j/8.))+80;yy=70+int(14*np.cos(j/9.))
                cv2.circle(fr,(q,yy),14,(90 if j<100 else 80,)*3,-1)
                frames.append(fr)
            path=root/f"fixture-stage-{si}.mkv"
            subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","rawvideo","-pix_fmt","bgr24",
               "-s",f"{cls.W}x{cls.H}","-r",str(cls.FPS),"-i","pipe:0","-an","-threads","1",
               "-c:v","ffv1","-pix_fmt","bgr0",str(path)],input=np.stack(frames).tobytes(),
               check=True,stderr=subprocess.PIPE,timeout=60)
            paths.append(str(path))
        return paths

    @classmethod
    def fixture(cls,e,kind):
        import copy
        early,middle,late=cls.ORDER
        anchors={phase:dict(source=si,at=at) for phase,si,at in
                 zip(director.STORY_PHASES,cls.ORDER,(1.5,1.5,5.5))}
        # The source identities/timestamps are independently annotated
        # procedural stage cards, not calls to or claims about a model.
        story=dict(status="directed",anchors=anchors,observed_cards=[(si,t) for si in cls.ORDER for t in (1.5,5.5)])
        rows=(((early,1.),(late,1.),(middle,1.),(early,5.),(middle,5.),(late,5.))
              if kind in ("fallback","backward") else
              ((early,1.),(early,5.),(middle,1.),(middle,5.),(late,1.),(late,5.)))
        plan=[e.shot(si,at,1.,t0=float(i),no_track=True,zi=0.,zoom="static",base=1.)
              for i,(si,at) in enumerate(rows)]
        if kind=="fallback":
            return plan,dict(status="fallback: no valid grounded model treatment")
        for i,phase in zip((0,2,5),director.STORY_PHASES):
            if kind=="partial" and phase=="resolution":
                continue  # actual planner/reader provides only two verified anchor observations
            plan[i].update(story_phase=phase,story_target=copy.deepcopy(anchors[phase]))
        return plan,story

    @classmethod
    def actual_render(cls,e,root,srcs,infos,ans,plan,story,kind):
        import subprocess
        import numpy as np
        style=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,
                   vignette=False,sharpen=0.)
        out=root/(kind+".mp4")
        e.render(plan,srcs,infos,root,"silent.wav",None,out,style,"crop",None,None)
        aligned=director.story_alignment(plan,story,rendered=True)
        chronology=director.source_progression(plan,story,rendered=True)
        qc=e.qc_render(out,plan,[],6.,srcs=srcs,ans=ans,black_policy=(0.,0.,0.))
        timeline=[{k:p.get(k) for k in ("t0","dur","src","s","span","speed","zoom","tin","tout","tr_in","story_phase")}
                  for p in plan]
        result=dict(path=str(out),fps=cls.FPS,duration=6.,mode="montage",music=False,excerpt=None,
                    sound=None,pace=.5,timeline=timeline,qc=qc,intentional_silence=True,
                    story=story,story_alignment=aligned,chronology=chronology,transitions={},
                    ai=None,w=cls.W,h=cls.H)
        result["creative_evidence"]=creative_status.capture(result,model_requested=True,model_ready=True,
                                  model_paused=kind=="fallback",story_expected=True)
        raw=subprocess.check_output([e.FFMPEG,"-v","error","-i",str(out),"-an","-f","rawvideo",
                                      "-pix_fmt","bgr24","pipe:1"],timeout=60)
        frames=np.frombuffer(raw,np.uint8).reshape(-1,cls.H,cls.W,3)
        assert len(frames)==180
        stage=np.argmax(np.stack([frames[:,k*46:k*46+35].mean((1,2,3)) for k in range(3)],axis=1),axis=1)
        visible=stage.reshape(6,cls.FPS)
        assert np.all(visible==visible[:,0,None]),visible
        return result,visible[:,0].tolist()

    def test_actual_silent_candidates_required_evidence_and_explicit_chronology_tiers(self):
        import copy
        import hashlib
        import os
        import shutil
        import subprocess
        import numpy as np
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td, mock.patch.multiple(e,W=self.W,H=self.H,FPS=self.FPS,_ENC="libx264"), \
             mock.patch.object(e,"master_audio",return_value="audio_master.m4a"), \
             mock.patch.dict(os.environ,EDITOR_RIFE="off",EDITOR_SCENES="off",EDITOR_AI="off",EDITOR_CANDIDATES="2",EDITOR_REPAIR="0"):
            root=Path(td)
            srcs=self.sources(e,root)
            hashes=[hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in srcs]
            infos=[e.media_info(p) for p in srcs];ans=[]
            for p,info in zip(srcs,infos):
                self.assertFalse(info["has_audio"])
                with mock.patch.object(e,"face_detector",return_value=None),mock.patch.object(e,"person_segmenter",return_value=None), \
                     mock.patch.object(e,"person_size",return_value=None):
                    analysis=e.analyze(p,info,None)
                info["box"]=analysis["box"];ans.append(analysis)
            subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","lavfi","-i","anullsrc=r=48000:cl=stereo",
                            "-t","6","-c:a","aac",str(root/"audio_master.m4a")],check=True)
            # Ground the known same-stage source regions with the existing
            # untimed policy on monotone windows; for the negative control
            # render the other permutation without reordering it.
            monotone,grounded=self.fixture(e,"complete")
            self.assertTrue(e.plan_source_progression(monotone,ans,grounded))
            self.assertEqual(grounded["progression_policy"]["sources"],list(self.ORDER))
            records={};metrics={};visible={};plans={}
            for kind in ("fallback","partial","complete","backward"):
                plan,story=self.fixture(e,kind)
                if kind in ("complete","backward"):
                    story["progression_policy"]=copy.deepcopy(grounded["progression_policy"])
                    for p in plan:p["_audit_progression"]=True
                result,stages=self.actual_render(e,root,srcs,infos,ans,plan,story,kind)
                m=competition.inspect_render(result)
                self.assertTrue(m["silent"]);self.assertEqual(m["frames"],180)
                self.assertFalse(any(m["faults_s"].values()))
                records[kind]=result;metrics[kind]=m;visible[kind]=stages;plans[kind]=plan
            self.assertEqual(hashes,[hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in srcs])
            self.assertEqual(len({m["audio_hash"] for m in metrics.values()}),1)
            self.assertEqual(visible["fallback"],[0,2,1,0,1,2])
            self.assertEqual(visible["complete"],[0,0,1,1,2,2])
            self.assertEqual(visible["partial"],visible["complete"])
            self.assertEqual(visible["backward"],visible["fallback"])
            self.assertEqual(records["fallback"]["creative_evidence"]["status"],"fallback")
            self.assertEqual(records["fallback"]["creative_evidence"]["story"]["retained"],0)
            self.assertEqual(records["partial"]["creative_evidence"]["story"]["retained"],2)
            self.assertEqual(records["complete"]["creative_evidence"]["story"]["retained"],3)
            self.assertEqual(records["backward"]["creative_evidence"]["story"]["retained"],3)
            self.assertEqual(records["backward"]["chronology"]["status"],"violation")
            self.assertEqual(records["complete"]["chronology"]["status"],"consistent")
            self.assertEqual((metrics["fallback"]["story_lost"],metrics["partial"]["story_lost"],
                              metrics["complete"]["story_lost"]),(0,1,0))
            self.assertLess(metrics["fallback"]["watch"]["mean_cost"],metrics["complete"]["watch"]["mean_cost"])
            def selection(folder,kinds,brief,legacy=False):
                folder.mkdir()
                def provider(paths,settings,progress,work,**kw):
                    work.mkdir(parents=True,exist_ok=True)
                    r=copy.deepcopy(records[kinds[kw["seed"]]])
                    shutil.copyfile(r["path"],kw["out_path"])
                    r["path"]=str(kw["out_path"])
                    return r
                opts=dict(ai=False,pace="normal",preview=False,original=True,automusic=False,_music_brief=brief)
                with mock.patch.object(competition,"refresh"):
                    if legacy:
                        with mock.patch.object(director,"story_brief_requirements",return_value=dict(narrative=False,chronology=False)):
                            return competition.compete(provider,None,folder,folder,srcs,opts,None,folder)
                    return competition.compete(provider,None,folder,folder,srcs,opts,None,folder)
            # Old relative order: fallback beats actual partial evidence,
            # and wins a tie with complete evidence by cheaper join cost.
            for other in ("partial","complete"):
                old=selection(root/("old-"+other),("fallback",other),self.BRIEF,legacy=True)
                self.assertEqual(old["competition"]["winner"],0)
                new=selection(root/("new-"+other),("fallback",other),self.BRIEF)
                self.assertEqual(new["competition"]["winner"],1)
                measured=new["competition"]["metrics"]["required_story_evidence"]
                self.assertEqual(measured["anchors_verified"],2 if other=="partial" else 3)
                self.assertEqual(measured["unverified_checks"],1 if other=="partial" else 0)
            # The exact same actual masters on an ordinary montage retain
            # the previous measured ranking; no required-story bonus/penalty.
            generic=selection(root/"generic",("fallback","partial"),"A cinematic geometric montage")
            self.assertEqual(generic["competition"]["winner"],0)
            self.assertNotIn("required_story_evidence",generic["competition"]["metrics"])
            nonlinear=selection(root/"nonlinear",("fallback","complete"),"Use a flashback montage")
            self.assertEqual(nonlinear["competition"]["winner"],0)
            self.assertNotIn("required_story_evidence",nonlinear["competition"]["metrics"])
            # Explicit chronology is a distinct, proof-aware tier: a known
            # backward complete arc cannot beat unknown solely via anchors.
            unknown=selection(root/"unknown-vs-backward",("backward","fallback"),"Tell the story in chronological order")
            self.assertEqual(unknown["competition"]["winner"],1)
            self.assertEqual(unknown["competition"]["metrics"]["chronology_tier"],1)
            self.assertEqual(unknown["competition"]["metrics"]["required_story_evidence"]["anchors_verified"],0)
            self.assertEqual(unknown["competition"]["metrics"]["required_story_evidence"]["chronology_status"],"unverified")
            self.assertIn("Requested narrative structure unverified: 0/3",creative_status.message(unknown))
            self.assertIn("Requested chronology remains unverified",creative_status.message(unknown))
            self.assertFalse(unknown["degraded"])  # usable fallback, not verified narrative
            linear=selection(root/"linear-vs-unknown",("fallback","complete"),"Tell the story in chronological order")
            self.assertEqual(linear["competition"]["winner"],1)
            self.assertEqual(linear["competition"]["metrics"]["chronology_tier"],0)
            known=dict(records["backward"],_story_requirement=dict(narrative=True,chronology=True))
            km=competition.inspect_render(known)
            self.assertEqual(km["chronology_tier"],2)
            self.assertEqual(km["required_story_evidence"]["anchors_verified"],3)
            self.assertFalse(competition.preserves_required_story(linear["competition"]["metrics"],km))
            self.assertFalse(competition.preserves_required_story(km,unknown["competition"]["metrics"]))
            # A nominal retained flag cannot manufacture evidence: actual
            # decoded master is the same, but the third row is stale/wrong.
            nominal=copy.deepcopy(records["complete"])
            nominal["_story_requirement"]=dict(narrative=True,chronology=False)
            nominal["story_alignment"][2]["output_frame"]=999
            nm=competition.inspect_render(nominal)
            self.assertEqual(nm["story_lost"],0)
            self.assertEqual(nm["required_story_evidence"]["anchors_verified"],2)
            self.assertEqual(nm["required_story_rank"],1)
            owner_wrong=copy.deepcopy(records["complete"])
            owner_wrong["_story_requirement"]=dict(narrative=True,chronology=False)
            owner_wrong["story_alignment"][2].update(output_frame=46,output_time_s=round(46/self.FPS,6))
            om=competition.inspect_render(owner_wrong)
            self.assertEqual(om["required_story_evidence"]["anchors_verified"],2)
            # Inject a deliberate technical regression outside the actual
            # three verified anchor frames, preserving silence. Hard QC
            # remains higher priority than narrative evidence.
            damaged=root/"damaged.mp4"
            subprocess.run([e.FFMPEG,"-v","error","-nostdin","-i",records["complete"]["path"],
                           "-vf","drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='between(n,45,56)'",
                           "-c:v","libx264","-crf","16","-pix_fmt","yuv420p","-c:a","copy",str(damaged)],
                           check=True,stderr=subprocess.PIPE,timeout=60)
            changed=copy.deepcopy(records["complete"]);changed["path"]=str(damaged)
            changed["qc"]=e.qc_render(damaged,plans["complete"],[],6.,srcs=srcs,ans=ans,black_policy=(0.,0.,0.))
            frames=np.frombuffer(subprocess.check_output([e.FFMPEG,"-v","error","-i",str(damaged),
                     "-vf","scale=24:42:flags=area","-f","rawvideo","-pix_fmt","gray","-"]),np.uint8).reshape(-1,42,24)
            self.assertEqual(np.flatnonzero((frames.mean((1,2))<5)&(frames.reshape(len(frames),-1).std(1)<3)).tolist(),
                             list(range(45,57)))
            for row in changed["story_alignment"]:
                self.assertGreater(float(frames[row["output_frame"]].mean()),5.)
            self.assertEqual(changed["qc"]["black"],[1])
            records["damaged"]=changed
            safety=selection(root/"safety",("damaged","fallback"),self.BRIEF)
            self.assertEqual(safety["competition"]["winner"],1)
            self.assertFalse(safety["degraded"])
            print(json.dumps(dict(old_story_losses=[metrics[k]["story_lost"] for k in ("fallback","partial","complete")],
                old_join_costs=[metrics[k]["watch"]["mean_cost"] for k in ("fallback","complete")],
                old_winners=["fallback","fallback"],new_winners=["partial","complete"],
                chronology_tiers=[linear["competition"]["metrics"]["chronology_tier"],
                                  unknown["competition"]["metrics"]["chronology_tier"],km["chronology_tier"]],
                technical_safety_winner="fallback",frames=180)))
