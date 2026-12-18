"""Constrain an integrated speed curve at a measured source event."""
import numpy as np


def anchor(tau, speed, fps, event, accent):
    """Preserve both ends and velocity continuity using two smoothstep offsets."""
    k = round(accent * fps)
    if not 2 <= k < len(tau) - 2 or not 0 < event < tau[-1]:
        return None
    t = np.arange(len(tau))
    q = np.where(t <= k, t / k, (len(tau) - 1 - t) / (len(tau) - 1 - k))
    mapped = tau + (event - tau[k]) * q**2 * (3 - 2*q)
    v = np.diff(mapped) * fps
    if np.any(v < speed[:-1] * .55) or np.any(v > speed[:-1] * 1.65):
        return None
    return mapped, np.r_[v, speed[-1]]


def align(plan, paths, infos, music, fps, detect):
    if music is None:
        return
    beats = np.asarray(music.get('beats', []))
    for p in plan:
        p.pop('_anchor', None)
        if not p.get('ramp') or p.get('dialogue') or p.get('card') or any(
                h[1] in ('rewind', 'stutter') for h in p.get('hits', [])):
            continue
        d, start, i = p['dur'], p['s'], p['src']
        offsets = beats - p['t0']
        valid = offsets[(offsets > .15*d) & (offsets < .85*d)]
        if not len(valid):
            continue
        end = min(start + p['span'], infos[i]['duration'])
        impulses = detect(paths[i], start, end, fps_=min(fps, infos[i].get('fps') or fps))
        if impulses:
            event = impulses[0][0] - start
            if 0 < event < end - start:
                p['_anchor'] = (float(event), float(min(valid, key=lambda x: abs(x-d*p.get('ramp_peak', .45)))))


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
