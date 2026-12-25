"""Opt-in frozen decision audit. In-memory authored silent controls only.

No media decode/encode, downloads, model, protected material, owner footage,
or human preference claims. The VideoCapture adapter returns authored arrays;
analysis and metric records are declared numeric controls, not measured clips.
"""
import contextlib
import copy
import json
import os
from pathlib import Path
import random
import socket
import sys
import tempfile
from unittest import mock

import numpy as np


def main():
    blocked=[]
    def offline(event,args):
        if event in ("socket.connect","socket.sendto"):
            if args[0].family not in (socket.AF_INET,socket.AF_INET6):
                return
        elif event not in ("socket.getaddrinfo","socket.gethostbyname","socket.gethostbyname_ex","socket.gethostbyaddr","socket.getnameinfo"):
            return
        blocked.append(event)
        raise AssertionError("Network prohibited")
    sys.addaudithook(offline)
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    with tempfile.TemporaryDirectory(prefix="editor-opportunity-") as root, mock.patch.dict(
        os.environ,EDITOR_DATA=root,EDITOR_AI="off",EDITOR_RIFE="off",EDITOR_SCENES="off"):
        import editor_ai as e
        from studio import competition as c, director as d, critic as q
        import cv2

        def analysis(duration=4.,score=1.):
            n=int(np.ceil(duration/e.STEP))
            return dict(dur=duration,dead_from=duration,score=np.full(n,score),
                motion=np.full(n,2.),inten=np.full(n,.5),facesize=np.zeros(n),
                scene=np.zeros(n),detail=np.full(n,7.),lum=np.full(n,110.),
                faces=[None]*n,mx=np.full(n,.5))
        # P1: a legal .25s shot is excluded by a 1.5s median-width
        # prefilter because a DIFFERENT interval overlaps a known bad window.
        an=analysis();an["bad_windows"]=[(1.,1.5)]
        center=1.875
        narrow=e.collect_cands([an],.25,random.Random(1),False)
        broad=e.collect_cands([an],1.5,random.Random(1),False)
        assert e.shot_is_clean(an,1.75,2.) and e.shot_is_them(an,1.75,2.)[0]
        npn=e.window_penalty(an,1.75,2.,False)
        bpn=e.window_penalty(an,1.125,2.625,False)
        assert npn==0 and bpn>=3
        assert center in [r["t"] for r in narrow] and center not in [r["t"] for r in broad]
        assert 1.125 not in [r["t"] for r in narrow]  # genuine bad-window negative
        print("P1 median-width admission",json.dumps(dict(center=center,legal_span=[1.75,2.],
            narrow_penalty=npn,wide_penalty=bpn,legal_admitted=True,median_admitted=False,
            real_bad_control_excluded=True)),flush=True)

        # P2: actual pre-render code vs existing temporal duplicate detector
        # on in-memory authored opposite-direction action. Same midpoint.
        fps,n=30,45
        rng=np.random.default_rng(42)
        tex=rng.integers(30,200,(16,16),dtype=np.uint8).repeat(8,0).repeat(8,1)
        def mover():
            out=[]
            for i in range(n):
                im=tex.copy();x=12+round(80*i/(n-1));im[56:72,x:x+16]=245;out.append(im)
            return np.stack(out)
        def other():
            tex2=rng.integers(30,225,(16,16),dtype=np.uint8).repeat(8,0).repeat(8,1)
            return np.stack([np.roll(tex2,i*3,axis=1) for i in range(n)])
        a,b,z,alt=mover(),other(),other(),other()
        seq=[a,b,a[::-1],z,alt]
        data={str(i):np.concatenate((np.repeat(p[:1],6,axis=0),p,np.repeat(p[-1:],9,axis=0)))
              for i,p in enumerate(seq)}
        class AuthoredCapture:
            def __init__(self,path):self.p=data[str(path)];self.i=0
            def set(self,key,value):
                assert key==cv2.CAP_PROP_POS_MSEC
                self.i=int(round(value*fps/1000))
                return True
            def read(self):
                im=self.p[max(0,min(self.i,len(self.p)-1))]
                return True,np.repeat(im[:,:,None],3,axis=2)
            def release(self):pass
        plan=[dict(t0=i*1.5,dur=1.5,src=i,s=.2,span=1.5,speed=1.,face=False) for i in range(4)]
        # Anchor the other intentional slots to isolate the unanchored
        # reversal. Both chosen motions are fully distinct from other shots.
        for i in (0,1,3):plan[i]["story_target"]=dict(source=i,at=.95)
        arr=np.concatenate([a,b,a[::-1],z])
        true=np.concatenate([a,b,a,z])
        pairs,temporal=q.repeated_shot_evidence(arr,plan,fps)
        same,_=q.repeated_shot_evidence(true,plan,fps)
        assert (0,2) not in pairs and temporal["midpoint_candidates"]>=1 and temporal["unconfirmed"]>=1
        assert (0,2) in same
        observed=[]
        orig=e.replace_moment
        def replace(p,*args,**kwargs):
            before=dict(p);ok=orig(p,*args,**kwargs)
            observed.append(dict(before_source=before["src"],after_source=p["src"],success=ok))
            return ok
        with mock.patch.object(e,"_THUMBS",{}),mock.patch.object(cv2,"VideoCapture",AuthoredCapture), \
                mock.patch.object(e,"replace_moment",replace):
            midpoint=float(e._shot_thumb("0",.95)@e._shot_thumb("2",.95))
            assert midpoint>.999
            log=e.review_edit(plan,[analysis(2.,score=i+1.) for i in range(5)],list(data),None)
        assert any(row==dict(before_source=2,after_source=4,success=True) for row in observed)
        assert plan[2]["src"]==4 and "repeated footage: 1 fixed" in log
        print("P2 midpoint replacement",json.dumps(dict(midpoint=midpoint,temporal_distinct_pairs=pairs,
            temporal_true_repeat_pairs=same,temporal_unconfirmed=temporal["unconfirmed"],
            pre_render_replacement=observed,final_sources=[p["src"] for p in plan],
            authored_in_memory_not_decoded=True)),flush=True)

        # P3: hard source cuts bound a feasible interval missed by replace
        # grid. No guessed identity or relaxation of source cuts.
        an=analysis(1.2);an["cut_times"]=[.36,.86]
        proposed=dict(src=1,s=.2,span=.35,dur=.35,speed=1.)
        assert not e.shot_is_clean(an,.2,.55) and not e.shot_is_clean(an,.7,1.05)
        assert e.shot_is_clean(an,.42,.77) and e.shot_is_them(an,.42,.77)[0]
        assert e.window_penalty(an,.42,.77,False)<1.5
        got=e.replace_moment(proposed,[analysis(1.2),an],[proposed],avoid_src=(0,))
        assert got is False
        print("P3 replacement sampling",json.dumps(dict(tried_starts=[.2,.7],safe_start=.42,
            safe_end=.77,repair_success=got,source_cuts=an["cut_times"])),flush=True)

        # P4: full explicit brief vs the actual 500/300 character bottlenecks.
        brief=("Use crisp visuals and restrained effects. "*13)+"Tell the story in chronological order."
        start=brief.index("Tell the story")
        full=d.story_brief_requirements(brief);short=d.story_brief_requirements(brief[:500])
        assert start>=500 and full==dict(narrative=True,chronology=True)
        assert short==dict(narrative=False,chronology=False)
        # Source confirmation: Telegram's worker and compare both slice 500;
        # normal creative context slices 300, irrespective of full stored job.
        print("P4 brief truncation",json.dumps(dict(length=len(brief),requirement_start=start,
            full=full,truncated_500=short)),flush=True)

        # P5: actual policy with deliberately declared clock/audio-safe metrics
        # and a distinct visual pair. No type of artistic quality was measured.
        faults={k:[] for k in ("black","frozen","flashcut","soft","repeat")}
        base=dict(silent=True,intentional_silence=True,soundtrack_required=False,frames=180,
            av_length_gap_s=0.,video_error_s=0.,over_full_scale=0,
            faults_s=faults,near_static_s=[],audio_hash="a"*64,
            watch=dict(joins=[dict(index=1,cost=.7)],mean_cost=.7))
        def record(m,i):
            return dict(degraded=False,metrics=dict(m,decoded_picture_sha256=str(i)*64),
                timeline=[dict(t0=0.,dur=6.)],review_status="model abstained")
        records={0:record(base,1),1:record(base,2)}
        continuation,why=c.objective_continuation(records,dict(narrative=False,chronology=False))
        assert continuation is None and "objective gates clear" in why
        assert c.exact_duplicate_continuation(records,{},dict(narrative=False,chronology=False)) is None
        print("P5 continuation",json.dumps(dict(continuation=continuation,reason=why,
            baseline=c.BASELINE_CANDIDATES,limit=c.ADAPTIVE_CANDIDATE_LIMIT,
            alternative_visual_quality_measured=False)),flush=True)

        # P6: intentional near-static diagnostics and aesthetic join cost
        # gate valid model comparison before any evidence can be viewed.
        def score(m):return (0,)+c.rank(m)+(m["watch"]["mean_cost"],)
        low=dict(base,watch=dict(joins=[dict(index=1,cost=.10)],mean_cost=.10))
        hold=dict(low,near_static_s=[[0.2,1.0]])
        bright=dict(low,watch=dict(joins=[dict(index=1,cost=.16)],mean_cost=.16))
        ask=mock.Mock(side_effect=AssertionError("Model not requested in this control"))
        decision1,status1=c.review_pair({}, {},score(low),score(hold),{},ask,True)
        decision2,status2=c.review_pair({}, {},score(low),score(bright),{},ask,True)
        assert decision1 is None and decision2 is None and not ask.called
        assert status1==status2=="outside comparison window"
        # Independent actual repair accept gate with all objective hard
        # controls equal, and less diagnostic stillness, remains false.
        old=dict(base,near_static_s=[[0.2,1.0]])
        new=dict(base,watch=dict(joins=[dict(index=1,cost=.3)],mean_cost=.3))
        same_hold=dict(new,near_static_s=old["near_static_s"])
        assert q.accept(old,same_hold,1) and not q.accept(old,new,1)
        print("P6 visual eligibility and repair",json.dumps(dict(
            baseline_rank=score(low),hold_rank=score(hold),join_cost_rank=score(bright),
            hold_status=status1,join_status=status2,actual_ask_calls=ask.call_count,
            same_hold_improved_cost_accepted=True,less_hold_improved_cost_accepted=False)),flush=True)
        # P7: repair shortlist is truncated BEFORE failed targets are removed.
        # The third eligible soft shot is not considered if the first two
        # each exhausted their attempts; no full repair budget was exhausted.
        three=dict(frozen=[],black=[],flashcut=[],soft=[1,3,5],repeat=[],repeat_pairs=[])
        shotplan=[dict(src=i,s=.2,span=1.,dur=1.) for i in range(7)]
        attempted={1:["first","second"],3:["first","second"]}
        targets=d.repair_targets(three,shotplan)
        pending=[k for k in targets if len(attempted.get(k,[]))<2]
        assert targets==[1,3] and pending==[] and len(attempted.get(5,[]))==0
        print("P7 starved repair target",json.dumps(dict(soft=three["soft"],targets=targets,
            rejected=list(attempted),pending=pending,untried=5)),flush=True)

        # P8: an explicitly forbidden treatment must not override the
        # positively requested opposing chronology.
        clear="Tell the story in chronological order."
        no_flashback=clear+" No flashbacks."
        positive_flashback="Tell a nonlinear story. Include a flashback."
        assert d.explicit_chronology(clear)
        assert not d.explicit_chronology(no_flashback) and not d.explicit_nonlinear(no_flashback)
        assert not d.explicit_chronology(positive_flashback) and d.explicit_nonlinear(positive_flashback)
        print("P8 negative chronology instruction",json.dumps(dict(
            positive_chronology=d.story_brief_requirements(clear),
            no_flashbacks=d.story_brief_requirements(no_flashback),
            positive_nonlinear=d.explicit_nonlinear(positive_flashback))),flush=True)
        assert not blocked
        print("PASS 8 bounded decision controls; network attempts 0; no video encoded/decoded, model or human judges",flush=True)


if __name__=="__main__":
    main()
