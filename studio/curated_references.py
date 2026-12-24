"""Offline sampling of explicitly approved visual-only reference masters.

No URL downloading, generated audio, raw media retention or implicit rights
approval. A caller supplies the source file plus reviewed attribution, rights,
and source URL. The existing editor's measurement and model describe actual
pixels. A single work counts once even if multiple windows are considered.
"""
import math
from statistics import median


def windows(duration):
    if not math.isfinite(duration) or duration<3 or duration>86400:
        raise ValueError("Unsupported reference duration")
    if duration<=40:
        return [(0.,duration)]
    width=12.
    return [(0.,width),((duration-width)/2,(duration+width)/2),(duration-width,duration)]


def pace_evidence(parts):
    """Only inter-cut spans with observed endpoints count as complete shots.

    Edge spans are censored: they show a hold of at least that duration.
    Do not infer the pace of unsampled gaps or let one fast burst dominate
    multiple long holds. The estimator is visual histogram evidence, not
    a human-verified cut list.
    """
    bounded=[];holds=[];cut_count=0;total=0.
    for p in parts:
        dur=float(p["dur"])
        total+=dur
        cuts=sorted(set(float(c) for c in p.get("_cuts",[]) if 0<c<dur))
        cut_count+=len(cuts)
        holds.extend((cuts[0],dur-cuts[-1]) if cuts else (dur,))
        # Exclude flash-adjacent intervals rather than label each flash a cut.
        for i,(a,b) in enumerate(zip(cuts,cuts[1:])):
            if b-a<.2-1e-8: continue
            if i>0 and a-cuts[i-1]<.2-1e-8: continue
            if i+2<len(cuts) and cuts[i+2]-b<.2-1e-8: continue
            bounded.append(b-a)
    coverage=sum(bounded)/total
    evidence=dict(pace_shots=len(bounded),pace_coverage=coverage,
                  observed_hold_max=max(holds),cut_density=cut_count/total,
                  cuts=cut_count)
    if len(bounded)>=3 and coverage>=.5:
        evidence["shot"]=float(median(bounded))
    return evidence


def measure(path, duration, measure_clip, ask=None, metadata=None):
    """Sample start, middle and end of longer works, using one visual request."""
    scope=windows(duration)
    parts=[]
    thumbs=[];times=[]
    measured=[]
    for a,b in scope:
        st=measure_clip(path,max_sec=b-a,start_sec=a,thumbs=ask is not None,visual_only=True)
        if not st or not math.isfinite(float(st.get("dur",0))) or abs(st["dur"]-(b-a))>.25:
            raise ValueError("Incomplete reference sample")
        parts.append(st)
        measured.append([round(a,3),round(min(b,a+st["dur"]),3)])
        if ask is not None and st.get("_thumbs") is not None and len(st["_thumbs"]):
            frames=st["_thumbs"]
            n=len(frames)
            positions=[min(n-1,round((n-1)*f)) for f in ((.1,.5,.9) if len(scope)>1 else (.05,.16,.28,.4,.52,.64,.76,.88,.98))]
            for i in positions:
                thumbs.append(frames[i]);times.append(a+i/4)
    if len(parts)==1:
        profile=dict(parts[0])
    else:
        profile={k:float(median(p[k] for p in parts)) for k in ("hits","bw","lum","sat","hue","aspect")}
        profile.update(dur=sum(p["dur"] for p in parts),cuts=sum(p["cuts"] for p in parts),
                       palette=max(sorted({p["palette"] for p in parts}),key=lambda k:sum(p["palette"]==k for p in parts)),
                       format=parts[0]["format"])
        # Do not invent a full-work rhythm arc or final fade from sparse windows.
    # The legacy whole-window shot statistic and its quantiles include
    # censored edges; never expose either as full shot lengths.
    profile.pop("shot",None)
    profile.pop("shot_quantiles",None)
    profile.update(pace_evidence(parts))
    if ask is not None and thumbs:
        profile["_sample_times"]=times
        profile["_thumbs"]=thumbs
        observation=ask(profile,metadata or {})
        if isinstance(observation,dict):
            profile["ai"]=observation
    return profile,measured
