"""Report demonstrated creative direction, separately from availability and technical QC.

This records bounded model advice and source-reader observations, not the quality of
an image, story, identity, synchronization, or human preference. A model name or an
unvalidated model response never establishes creative direction.
"""
import math
from bisect import bisect_right
from itertools import accumulate
from . import director, timing

SCHEMA=1
ADVICE=("style_proposal","title_suggestion","effect_choices","alternative_pace")


def _writer_bounds(timeline,frame_count,fps):
    try:
        if (not isinstance(timeline,list) or not timeline or type(frame_count) is not int or frame_count<=0
                or type(fps) not in (int,float) or not math.isfinite(fps) or fps<=0.
                or any(not isinstance(p,dict) or type(p.get("dur")) not in (float,int)
                       or not math.isfinite(p["dur"]) or p["dur"]<=0. for p in timeline)):
            return None
        ends=list(accumulate(timing.frame_counts([p["dur"] for p in timeline],fps)))
        return ends if ends and ends[-1]==frame_count else None
    except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):
        return None


def _story_measurement(story, alignment, expected, *, frame_count=None, fps=None, timeline=None, strict=False):
    if not expected:
        return dict(status="not_applicable",required=0,retained=0,impulses_required=0,impulses_retained=0)
    phases=director.STORY_PHASES
    if not isinstance(story,dict) or story.get("status")!="directed":
        return dict(status="not_directed",required=len(phases),retained=0,impulses_required=0,impulses_retained=0)
    anchors=story.get("anchors")
    if not isinstance(anchors,dict) or set(anchors)!=set(phases) or not all(isinstance(a,dict) for a in anchors.values()):
        return dict(status="unverified",required=len(phases),retained=0,impulses_required=0,impulses_retained=0)
    if strict and not all(type(a.get("source")) is int and a["source"]>=0 and
                          type(a.get("at")) in (int,float) and math.isfinite(a["at"]) and a["at"]>=0.
                          for a in anchors.values()):
        return dict(status="unverified",required=len(phases),retained=0,impulses_required=0,impulses_retained=0)
    impulses={phase for phase,a in anchors.items() if isinstance(a.get("temporal"),dict)
              and a["temporal"].get("measured_impulse") is not None and a["temporal"].get("source")==a.get("source")}
    bounds=_writer_bounds(timeline,frame_count,fps) if strict else None
    rows={}
    if isinstance(alignment,list):
        for row in alignment:
            if not isinstance(row,dict) or row.get("phase") not in phases or row["phase"] in rows:
                rows={};break
            rows[row["phase"]]=row
    retained=[];impulses_retained=0
    for phase in phases:
        row=rows.get(phase,{})
        if (row.get("retained") is True and row.get("rendered_evidence")=="source-time"
                and type(row.get("output_frame")) is int and row["output_frame"]>=0
                and all(type(row.get(k)) in (int,float) and math.isfinite(row[k]) and row[k]>=0
                        for k in ("source_sample_s","source_error_s","output_time_s"))):
            if strict:
                if (not bounds or row.get("source_time_retained") is not True
                        or row["output_frame"]>=frame_count
                        or abs(row["output_time_s"]-row["output_frame"]/fps)>1e-5
                        or abs(abs(row["source_sample_s"]-anchors[phase]["at"])-row["source_error_s"])>1e-5):
                    continue
                owner=timeline[bisect_right(bounds,row["output_frame"])]
                if owner.get("src")!=anchors[phase]["source"] or owner.get("story_phase")!=phase:
                    continue
            retained.append(row["output_frame"])
            if (phase in impulses and row.get("measured_impulse_retained") is True and
                    (not strict or row.get("measured_impulse_source_time_retained") is True)):
                impulses_retained+=1
    # A missing/duplicated/out-of-order rendered identity cannot justify a full
    # story claim, even if a malformed record claims every anchor was retained.
    ordered=all(a<b for a,b in zip(retained,retained[1:]))
    if not ordered:
        retained=[];impulses_retained=0
    return dict(status="retained" if len(retained)==len(phases) and impulses_retained==len(impulses) else "partial",
                required=len(phases),retained=len(retained),impulses_required=len(impulses),impulses_retained=impulses_retained)


def required_story_measurement(result, frame_count):
    """Compact evidence for a positively requested structure, not lost identities.

    The competition binds the requirement to the actual brief on every
    fresh or restored montage. Generic montage retains the existing QC
    behavior. Only reader-grounded anchors inside the decoded frame clock
    count, never nominal/empty model responses.
    """
    request=result.get("_story_requirement") or {}
    if result.get("mode")!="montage" or not isinstance(request,dict):
        return None
    narrative=request.get("narrative") is True
    chronology=request.get("chronology") is True
    if not narrative and not chronology:
        return None
    measured=_story_measurement(result.get("story"),result.get("story_alignment"),narrative,
                                frame_count=frame_count,fps=result.get("fps"),timeline=result.get("timeline"),strict=True)
    missing=max(measured["required"]-measured["retained"],
                measured["impulses_required"]-measured["impulses_retained"])
    order="not_requested"
    if chronology:
        order="unverified"
        report=result.get("chronology")
        story=result.get("story") or {}
        anchors=story.get("anchors") if isinstance(story,dict) else None
        grounded=(isinstance(story,dict) and story.get("status")=="directed"
                  and isinstance(anchors,dict) and set(anchors)==set(director.STORY_PHASES)
                  and all(isinstance(a,dict) and type(a.get("source")) is int and a["source"]>=0 and
                          type(a.get("at")) in (int,float) and math.isfinite(a["at"]) and a["at"]>=0.
                          for a in anchors.values()))
        cards=story.get("observed_cards") if isinstance(story,dict) else None
        grounded=grounded and isinstance(cards,(list,tuple)) and all(any(
            isinstance(card,(list,tuple)) and len(card)==2 and type(card[0]) is int and
            card[0]==a["source"] and type(card[1]) in (int,float) and card[1]==a["at"]
            for card in cards) for a in anchors.values())
        timeline=result.get("timeline") or []
        if (grounded and _writer_bounds(timeline,frame_count,result.get("fps"))
                and isinstance(report,dict) and report.get("evidence")=="source reader"
                and isinstance(report.get("sequence"),list) and len(report["sequence"])==len(timeline)
                and all(isinstance(shot,dict) and type(shot.get("src")) is int and
                        type(source) is int and shot["src"]==source
                        for shot,source in zip(timeline,report["sequence"]))):
            violations=report.get("violations")
            unknown=report.get("unverified_shots")
            if report.get("status")=="consistent" and violations==[] and unknown==[]:
                order="consistent"
            elif (report.get("status")=="violation" and isinstance(violations,list) and violations
                    and all(isinstance(v,(tuple,list)) and len(v)==2 and type(v[0]) is int and
                            0<=v[0]<len(timeline) and v[1] in ("reader rewind","earlier anchor source",
                                                             "source time reused or reversed") for v in violations)):
                order="violation"
    return dict(narrative_requested=narrative,chronology_requested=chronology,
                status=measured["status"],anchors_required=measured["required"],
                anchors_verified=measured["retained"],unverified_checks=missing,
                impulses_required=measured["impulses_required"],impulses_verified=measured["impulses_retained"],
                chronology_status=order)


def expects_story(mode, template, shots, story):
    """Retain an attempted story requirement even if later shot merging shortened it."""
    return mode=="montage" and not template and (shots>=3 or
        isinstance(story,dict) and bool(story.get("status")))


def capture(result, *, model_requested, model_ready, model_paused, story_expected, title_suggestion=None):
    """Use only validated advisory outputs already admitted by the planner."""
    advice=[]
    if director.validate(result.get("creative_direction")):
        advice.append("style_proposal")
    if isinstance(title_suggestion,dict) and any(title_suggestion.get(k) for k in ("title","intro_words","hashtags")):
        advice.append("title_suggestion")
    effects=result.get("effect_plan")
    if isinstance(effects,dict) and effects.get("status")=="directed" and effects.get("adjustments"):
        advice.append("effect_choices")
    evidence=dict(schema=SCHEMA,model_requested=bool(model_requested),model_ready=bool(model_ready),
                  model_paused=bool(model_paused),story_expected=bool(story_expected),validated_advice=advice)
    return update(result,evidence)


def update(result, previous=None, *, proposal=None):
    """Re-evaluate story evidence on the retained candidate, including after repair.

    Old checkpoints never gain a success claim merely because they contain an
    installed model name or nominal anchor list. New evidence is compact and
    JSON-safe, with no prompts, response text, or private images.
    """
    previous=result.get("creative_evidence") if previous is None else previous
    if (not isinstance(previous,dict) or previous.get("schema")!=SCHEMA
            or any(type(previous.get(k)) is not bool for k in ("model_requested","model_ready","model_paused","story_expected"))
            or not isinstance(previous.get("validated_advice"),list)
            or any(x not in ADVICE for x in previous["validated_advice"])):
        return dict(status="unverified")
    out={k:previous[k] for k in ("schema","model_requested","model_ready","model_paused","story_expected")}
    out["validated_advice"]=[k for k in ADVICE if k in previous["validated_advice"]]
    if (isinstance(proposal,dict) and proposal.get("source")=="local model"
            and proposal.get("pace") in ("slow","normal","fast")
            and isinstance(proposal.get("intent"),str) and 0<len(proposal["intent"])<=300
            and "alternative_pace" not in out["validated_advice"]):
        out["validated_advice"].append("alternative_pace")
    story=_story_measurement(result.get("story"),result.get("story_alignment"),out["story_expected"])
    out["story"]=story
    if story["status"]=="retained":
        status="directed"
    elif not out["story_expected"]:
        status="not_applicable"
    elif story["status"] in ("partial","unverified") or out["validated_advice"]:
        status="partial"
    elif not out["model_requested"] or not out["model_ready"]:
        status="no_ai"
    else:
        status="fallback"
    out["status"]=status
    return out


def message(result):
    """Delivery text mirrors current evidence, never the configured model tag."""
    text=_message(result)
    metrics=(result.get("competition") or {}).get("metrics") or {}
    required=metrics.get("required_story_evidence")
    if not isinstance(required,dict):
        return text
    if required.get("narrative_requested") is True and required.get("status")!="retained":
        n,total=required.get("anchors_verified"),required.get("anchors_required")
        warning=(f"Requested narrative structure unverified: {n}/{total} editor story-anchor checks verified."
                 if type(n) is int and type(total) is int and 0<=n<=total else
                 "Requested narrative structure remains unverified.")
        imp,need=required.get("impulses_verified"),required.get("impulses_required")
        if type(imp) is int and type(need) is int and 0<=imp<need:
            warning+=f" {imp}/{need} required measured action points verified."
        # Do not let a nominal success label contradict stricter actual
        # decoded-frame evidence for a user-required narrative.
        if text.startswith("Creative direction: 3/3"):
            text=warning
        else:text+=" "+warning
    if required.get("chronology_requested") is True:
        order=required.get("chronology_status")
        if order=="violation":
            text+=" Requested chronology has measured source-order backtracking."
        elif order!="consistent":
            text+=" Requested chronology remains unverified."
        else:
            text+=" Grounded source order verified; factual event order is not certified."
    return text


def _message(result):
    evidence=update(result)
    status=evidence["status"]
    if status=="directed":
        return "Creative direction: 3/3 selected story anchors reached the source-frame reader. Quality is not certified."
    if status=="partial":
        story=evidence["story"]
        if story["status"] in ("partial","unverified"):
            text=f"Partial creative direction: {story['retained']}/{story['required']} selected story anchors verified in the render."
            if story["impulses_required"] and story["impulses_retained"]<story["impulses_required"]:
                text+=f" {story['impulses_retained']}/{story['impulses_required']} measured action points retained."
            return text
        return "Partial creative direction: validated model advice, but no validated story treatment; built-in planning used."
    if status=="fallback":
        if evidence["model_paused"]:
            return "Creative direction fallback: local model paused after failed requests; built-in planning used."
        return "Creative direction fallback: no validated story treatment; built-in planning used."
    if status=="no_ai":
        return "Creative direction: local model off or unavailable; built-in planning used."
    if status=="not_applicable":
        return "Three-beat story direction not required for this edit."
    return "Creative direction evidence unavailable for this saved or uninstrumented result."
