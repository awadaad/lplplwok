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


def run(root, model, require_clean_opener=False):
    root=root.resolve()
    repo=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(repo))
    os.environ.update(EDITOR_DATA=str(root/"test-data"),
        EDITOR_REFERENCE_LIBRARY=str(root/"references"),EDITOR_AI="auto",
        EDITOR_AI_MODEL=model,EDITOR_FPS="30",EDITOR_VISION="off",EDITOR_POSE="off",
        EDITOR_MATTE="off",EDITOR_RIFE="off",EDITOR_CANDIDATES="2")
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
        calls.append(dict(prompt_head=head,seconds=elapsed,valid=bool(reply)))
        write("model-calls.json",calls)
        return reply
    editor.ai_json=audit_ask
    work=root/"analysis"; work.mkdir(exist_ok=True)
    matched=editor.find_inspiration("technology computer engineering montage",work,log,topic="technology",deep=0)
    unrelated=editor.find_inspiration("football penalty",work,log,topic="football",deep=0)
    def summary(p):
        return {k:p.get(k) for k in ("knowledge","measured_library","watched","learned","shot","palette","reference_profiles","summary")}
    prior={"shot":2.,"palette":"mono","hits":.4}
    control=editor.reference_style(prior,unrelated)
    changed=editor.reference_style(prior,matched)
    report=dict(matched=summary(matched),unrelated=summary(unrelated),matched_prior=changed,
                unrelated_prior=control,model=editor.AI.get("model"))
    write("reference-result.json",report)
    log("REFERENCE RESULT "+json.dumps(report,default=str))
    failures=[]
    if matched["measured_library"]!=2 or matched["watched"]!=2:
        failures.append("Expected two measured matching references")
    if unrelated["watched"]!=0 or control!=prior or changed==prior:
        failures.append("Reference relevance control failed")
    if not all(x["techniques"].get("ai",{}).get("content") for x in matched["reference_profiles"]
               if x["relevance"]=="brief match"):
        failures.append("Missing genuine model descriptions")
    # Keep collecting independent rendered evidence even if an earlier gate
    # failed. The complete run still fails; never report a fallback as Qwen.
    log("REFERENCE GATE "+json.dumps(failures))
    opts=dict(mode="montage",length=12,format="vertical",captions=False,inspire=True,
              research_depth=0,preview=True,original=True,automusic=False,sfx=False,
              crowd=False,topic="Roman telescope technology engineering",
              _music_brief="A silent cinematic short showing telescope assembly: establish the clean room, show the lift and alignment, then resolve with a final reveal. Preserve visual meaning, no generated audio.")
    srcs=[str(p) for p in sorted((root/"sources").glob("*.mp4"))]
    assert len(srcs)==4
    for p in srcs:
        assert not editor.media_info(p)["has_audio"], "Pilot expects silent input"
    result=editor.make_edit(srcs,opts,log,root/"render-work",seed=919,out_path=root/"roman-editorai.mp4")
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
          timeline=data["timeline"],story=data.get("story"),story_alignment=data.get("story_alignment"),
          creative_evidence=data.get("creative_evidence"),
          story_before_repair=data.get("story_before_repair"),shot_repairs=data.get("shot_repairs"),
          effect_plan=data.get("effect_plan"),review_status=data.get("review_status"),
          visual_votes=data.get("visual_votes")))
    fields=("duration","fps","ai","music","degraded","creative_evidence","style_name","palette","pace","shots","source_review",
            "story","story_alignment","story_before_repair","shot_repairs","effect_plan","rhythm_contrast","timeline","research","qc")
    report=dict(result={k:result.get(k) for k in fields},trials=trials,model_calls=calls,
                visual_review_evidence=result["competition"].get("visual_review_evidence"))
    write("render-result.json",report)
    log("REAL RENDER RESULT "+json.dumps(report,default=str))
    if (result.get("creative_evidence") or {}).get("status")!="directed":
        log("CREATIVE EVIDENCE WARNING: selected candidate lacks complete rendered story direction")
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
    if result["ai"]!=model or not any(c["valid"] and editor.director.is_story_prompt(c["prompt_head"]) for c in calls):
        failures.append("No genuine response from the creative director")
    if not Path(result["preview"]).is_file() or not Path(result["path"]).is_file():
        failures.append("Missing output")
    write("gate-result.json",{"failures":failures})
    assert not failures, "; ".join(failures)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--model",default="qwen3-vl:4b")
    parser.add_argument("--require-clean-opener",action="store_true")
    args=parser.parse_args()
    run(args.root,args.model,args.require_clean_opener)
