"""Constrain an integrated speed curve at a measured source event."""
import numpy as np


def anchor(tau, speed, fps, event, accent):
    """Preserve both ends and velocity continuity using two smoothstep offsets."""
    k = round(accent * fps)
    if not 2 <= k < len(tau) - 2 or not 0 < event < tau[-1]:
        return None
    # Ease in source time so slow sections have a proportionately small
    # adjustment budget. Preserve the legacy curve when it already fits.
    if not np.isfinite(event) or not 0 < tau[k] < tau[-1]:
        return None
    t = np.arange(len(tau))
    for clock in (t, tau):
        q = np.where(t <= k, clock / clock[k],
                     (clock[-1] - clock) / (clock[-1] - clock[k]))
        mapped = tau + (event - tau[k]) * q**2 * (3 - 2*q)
        v = np.diff(mapped) * fps
        if np.all((v >= speed[:-1] * .55) & (v <= speed[:-1] * 1.65)):
            return mapped, np.r_[v, speed[-1]]
    return None


def tracked_centers(path, tau):
    """Sample source-space framing once, including holds and reversals."""
    times, centers = zip(*path)
    return np.interp(tau, times, centers)


def choose_anchor(tau, speed, fps, options):
    """Test measured pairs against the actual integrated curve before committing."""
    best = None
    for event, accent, weight in options:
        trial = anchor(tau, speed, fps, event, accent)
        if trial is None:
            continue
        _, adjusted = trial
        strain = float(np.max(np.abs(adjusted / speed - 1)))
        merit = weight - .5 * strain
        if best is None or merit > best[0]:
            best = merit, (event, accent), trial
    return best


def align(plan, paths, infos, music, fps, detect):
    beats = np.asarray((music or {}).get('beats', []))
    strengths = np.asarray((music or {}).get('strength', []))
    if strengths.shape != beats.shape:
        strengths = np.ones_like(beats)
    strengths = np.clip(np.nan_to_num(strengths), 0, None)
    strengths = strengths / max(float(strengths.max(initial=0)), 1e-8)
    if not plan:
        return
    counts = frame_counts([p["dur"] for p in plan], fps)
    frame = round(plan[0].get('t0', 0) * fps)
    for p, count in zip(plan, counts):
        first = frame
        frame += count
        for key in ('_anchor', '_pairs', 'anchor_applied', 'anchor_status'):
            p.pop(key, None)
        if not p.get('ramp') or p.get('dialogue') or p.get('card') or any(
                h[1] in ('rewind', 'stutter') for h in p.get('hits', [])):
            continue
        # Round the absolute timestamp once. Rounding relative to the
        # unquantized cut can put the event on the neighboring frame.
        offsets = np.rint(beats * fps) - first
        valid = np.flatnonzero((offsets > .15*count) & (offsets < .85*count))
        if not len(valid):
            p['anchor_status'] = 'no interior beat'
            continue
        start, i = p['s'], p['src']
        end = min(start + p['span'], infos[i]['duration'])
        source_fps=min(fps, infos[i].get('fps') or fps)
        impulses = away_from_cuts(detect(paths[i], start, end, fps_=source_fps),
                                  infos[i].get('cut_times'), source_fps)
        pairs = []
        for t, strength in impulses:
            if not start < t < end or not np.isfinite(strength):
                continue
            for j in valid:
                distance = abs(offsets[j]/count - p.get('ramp_peak', .45))
                weight = .65 * strength + .25 * strengths[j] - .1 * distance
                pairs.append((float(t-start), float(offsets[j]/fps), float(weight)))
        p['anchor_status'] = 'pending' if pairs else 'no motion event'
        if pairs:
            p['_pairs'] = pairs
            p['_anchor'] = max(pairs, key=lambda pair: pair[2])[:2]


def frame_counts(durations, fps):
    """Allocate at least one frame to each shot while preserving the total."""
    ends = np.rint(np.cumsum(durations)*fps).astype(int)
    if not len(ends) or ends[-1] < len(ends):
        raise ValueError('Timeline cannot fit at this frame rate')
    previous = 0
    counts = []
    for i, end in enumerate(ends):
        boundary = min(max(int(end), previous+1), int(ends[-1])-len(ends)+i+1)
        counts.append(boundary-previous)
        previous = boundary
    return counts


def camera_residual(flow):
    """Robustly remove widespread affine camera motion, not only translation.

    The fit uses distributed sparse samples. A local moving subject is an
    outlier; rotation and scale shared across the frame are camera motion.
    If no distributed consensus exists, retain the conservative median model.
    """
    fl=np.asarray(flow,dtype=np.float32)
    if fl.ndim!=3 or fl.shape[2]!=2 or not np.isfinite(fl).all():
        raise ValueError("Invalid optical-flow field")
    h,w=fl.shape[:2]
    yy,xx=np.mgrid[0:h,0:w]
    x=2*xx/max(1,w-1)-1
    y=2*yy/max(1,h-1)-1
    step=max(1,min(h,w)//14)
    design=np.stack([np.ones_like(x),x,y],axis=-1)
    X=design[::step,::step].reshape(-1,3)
    Y=fl[::step,::step].reshape(-1,2)
    if len(Y)<12:
        return fl-np.median(Y,axis=0)
    keep=np.ones(len(Y),dtype=bool)
    try:
        for _ in range(3):
            beta,*_=np.linalg.lstsq(X[keep],Y[keep],rcond=None)
            residual=np.linalg.norm(Y-X@beta,axis=1)
            cutoff=max(.12,float(np.percentile(residual,70)))
            keep=residual<=cutoff
            if int(keep.sum())<max(8,int(len(Y)*.55)): break
        quadrant=[np.count_nonzero(keep & (X[:,1]*a>=0)&(X[:,2]*b>=0)) for a,b in ((1,1),(1,-1),(-1,1),(-1,-1))]
        if keep.sum()>=.55*len(Y) and min(quadrant)>=3:
            camera=design@beta
            return (fl-camera).astype(np.float32)
    except np.linalg.LinAlgError:
        pass
    return fl-np.median(Y,axis=0)


def action_energy(flow):
    """Local residual motion with spatial support; not identity/action recognition."""
    magnitude=np.linalg.norm(camera_residual(flow),axis=2)
    h,w=magnitude.shape
    # Decoder/flow boundary artifacts during pans are not subject motion.
    dy,dx=max(1,round(h*.07)),max(1,round(w*.07))
    if h>2*dy+8 and w>2*dx+8:
        magnitude=magnitude[dy:h-dy,dx:w-dx]
    high=max(float(np.percentile(magnitude,95)),.7*float(np.percentile(magnitude,99)))
    if high<.3 or float(np.mean(magnitude>=max(.3,.4*high)))<.006:
        return 0.
    return high


def motion_impulses(energies, fps, base=0.):
    """Reject cuts, artificial boundary changes and imperceptibly small motion."""
    values=np.asarray(energies,dtype=float)
    if len(values)<7 or not np.isfinite(fps) or fps<=0:
        return []
    valid=np.isfinite(values)
    if not valid.any():
        return []
    filled=np.where(valid,values,np.median(values[valid]))
    # Edge padding avoids a synthetic acceleration/deceleration at read limits.
    sm=np.convolve(np.pad(filled,(1,1),mode="edge"),[.25,.5,.25],mode="valid")
    delta=np.r_[0.,np.diff(sm)]
    score=np.maximum(0,-delta)+.6*np.maximum(0,delta)
    # A missing flow or scene boundary invalidates its neighboring derivatives.
    safe=np.ones(len(values),dtype=bool)
    for k in np.flatnonzero(~valid):
        safe[max(0,k-2):min(len(values),k+3)]=False
    safe[:2]=False
    safe[-2:]=False
    previous=np.r_[sm[0],sm[:-1]]
    # Small one-frame flow noise is common under camera movement. Require
    # sustained support nearby, or a strong isolated residual.
    support=np.convolve((filled>=.3).astype(int),np.ones(5,dtype=int),mode="same")
    strong=np.maximum(filled,np.r_[filled[0],filled[:-1]])>=1.
    score=np.where(safe & (np.maximum(sm,previous)>=.35) & ((support>=3)|strong),score,0.)
    floor=max(.07,float(np.median(score[safe]))*2.5) if safe.any() else .07
    found=[]
    for k in np.argsort(-score):
        if score[k]<floor:
            break
        if all(abs(int(k)-j)>=max(2,round(fps*.12)) for j,_ in found):
            found.append((int(k),float(score[k])))
        if len(found)==6:
            break
    if not found: return []
    maximum=found[0][1]
    return [(base+(k+.5)/fps,v/maximum) for k,v in found if v>=maximum*.35]


def away_from_cuts(impulses, cuts, fps):
    guard=max(.09,2/max(1.,fps))
    return [(t,s) for t,s in impulses if not any(abs(t-c)<=guard for c in (() if cuts is None else cuts))]
