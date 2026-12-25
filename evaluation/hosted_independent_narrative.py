"""Reproducible CPU pilot on explicitly authorized, silent visual files.

Prepare root/references and root/sources with silent recordings. Start the
local Ollama service and install a pinned tagged model first. No remote
reference searches, synthetic model replies, audio synthesis or media upload.
"""
import argparse
import json
import os
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path
from hosted_factual_receipts import MODEL_PIN, MODEL_TAG, SOURCE_SHA, digest, receipt as factual_receipt, errors as factual_errors, actual_source_clock_errors


def run(root, model, require_clean_opener=False, repo=None, layout="landscape"):
    root=root.resolve()
    if model!=MODEL_TAG or os.environ.get("EDITOR_MODEL_SHA256")!=MODEL_PIN:
        raise RuntimeError("Exact verified Instruct pin required")
    srcs=[str(p) for p in sorted((root/"sources").glob("*.mp4"))]
    # The exact rights-cleared public fixture, not user footage, is required
    # before any bounded cue logging or model calls in this diagnostic.
    if tuple(digest(Path(p).read_bytes()) for p in srcs)!=SOURCE_SHA:
        raise RuntimeError("Exact authorized public source SHA required")
    repo=Path(repo).resolve() if repo else Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(repo))
    os.environ.update(EDITOR_DATA=str(root/"test-data"),
        EDITOR_REFERENCE_LIBRARY=str(root/"references"),EDITOR_AI="auto",
        EDITOR_AI_MODEL=model,EDITOR_FPS="30",EDITOR_VISION="off",EDITOR_POSE="off",
        EDITOR_MATTE="off",EDITOR_RIFE="off",EDITOR_CANDIDATES="2",EDITORAI_EXPLICIT_FACTUAL_STORY="1")
    import editor_ai as editor
    editor.FORMATS["landscape"]=(854,480)
    editor.FORMATS["vertical"]=(480,854)

    def log(s,*a,**kw):
        if s: print(time.strftime("%H:%M:%S"),s,flush=True)

    def write(name,data):
        tmp=root/(name+".tmp")
        tmp.write_text(json.dumps(data,indent=2,default=str))
        tmp.replace(root/name)

    def no_synthesis(*a,**k):
        raise AssertionError("Silent pilot may not generate sound or music")

    for name in ("synth_hit","synth_whoosh","synth_riser","synth_sub"):
        setattr(editor,name,no_synthesis)
    # This pilot tests local reference evidence and therefore deliberately
    # disables external discovery, not the actual measurement or AI.
    editor._search=lambda *a,**k: []
    assert editor.ai_ready(log), editor.AI.get("issue")
    log("ACTUAL MODEL VERIFIED "+editor.AI["model"])
    actual=editor.ai_json
    calls=[]
    def audit_ask(prompt,*a,**k):
        now=time.monotonic()
        head=prompt[:90].replace("\n"," ")
        log("Qwen start: "+head)
        reply=actual(prompt,*a,**k)
        elapsed=round(time.monotonic()-now,2)
        log(f"Qwen end: {head}: {elapsed}s; "+("parsed JSON" if reply else "no valid response"))
        story_prompt=bool(editor.director.is_story_prompt(prompt))
        factual=factual_receipt(prompt,reply,k)
        if factual is not None:
            log("ACTUAL FACTUAL REQUEST RECEIPT "+json.dumps(factual,default=str))
        elif story_prompt:
            # Diagnostic only: a newer grounded request may not use legacy
            # card Data shape. Do not mutate/replace the actual production reply.
            try:
                data=json.loads(prompt.split("Data: ",1)[1])
                log("STORY CARD AUDIT "+json.dumps(dict(cards=data["cards"],brief=data["context"].get("brief"),slots=data["slots"],reply=reply,validated=bool(editor.director.story_cards_reply(reply,data["cards"],data.get("chronological_coverage")))),default=str))
            except (ValueError,TypeError,KeyError,IndexError):
                log("STORY REQUEST AUDIT "+json.dumps(dict(prompt_head=head,reply=reply),default=str))
        calls.append(dict(prompt_head=head,seconds=elapsed,valid=bool(reply),story_prompt=story_prompt,factual_receipt=factual))
        write("model-calls.json",calls)
        return reply
    editor.ai_json=audit_ask
    work=root/"analysis"; work.mkdir(exist_ok=True)
    editor.bootstrap_reference_knowledge()
    matched=editor.find_inspiration("pregnancy family timelapse",work,log,topic="pregnancy",deep=0)
    failures=[]
    log("REFERENCE MATCH "+json.dumps(dict(watched=matched.get("watched"),measured=matched.get("measured_library"),summary=matched.get("summary"))))
    opts=dict(mode="montage",length=12,format=layout,captions=False,inspire=True,
              research_depth=0,preview=True,original=True,automusic=False,sfx=False,
              crowd=False,topic="family pregnancy journey",
              _music_brief="A moving silent short that follows a couple from early pregnancy through the growing belly to the two parents holding their newborn baby. Build anticipation, deliver the clearly visible baby reveal as the conclusion, preserve natural chronology and do not generate audio.")
    srcs=[str(p) for p in sorted((root/"sources").glob("*.mp4"))]
    assert len(srcs)==3
    for p in srcs:
        assert not editor.media_info(p)["has_audio"], "Pilot expects silent input"
    planner=editor.plan_by_roles
    def inspect_pool(*args,**kwargs):
        ans,cands=args[:2]
        rows=[]
        for i,x in enumerate(ans):
            times=sorted(set(round(float(c["t"]),4) for c in cands if c["si"]==i))
            rows.append(dict(input=i,duration=x["dur"],dead_from=x.get("dead_from"),
                            times=times,cut_times=x.get("cut_times"),broll=x.get("broll")))
        log("SOURCE POOL AUDIT "+json.dumps(rows,default=str))
        return planner(*args,**kwargs)
    editor.plan_by_roles=inspect_pool
    result=editor.make_edit(srcs,opts,log,root/"render-work",seed=919,out_path=root/"family-editorai.mp4")
    metrics=result["competition"]["metrics"]
    with closing(sqlite3.connect(editor.CACHE/"trials.sqlite3")) as db:
        records=db.execute("select report,chosen from trials where job=? order by trial",
                           (result["competition"]["job"],)).fetchall()
    trials=[]
    for raw,chosen in records:
        data=json.loads(raw)
        m=data["metrics"]
        trials.append(dict(chosen=bool(chosen),frames=m["frames"],silent=m["silent"],
          gap=m["av_length_gap_s"],faults=m["faults_s"],near_static=m["near_static_s"],
          freeze_duration=m.get("freeze_duration"),
          mean_join_cost=m["watch"]["mean_cost"],proposal=data["proposal"],
          timeline=data["timeline"],story=data.get("story"),story_alignment=data.get("story_alignment"),chronology=data.get("chronology"),
          story_before_repair=data.get("story_before_repair"),shot_repairs=data.get("shot_repairs"),
          effect_plan=data.get("effect_plan"),review_status=data.get("review_status"),
          visual_votes=data.get("visual_votes")))
    fields=("duration","fps","ai","music","degraded","creative_evidence","style_name","palette","pace","shots","source_review",
            "story","story_alignment","chronology","story_before_repair","shot_repairs","effect_plan","rhythm_contrast","timeline","research","qc")
    report=dict(result={k:result.get(k) for k in fields},trials=trials,model_calls=calls)
    write("render-result.json",report)
    log("REAL RENDER RESULT "+json.dumps(report,default=str))
    if len(trials)!=2 or sum(t["chosen"] for t in trials)!=1:
        failures.append("Expected two completed candidates and one winner")
    if any(not editor.director.preserves_story(t.get("story_before_repair"),t.get("story_alignment")) for t in trials):
        failures.append("A rendered repair discarded retained narrative evidence")
    if any(t["chosen"] and t["faults"]["frozen"] for t in trials):
        log("QUALITY WARNING: selected candidate still has independently flagged static/frozen footage")
        if require_clean_opener:
            failures.append("Selected candidate still has independently flagged static/frozen footage")
    if require_clean_opener and not any(t["chosen"] and len(t.get("story_alignment") or ())==3
            and all(a.get("retained") and a.get("rendered_evidence")=="source-time"
                    for a in t["story_alignment"]) for t in trials):
        failures.append("Selected candidate lacks all three sampled source-time narrative anchors")
    if metrics["frames"]!=360 or not metrics["silent"] or result["degraded"]:
        failures.append("Incorrect frames, unintended sound or degraded output")
    if metrics["av_length_gap_s"]>=.08 or metrics["over_full_scale"]!=0:
        failures.append("Decoded audio/video integrity failure")
    if (result.get("creative_evidence") or {}).get("status")!="directed":
        failures.append("Selected candidate not verified directed by actual production evidence")
    if result["ai"]!=model or not any(c["valid"] and c["story_prompt"] for c in calls):
        failures.append("No genuine response from the creative director")
    fact_errors=factual_errors(result,calls)
    print("INDEPENDENT FACTUAL RECEIPT GATE "+json.dumps(dict(errors=fact_errors,
        independent_model_quality_certified=False,shared_weight_corroboration_only=True)),flush=True)
    failures.extend(fact_errors)
    clock_errors=actual_source_clock_errors(result,srcs,editor.FFPROBE,editor.FFMPEG)
    print("INDEPENDENT SOURCE CLOCK RECEIPT GATE "+json.dumps(dict(errors=clock_errors)),flush=True)
    failures.extend(clock_errors)
    actual_geometry=editor.media_info(result["path"])
    expected_geometry=editor.FORMATS[layout]
    geometry_ok=(actual_geometry["w"],actual_geometry["h"])==expected_geometry and (result.get("w"),result.get("h"))==expected_geometry
    print("INDEPENDENT ACTUAL GEOMETRY GATE "+json.dumps(dict(layout=layout,expected=list(expected_geometry),actual=[actual_geometry["w"],actual_geometry["h"]],ok=geometry_ok)),flush=True)
    if not geometry_ok:failures.append("Actual decoded export geometry differs from explicit layout")
    if not Path(result["preview"]).is_file() or not Path(result["path"]).is_file():
        failures.append("Missing output")
    # Independent chronology check: the source names and input order were
    # randomized relative to the original visual story. A=late, B=early, C=middle.
    # Do not mistake retention of model-chosen anchors for correct story.
    phases=[]
    timeline=result.get("timeline") or []
    for anchor in result.get("story_alignment") or []:
        t=anchor.get("output_time_s", -1)
        shot=next((x for x in timeline if x["t0"] <= t < x["t0"]+x["dur"]),None)
        phases.append(dict(phase=anchor.get("phase"),input=shot.get("input") if shot else None,
                            source_sample_s=anchor.get("source_sample_s"),retained=anchor.get("retained"),
                            evidence=anchor.get("rendered_evidence")))
    order=[x.get("input") for x in phases]
    sequence=[s.get("input") for s in timeline]
    order_rank={1:0,2:1,0:2}
    monotonic=all(order_rank.get(x,-1)<=order_rank.get(y,-1) for x,y in zip(sequence,sequence[1:]))
    # Prior independent visual inspection identified the newborn at 33.582s
    # in the original (8.582s in clip A). Allow 0.6s around that known moment.
    resolution_ok=bool(len(phases)==3 and phases[-1]["input"]==0 and
                       isinstance(phases[-1]["source_sample_s"],(int,float)) and
                       abs(phases[-1]["source_sample_s"]-8.582)<=.6)
    print("INDEPENDENT NARRATIVE GATE "+json.dumps(dict(phases=phases,sequence=sequence,
          monotonic=monotonic,resolution_ok=resolution_ok)),flush=True)
    if order!=[1,2,0] or not monotonic or not resolution_ok:
        failures.append("The independently specified chronology or known newborn sample was not demonstrated")
    if any(t["chosen"] and any(t["faults"].values()) for t in trials):
        failures.append("The selected render has independently flagged visual defects")
    write("gate-result.json",{"failures":failures})
    assert not failures, "; ".join(failures)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--model",required=True)
    parser.add_argument("--repo",type=Path,required=True)
    parser.add_argument("--require-clean-opener",action="store_true")
    parser.add_argument("--format",choices=("landscape","vertical"),default="landscape")
    args=parser.parse_args()
    run(args.root,args.model,args.require_clean_opener,args.repo,args.format)
