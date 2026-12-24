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
        profile={k:float(median(p[k] for p in parts)) for k in ("shot","hits","bw","lum","sat","hue","aspect")}
        profile.update(dur=sum(p["dur"] for p in parts),cuts=sum(p["cuts"] for p in parts),
                       palette=max(sorted({p["palette"] for p in parts}),key=lambda k:sum(p["palette"]==k for p in parts)),
                       format=parts[0]["format"])
        # Do not invent a full-work rhythm arc or final fade from sparse windows.
    if ask is not None and thumbs:
        profile["_sample_times"]=times
        profile["_thumbs"]=thumbs
        observation=ask(profile,metadata or {})
        if isinstance(observation,dict):
            profile["ai"]=observation
    return profile,measured
