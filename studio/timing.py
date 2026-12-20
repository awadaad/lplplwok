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
        impulses = detect(paths[i], start, end, fps_=min(fps, infos[i].get('fps') or fps))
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
