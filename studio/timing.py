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
    # The source-clock subtraction can leave a few floating-point ULPs.
    # An already aligned event should not perturb any frame or velocity.
    if abs(event - tau[k]) <= 1e-9:
        unchanged = np.diff(tau)*fps
        if (np.isfinite(speed).all() and np.allclose(unchanged, speed[:-1], rtol=1e-10, atol=1e-12)
                and np.all((unchanged >= speed[:-1] * .55) & (unchanged <= speed[:-1] * 1.65))):
            return tau, speed
    t = np.arange(len(tau))
    for clock in (t, tau):
        q = np.where(t <= k, clock / clock[k],
                     (clock[-1] - clock) / (clock[-1] - clock[k]))
        mapped = tau + (event - tau[k]) * q**2 * (3 - 2*q)
        v = np.diff(mapped) * fps
        if np.all((v >= speed[:-1] * .55) & (v <= speed[:-1] * 1.65)):
            return mapped, np.r_[v, speed[-1]]
    return None


def tracked_centers(path, tau, *, source_width=None, crop_left=0, crop_width=None):
    """Sample source-space framing once, including holds and reversals.

    Trackers observe the full decoded source, before the active-picture
    border crop. Convert to the actual integer crop's horizontal coordinates
    only after source-time interpolation. A full-width crop is an identity.
    """
    times, centers = zip(*path)
    result=np.interp(tau,times,centers)
    if source_width is None and crop_width is None:
        return result
    if (not all(isinstance(v,(int,np.integer)) and not isinstance(v,(bool,np.bool_))
                for v in (source_width,crop_left,crop_width))
            or not 0<crop_width<=source_width or not 0<=crop_left<=source_width-crop_width):
        raise ValueError("Invalid source crop geometry")
    if crop_left==0 and crop_width==source_width:
        return result
    return np.clip((result*source_width-crop_left)/crop_width,0.,1.)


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


def _axis(values):
    """Only numeric one-dimensional analyzer output can support a timing choice."""
    try:
        x = np.asarray(values, dtype=float)
    except (TypeError, ValueError, OverflowError):
        return np.empty(0)
    return x if x.ndim == 1 else np.empty(0)


def _beat_evidence(music, fps):
    """Match edit-clock beats to source-clock measurements, without filling gaps."""
    beats = _axis(music.get('beats'))
    try:
        start = float(music.get('start', 0))
    except (TypeError, ValueError, OverflowError):
        start = np.nan
    track_t = beats + start
    weight = np.zeros(len(beats))
    valid = np.isfinite(beats) & (beats >= 0) & np.isfinite(track_t) & (start >= 0)
    if 'beats_abs' in music or 'strength_abs' in music:
        # The planner may trim or filter relative beats after set_music_window.
        # Absolute pairs are authoritative; never zip stale window vectors.
        source = _axis(music.get('beats_abs'))
        strength = _axis(music.get('strength_abs'))
        if (len(source) and source.shape == strength.shape and np.isfinite(source).all()
                and np.all(np.diff(source) > 0)):
            i = np.searchsorted(source, track_t).clip(0, len(source)-1)
            prev = (i-1).clip(0)
            i = np.where(abs(source[prev]-track_t) < abs(source[i]-track_t), prev, i)
            matched = valid & (abs(source[i]-track_t) <= 1e-5)
            weight[matched] = strength[i[matched]]
    else:
        strength = _axis(music.get('strength'))
        if strength.shape == beats.shape:
            weight[valid] = strength[valid]

    # track_beats returns onset strength normalized across the recording.
    # Do not promote the strongest point in a quiet excerpt to a full hit.
    weight = np.where(np.isfinite(weight), np.clip(weight, 0, 1), 0)
    rms = _axis(music.get('rms'))  # full recording, dBFS per 0.5 s
    if len(rms):
        known = valid & (track_t >= 0) & (track_t < .5*len(rms))
        db = rms[np.floor(track_t[known]*2).astype(int)]
        weight[known] *= np.isfinite(db) & (db >= -60)
    # A phrase or drop can break a near-tie between real attacks. A label
    # cannot create an accent. Only the same rendered frame gets the bonus.
    frames = np.rint(beats*fps)
    phrase = _axis(music.get('phrases'))
    drop = _axis([music.get('drop')])
    cue = np.zeros(len(beats))
    for times, bonus in ((phrase, .045), (drop, .09)):
        on_structure = np.isin(frames, np.rint(times[np.isfinite(times)]*fps))
        cue = np.maximum(cue, np.where(on_structure & (weight >= .2), bonus, 0))
    return frames, weight, cue


def _measured_accent_observations(music, attacks=()):
    """Existing measured percussion/attack events on the selected source clock."""
    observations = []
    if not music:
        return observations
    try:
        start = float(music.get('start', 0.))
    except (TypeError, ValueError, OverflowError):
        return observations
    if not np.isfinite(start) or start < 0:
        return observations
    rms = _axis(music.get('rms'))

    def add(t, weight):
        try:
            t, weight = float(t), float(weight)
        except (TypeError, ValueError, OverflowError):
            return
        if not (np.isfinite(t) and t >= 0 and np.isfinite(weight) and weight > 0):
            return
        source_t = start + t
        if not np.isfinite(source_t):
            return
        if len(rms) and source_t < .5 * len(rms):
            db = rms[int(source_t * 2)]
            if not np.isfinite(db) or db < -60:
                return
        observations.append((t, min(1., weight)))

    acc = music.get('acc') or {}
    for row in acc.get('events', ()) or ():
        if isinstance(row, (tuple, list)) and len(row) >= 3 and row[1] in ('kick', 'snare'):
            try:
                add(float(row[0]) - start, row[2])
            except (TypeError, ValueError, OverflowError):
                continue
    for row in attacks or ():
        if isinstance(row, (tuple, list)) and len(row) >= 2:
            add(row[0], row[1])
    return observations


def cut_accent_strengths(music, cuts, fps, attacks=()):
    """Independent measured accent strength on final cut frames (within one frame).

    Cut scheduler weights can include an opening sentinel, structural bonuses,
    or invented subdivision weights. They are not measurements. Reuse the
    matched beat evidence and actual kick/snare or measured attack times.
    """
    cut_times = _axis(cuts)
    out = np.zeros(len(cut_times))
    if not music or not np.isfinite(fps) or fps <= 0:
        return out
    cut_times = np.rint(cut_times * fps) / fps
    _, strengths, _ = _beat_evidence(music, fps)
    beats = _axis(music.get('beats'))
    valid = np.isfinite(beats) & (strengths > 0)
    observations = list(zip(beats[valid], strengths[valid]))
    observations.extend(_measured_accent_observations(music, attacks))
    for t, weight in observations:
        mask = np.abs(cut_times - t) <= 1 / fps + 1e-9
        out[mask] = np.maximum(out[mask], weight)
    return out


def _action_anchor_evidence(music, fps, attacks=()):
    """Keep the matched beat grid, and admit real off-grid attack frames too.

    A ramp can already carry its source action on an observed subdivision.
    Ignoring that observation and forcing a nominal beat can warp the action
    hundreds of milliseconds away from the stronger actual musical event.
    """
    frames, strengths, structure = _beat_evidence(music, fps)
    if music.get('_unmetered_excerpt'):
        return frames, np.zeros_like(strengths), np.zeros_like(structure)
    actual = _measured_accent_observations(music, attacks)
    if not actual:
        return frames, strengths, structure
    try:
        start = float(music.get('start', 0.))
        # Do not admit real events from outside the chosen interval, even
        # where the recording itself carries other nearby attacks.
        length = float(music['L']) if music.get('L') is not None else float('inf')
        duration = float(music['dur']) if music.get('dur') is not None else float('inf')
        if not (np.isfinite(start) and start >= 0 and length > 0 and duration > start
                and (music.get('L') is None or np.isfinite(length))
                and (music.get('dur') is None or np.isfinite(duration))):
            return frames, strengths, structure
    except (TypeError, ValueError, OverflowError):
        return frames, strengths, structure
    phrases = _axis(music.get('phrases'))
    drops = _axis([music.get('drop')])
    cues = {}
    for axis, bonus in ((phrases, .045), (drops, .09)):
        for f in np.rint(axis[np.isfinite(axis)] * fps):
            cues[int(f)] = max(cues.get(int(f), 0.), bonus)
    for t, g in actual:
        if t >= length or start + t >= duration:
            continue
        frame = round(t * fps)
        # Structure is only a bounded tie-breaker at an independently
        # supported frame, not an attack manufactured from a song label.
        bonus = cues.get(frame, 0.) if g >= .2 else 0.
        existing = frames == frame
        if existing.any():
            strengths[existing] = np.maximum(strengths[existing], g)
            structure[existing] = np.maximum(structure[existing], bonus)
        else:
            frames = np.r_[frames, frame]
            strengths = np.r_[strengths, g]
            structure = np.r_[structure, bonus]
    return frames, strengths, structure


def align(plan, paths, infos, music, fps, detect, *, attacks=()):
    frames, strengths, structure = _action_anchor_evidence(music or {}, fps, attacks)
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
        offsets = frames - first
        valid = np.flatnonzero((offsets > .15*count) & (offsets < .85*count))
        if not len(valid):
            p['anchor_status'] = 'no interior beat'
            continue
        valid = valid[strengths[valid] >= .04]
        if not len(valid):
            p['anchor_status'] = 'no measured audio accent'
            continue
        start, i = p['s'], p['src']
        end = min(start + p['span'], infos[i]['duration'])
        source_fps=min(fps, infos[i].get('fps') or fps)
        impulses = away_from_cuts(detect(paths[i], start, end, fps_=source_fps),
                                  infos[i].get('cut_times'), source_fps)
        pairs = []
        for t, strength in impulses:
            if not start < t < end or not np.isfinite(strength) or strength <= 0:
                continue
            for j in valid:
                distance = abs(offsets[j]/count - p.get('ramp_peak', .45))
                weight = .65 * strength + .25 * strengths[j] + structure[j] - .1 * distance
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
