"""Inert review-only final DEFAULT-route landscape actual acceptance.

No inference, source acquisition, or subprocesses at import. The isolated
hosted workflow must be separately authorized for an exact immutable source.
This is not the opt-in literal factual route or an owner-PC installation.
"""
import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import closing
from pathlib import Path

from evaluation import hosted_instruct_bootstrap as boot

h=boot.h
CASE_FILES={
    "family":{
        "sources/a.mp4":"2f790fbd0c8634f42e15cd6d55b358565fb412ba577aa99c7ef8cbb6bd41e28e",
        "sources/b.mp4":"7299b92f92f652966009012e7cc191d09c9acc839d882305cd1dd931fd189007",
        "sources/c.mp4":"a6a3d545b1748e1fc3e07ed08e08cd818adb1aaed252265463e29b98a8a06be7",
    },
    "visual":{
        "references/technology supercomputer montage.mp4":"45acf69f5d43ffce03ee30055a4c13112b5a28225ae5f946a3e14a0cfe94c106",
        "references/technology visualization lab montage.mp4":"387339f645172629db0bd5c77e7cc4112d559fd73cb983110d95a47586cf8676",
        "sources/01-wide-setup.mp4":"36b10e852d444e0cde8358d6734545717825486bce0bae287c145eb367485e76",
        "sources/02-telescope-lift.mp4":"f44a69967114356a1d5683dcc347d273196f251c816cc4fcc494ba3efebc9118",
        "sources/03-alignment.mp4":"5fd34e646c15c84fa84ca9495c5e263dd4ffdae4a3c58208f9c6baa4b36501b2",
        "sources/04-alternative-angle.mp4":"8459e4d1fac3af15c029333dd57612ab57da3f86b059df6296ce3159b58e4b48",
    }
}
BRIEFS={
    "family":("family pregnancy journey","A moving silent short that follows a couple from early pregnancy through the growing belly to the two parents holding their newborn baby. Build anticipation, deliver the clearly visible baby reveal as the conclusion, preserve natural chronology and do not generate audio."),
    "visual":("Roman telescope technology engineering","A silent cinematic short showing telescope assembly: establish the clean room, show the lift and alignment, then resolve with a final reveal. Preserve visual meaning, no generated audio.")
}
# Actual prior successful visual acceptance job 160037718079 and actual
# independently viewed family control; geometry is an explicit hosted
# landscape probe, NOT the production 1920x1080 resolution default.
TEST_GEOMETRY=(854,480)

def emit(event,**fields):
    boot.boot.emit(event,**fields)

def write(root,name,record):
    tmp=root/(name+".tmp");tmp.write_text(json.dumps(record,indent=2,default=str));tmp.replace(root/name)

def verify_media(work,case):
    files=CASE_FILES[case]
    for rel,expected in files.items():
        path=work/rel
        if boot.boot.digest(path)!=expected:raise ValueError("Exact prior actual silent source digest mismatch: "+rel)
    if {str(p.relative_to(work)).replace(os.sep,"/") for p in (work/"sources").glob("*.mp4")}!={p for p in files if p.startswith("sources/")}:
        raise ValueError("Unexpected extra source")
    emit("FINAL_EXACT_SILENT_MEDIA",case=case,sha256=files)

def call_outcome(reply,events,paused):
    # A returned partial tile observation is useful but is not a validated
    # final response. Production may also accept a complete parsed JSON
    # object at the runtime length limit: preserve that actual structured
    # acceptance, but do not claim a normal completed stop.
    if reply:
        if any("retaining incomplete validated observations" in x for x in events):
            return "validated_partial_observation"
        final=next((x for x in reversed(events) if x.startswith("local AI: validated final,")),None)
        if final:
            return "validated_json_at_length_limit" if ", length," in final else "validated_final"
        return "returned_without_protocol_evidence"
    if any(x.startswith("local AI service request failed:") for x in events):
        return "transport_timeout" if any("Timeout" in x for x in events) else "transport_failure"
    if any("local AI request HTTP" in x for x in events):return "local_http_failure"
    if any("local AI request invalid:" in x for x in events):return "invalid_local_request"
    if any("no validated final" in x and "length" in x for x in events):return "incomplete_final"
    if any("no validated final" in x for x in events):return "invalid_final"
    if paused:return "suppressed_by_service_pause"
    return "no_validated_final_unclassified"


def actual_valid_story(call):
    return bool(call.get("story_prompt") and call.get("valid") and
                call.get("outcome") in ("validated_final","validated_json_at_length_limit"))

def family_narrative(result):
    # Independent prior genuine public source visual review, never model
    # preference or source name/order shown to the model. A=late, B=early,
    # C=middle from the exact published silent time-lapse.
    timeline=result.get("timeline") or []
    phases=[]
    for anchor in result.get("story_alignment") or []:
        t=anchor.get("output_time_s",-1)
        shot=next((x for x in timeline if x["t0"]<=t<x["t0"]+x["dur"]),None)
        phases.append(dict(phase=anchor.get("phase"),input=shot.get("input") if shot else None,
                            source_sample_s=anchor.get("source_sample_s"),retained=anchor.get("retained"),
                            evidence=anchor.get("rendered_evidence")))
    order=[x.get("input") for x in phases]
    sequence=[s.get("input") for s in timeline]
    rank={1:0,2:1,0:2}
    monotonic=bool(sequence) and all(x in rank for x in sequence) and all(rank[x]<=rank[y] for x,y in zip(sequence,sequence[1:]))
    # Prior independent review located the visible infant at original
    # 33.582s = slice A 8.582s; keep the exact predeclared ±0.6s window.
    resolution_ok=bool(len(phases)==3 and phases[-1]["input"]==0 and
                       isinstance(phases[-1]["source_sample_s"],(int,float)) and
                       abs(phases[-1]["source_sample_s"]-8.582)<=.6)
    return dict(phases=phases,sequence=sequence,monotonic=monotonic,resolution_ok=resolution_ok,
                phase_order_ok=order==[1,2,0],passed=order==[1,2,0] and monotonic and resolution_ok,
                exact_model_picture_proven=False,grounded_in_frozen_independent_source_review=True)

def classify(calls,story_directed,narrative_failure):
    story=[c for c in calls if c.get("story_prompt")]
    transport=[c for c in story if c.get("outcome") in ("transport_timeout","transport_failure","local_http_failure","suppressed_by_service_pause")]
    invalid=[c for c in story if c.get("outcome") in ("invalid_final","incomplete_final","invalid_local_request",
        "validated_partial_observation","returned_without_protocol_evidence","no_validated_final_unclassified")]
    valid=[c for c in story if actual_valid_story(c)]
    if not story_directed and transport:return "story_observation_unavailable_service"
    if not story_directed and invalid and not valid:return "story_observation_unavailable_invalid_final"
    if (not story_directed or narrative_failure) and valid:return "actual_direction_or_semantic_gate_failed"
    if not story_directed:return "no_verified_directed_story"
    return "directed_story_receipt_only"  # not overall artistic quality

def child(work,repo,case):
    verify_media(work,case)
    if os.environ.get("EDITORAI_EXPLICIT_FACTUAL_STORY")!="0" or os.environ.get("EDITOR_MODEL_SHA256")!=boot.PIN:
        raise ValueError("Exact pinned DEFAULT production route only")
    sys.path.insert(0,str(repo.resolve()))
    os.environ.update(EDITOR_DATA=str(work/"test-data"),EDITOR_REFERENCE_LIBRARY=str(work/"references"),
        EDITOR_AI="auto",EDITOR_AI_MODEL=boot.TAG,EDITOR_FPS="30",EDITOR_VISION="off",EDITOR_POSE="off",
        EDITOR_MATTE="off",EDITOR_RIFE="off",EDITOR_CANDIDATES="2")
    import editor_ai as editor
    if Path(editor.__file__).resolve().parent!=repo.resolve():raise ValueError("Wrong imported immutable source")
    defaults=dict(default=editor.output_format({}),explicit_vertical=editor.output_format({"format":"vertical"}),
                  original_landscape=editor.FORMATS["landscape"],original_vertical=editor.FORMATS["vertical"])
    if defaults!={"default":"landscape","explicit_vertical":"vertical","original_landscape":(1920,1080),"original_vertical":(1080,1920)}:
        raise ValueError("Product default/portrait option changed")
    emit("FINAL_PRODUCT_GEOMETRY_PREFLIGHT",**defaults,hosted_test_geometry=list(TEST_GEOMETRY))
    editor.FORMATS["landscape"]=TEST_GEOMETRY  # isolated test resource sizing, not product default
    def log(s,*_a,**_k):
        if s:print(time.strftime("%H:%M:%S"),s,flush=True)
    def no_synthesis(*_a,**_k):raise AssertionError("Silent actual pilot may not generate sound/music")
    for name in ("synth_hit","synth_whoosh","synth_riser","synth_sub"):
        setattr(editor,name,no_synthesis)
    # Exact authorized local evidence only, no outside discovery or fabricated replies.
    editor._search=lambda *_a,**_k:[]
    for rel in CASE_FILES[case]:
        info=editor.media_info(str(work/rel))
        if not info["has_video"] or info["has_audio"]:raise ValueError("Expected verified video-only derivative")
    if not editor.ai_ready(log):
        write(work,"gate-result.json",{"case":case,"route":"default","status":"model_readiness_failed","failures":["Pinned local AI unavailable"],"human_quality_proven":False})
        return False

    calls=[];local=threading.local();lock=threading.Lock();actual=editor.ai_json;original_log=editor.log
    def observe_log(*a):
        original_log(*a)
        events=getattr(local,"events",None)
        if events is None:return
        msg=" ".join(str(x) for x in a)
        # Only known fixed production protocol messages, no free-text
        # model cue/response, prompt body or private material.
        if msg.startswith(("local AI service request failed:","local AI request HTTP","local AI request invalid:",
                           "local AI service paused","local AI:")):
            events.append(msg)
    def ask(prompt,*a,**k):
        start=time.monotonic();paused=time.time()<editor.AI.get("pause_until",0)
        head=prompt[:90].replace("\n"," ");story=bool(editor.director.is_story_prompt(prompt))
        log("Qwen start: "+head)
        local.events=[]
        try:reply=actual(prompt,*a,**k)
        finally:
            events=local.events;local.events=None
        row=dict(prompt_head=head,story_prompt=story,valid=bool(reply),seconds=round(time.monotonic()-start,3),
                 outcome=call_outcome(reply,events,paused),transport_protocol_events=events)
        with lock:
            calls.append(row);write(work,"model-calls.json",calls)
        emit("FINAL_ACTUAL_MODEL_CALL",**row)
        return reply
    editor.log=observe_log;editor.ai_json=ask
    failures=[]
    scratch=work/"analysis";scratch.mkdir(exist_ok=True)
    if case=="visual":
        matched=editor.find_inspiration("technology computer engineering montage",scratch,log,topic="technology",deep=0)
        unrelated=editor.find_inspiration("football penalty",scratch,log,topic="football",deep=0)
        prior={"shot":2.,"palette":"mono","hits":.4}
        control=editor.reference_style(prior,unrelated);changed=editor.reference_style(prior,matched)
        refs=dict(matched={k:matched.get(k) for k in ("knowledge","measured_library","watched","learned","shot","palette","reference_profiles","summary")},
                  unrelated={k:unrelated.get(k) for k in ("knowledge","measured_library","watched","learned","reference_profiles","summary")},
                  matched_prior=changed,unrelated_prior=control)
        if matched["measured_library"]!=2 or matched["watched"]!=2:
            failures.append("Expected two measured matching local references")
        if unrelated["watched"]!=0 or control!=prior or changed==prior:
            failures.append("Reference relevance control failed")
        if not all(x["techniques"].get("ai",{}).get("content") for x in matched["reference_profiles"] if x["relevance"]=="brief match"):
            failures.append("Missing genuine model descriptions")
    else:
        editor.bootstrap_reference_knowledge()
        matched=editor.find_inspiration("pregnancy family timelapse",scratch,log,topic="pregnancy",deep=0)
        refs=dict(matched={k:matched.get(k) for k in ("watched","measured_library","reference_profiles","summary")})
    write(work,"reference-result.json",refs);emit("FINAL_REFERENCE_RESULT",case=case,**refs)
    topic,brief=BRIEFS[case]
    opts=dict(mode="montage",length=12,format="landscape",captions=False,inspire=True,
              research_depth=0,preview=True,original=True,automusic=False,sfx=False,crowd=False,topic=topic,_music_brief=brief)
    srcs=[str(work/p) for p in sorted(CASE_FILES[case]) if p.startswith("sources/")]
    expected_count=3 if case=="family" else 4
    if len(srcs)!=expected_count:raise ValueError("Unexpected fixed source cardinality")
    result=editor.make_edit(srcs,opts,log,work/"render-work",seed=919,out_path=work/(case+"-editorai.mp4"))
    metrics=result["competition"]["metrics"]
    with closing(sqlite3.connect(editor.CACHE/"trials.sqlite3")) as db:
        records=db.execute("select report,chosen from trials where job=? order by trial",(result["competition"]["job"],)).fetchall()
    trials=[]
    for raw,chosen in records:
        data=json.loads(raw);m=data["metrics"]
        trials.append(dict(chosen=bool(chosen),frames=m["frames"],silent=m["silent"],gap=m["av_length_gap_s"],faults=m["faults_s"],
            near_static=m["near_static_s"],freeze_duration=m.get("freeze_duration"),mean_join_cost=m["watch"]["mean_cost"],
            proposal=data["proposal"],timeline=data["timeline"],story=data.get("story"),story_alignment=data.get("story_alignment"),
            chronology=data.get("chronology"),creative_evidence=data.get("creative_evidence"),story_before_repair=data.get("story_before_repair"),
            shot_repairs=data.get("shot_repairs"),effect_plan=data.get("effect_plan"),review_status=data.get("review_status"),visual_votes=data.get("visual_votes")))
    fields=("duration","fps","ai","music","degraded","creative_evidence","style_name","palette","pace","shots","source_review",
            "story","story_alignment","chronology","story_before_repair","shot_repairs","effect_plan","rhythm_contrast","timeline","research","qc","w","h")
    report=dict(result={k:result.get(k) for k in fields},trials=trials,model_calls=calls)
    write(work,"render-result.json",report);emit("FINAL_REAL_RENDER_RESULT",case=case,**report)
    if len(trials)!=2 or sum(t["chosen"] for t in trials)!=1:
        failures.append("Expected two completed bounded candidates, one selected")
    if any(not editor.director.preserves_story(t.get("story_before_repair"),t.get("story_alignment")) for t in trials):
        failures.append("A rendered repair discarded retained narrative evidence")
    if any(t["chosen"] and any(t["faults"].values()) for t in trials):
        failures.append("Selected render has independently measured visual defects")
    chosen_alignment=next((t.get("story_alignment") or [] for t in trials if t["chosen"]),[])
    if (len(chosen_alignment)!=3 or not all(a.get("retained") and a.get("rendered_evidence")=="source-time"
            and a.get("measured_impulse_retained") is not False for a in chosen_alignment)):
        failures.append("Selected candidate lacks all three sampled source-time anchors/required impulse")
    if metrics["frames"]!=360 or not metrics["silent"] or result["degraded"]:
        failures.append("Incorrect decoded frames, unintended sound or degraded output")
    if metrics["av_length_gap_s"]>=.08 or metrics["over_full_scale"]!=0:
        failures.append("Decoded audio/video integrity failure")
    story_directed=bool((result.get("creative_evidence") or {}).get("status")=="directed")
    if not story_directed:failures.append("Selected candidate is not actually verified directed")
    if result["ai"]!=boot.TAG or not any(actual_valid_story(c) for c in calls):
        failures.append("No genuinely logged validated structured creative director response")
    if (result.get("story") or {}).get("factual_audit") is not None:
        failures.append("Unexpected opt-in factual route in DEFAULT gate")
    actual_geometry=editor.media_info(result["path"])
    geom_ok=(actual_geometry["w"],actual_geometry["h"])==TEST_GEOMETRY and (result.get("w"),result.get("h"))==TEST_GEOMETRY
    emit("FINAL_ACTUAL_GEOMETRY_GATE",case=case,layout="landscape",expected=list(TEST_GEOMETRY),
         actual=[actual_geometry["w"],actual_geometry["h"]],ok=geom_ok)
    if not geom_ok:failures.append("Actual decoded export geometry differs from explicit landscape")
    if not Path(result["preview"]).is_file() or not Path(result["path"]).is_file():failures.append("Missing output")
    narrative=family_narrative(result) if case=="family" else None
    if narrative is not None:
        emit("FINAL_INDEPENDENT_NARRATIVE_GATE",case=case,**narrative)
        if not narrative["passed"]:failures.append("Independent chronological source progression/newborn moment not demonstrated")
    verify_media(work,case) # all source bytes still exact after render
    diagnosis=classify(calls,story_directed,bool(narrative and not narrative["passed"]))
    gate=dict(case=case,route="default",status="passed" if not failures else "failed",
        failures=failures,story_diagnosis=diagnosis,independent_narrative=narrative,
        all_model_outcomes={k:sum(c["outcome"]==k for c in calls) for k in sorted({c["outcome"] for c in calls})},
        model_replies_are_not_independent_semantic_truth=True,exact_factual_story_route_tested=False,
        human_preferred_quality_proven=False,hosted_test_geometry=list(TEST_GEOMETRY))
    write(work,"gate-result.json",gate);emit("FINAL_DEFAULT_LANDSCAPE_GATE",**gate)
    return not failures

def run(work,repo,case):
    # Same exact bounded local runtime/model, no provider substitution,
    # credentials, optional download or repeated model call fallback.
    boot.verify_bundle(work);boot.resources(work,0);verify_media(work,case)
    env=boot.env_for(work);env["EDITORAI_EXPLICIT_FACTUAL_STORY"]="0"
    Path(env["HOME"]).mkdir(exist_ok=True)
    logfile=(work/"ollama-final-landscape.log").open("wb")
    server=subprocess.Popen([str(work/"runtime"/"bin"/"ollama"),"serve"],env=env,stdout=logfile,
                            stderr=subprocess.STDOUT,start_new_session=True)
    proc=None;started=time.monotonic();reason=None
    try:
        boot.wait_ready(server);memory=h.MemoryMonitor()
        with memory:
            cmd=[sys.executable,"-u","-m","evaluation.hosted_final_landscape","child","--work",str(work),"--repo",str(repo),"--case",case]
            proc=subprocess.Popen(cmd,env=env,start_new_session=True)
            deadline=time.monotonic()+boot.MAX_PRODUCTION_SECONDS;low_ram=0
            while proc.poll() is None:
                if server.poll() is not None:reason="verified local runtime exited";break
                if time.monotonic()>=deadline:reason="absolute production wall cap";break
                low_ram=low_ram+1 if boot.boot.mem_available()<2**30 else 0
                if low_ram>=4:reason="available host memory below 1GiB for four checks";break
                time.sleep(2)
            if reason:
                emit("SAFE_STOP_FINAL_LANDSCAPE",case=case,reason=reason);boot.stop_child(proc)
        pin_ok=False;resident=None
        try:
            pin_ok=h.model_pin(11434,boot.TAG)["digest"]==boot.PIN
            resident=[{k:m.get(k) for k in ("name","digest","size","size_vram","context_length")} for m in h.api(11434,"ps")["models"]]
            pin_ok=pin_ok and all(m["digest"]==boot.PIN for m in resident)
        except (OSError,ValueError,TypeError,KeyError):pass
        emit("FINAL_ACTUAL_PRODUCTION_RESOURCES",case=case,elapsed_seconds=round(time.monotonic()-started,3),
             exit_status=proc.returncode,model_reverified=pin_ok,resident_model_raw=resident,requested_cpu=True,
             memory=memory.result(),hardware_residency_proven=False,stop_reason=reason,human_quality_proven=False)
        return bool(proc.returncode==0 and pin_ok and reason is None)
    finally:
        if proc and proc.poll() is None:boot.stop_child(proc)
        if server.poll() is None:boot.stop_child(server)
        logfile.close()

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("phase",choices=("run","child","verify-media"))
    parser.add_argument("--work",required=True,type=Path);parser.add_argument("--repo",required=True,type=Path)
    parser.add_argument("--case",required=True,choices=tuple(CASE_FILES))
    args=parser.parse_args()
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_OS")!="Linux" or os.environ.get("EDITORAI_APPROVED_MANIFEST")!=boot.PIN:
        raise RuntimeError("Only separately approved disposable hosted execution")
    work=args.work.resolve();repo=args.repo.resolve()
    if args.phase=="verify-media":verify_media(work,args.case)
    else:raise SystemExit(0 if (run(work,repo,args.case) if args.phase=="run" else child(work,repo,args.case)) else 1)

if __name__=="__main__":main()
