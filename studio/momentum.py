"""Refine fast montages against attacks in the selected audio window."""
import numpy as np


def attacks(music, length, rate):
    """Use short-time power rises. Quiet subdivisions should lose to prominent attacks."""
    hop = round(.005 * rate)
    start = round(music['start'] * rate)
    data = music['audio'][start:start + round(length * rate)]
    n = len(data) // hop
    if n < 16:
        return []
    power = np.square(data[:n*hop].reshape(n, -1), dtype=np.float64).mean(axis=1)
    level = np.sqrt(power)
    peak = np.percentile(level, 99)
    if peak < 1e-4:
        return []
    prior = np.convolve(np.pad(level, (8, 0)), np.ones(8)/8, 'valid')[:n]
    rise = np.maximum(0, level - prior)
    events = []
    for i in np.argsort(-rise):
        if rise[i] < .28 * peak:
            break
        if level[i] < .52 * peak or any(abs(i-j) < 16 for j,_ in events):
            continue
        j = i
        while j > max(0,i-5) and level[j-1] > prior[i] + .25*rise[i]:
            j -= 1
        events.append((int(j), float(min(1, rise[i]/peak))))
    return [(j*hop/rate, strength) for j,strength in sorted(events)]


def refine(cuts, strengths, events, period, protected, fps):
    """Snap close cuts, preserve intentional holds, split long active gaps at most once."""
    if not events:
        return cuts, strengths
    radius = min(.105, .22*period)
    minimum = max(4/fps, min(.25, .48*period))
    boundaries = list(cuts)
    weights = list(strengths)
    for i, t in enumerate(cuts[1:-1],1):
        if t <= protected or min(t-cuts[i-1],cuts[i+1]-t) < minimum:
            continue
        nearby = [(g-.35*abs(x-t)/radius,x,g) for x,g in events if abs(x-t)<=radius]
        if nearby:
            _, x, g = max(nearby)
            snapped = round(x*fps)/fps
            if boundaries[i-1]+minimum <= snapped <= cuts[i+1]-minimum:
                boundaries[i] = snapped
                weights[i] = max(weights[i],g)
    out, scores = [], []
    for i,(a,b) in enumerate(zip(boundaries,boundaries[1:])):
        out.append(a)
        scores.append(weights[i])
        if a < protected or b-a < 1.8*period or b-a > 3.2*period:
            continue
        gap = max(minimum,.65*period)
        choices = [(g-.2*abs((x-a)/(b-a)-.5),x,g) for x,g in events
                   if g>=.60 and a+gap<=x<=b-gap]
        if choices:
            _, x, g = max(choices)
            snapped = round(x*fps)/fps
            if min(snapped-a,b-snapped)>=minimum:
                out.append(snapped)
                scores.append(g)
    return out+[cuts[-1]], scores


def opening_bonus(frames, following):
    """Reward sustained readable detail and early movement, avoid a near-duplicate cut."""
    if any(f is None for f in frames):
        return 0.
    seq = np.asarray(frames,dtype=float)
    contrast = np.clip(seq.std((1,2))/50,0,1)
    exposed = ((seq>12)&(seq<245)).mean((1,2))
    detail = np.abs(np.diff(seq,axis=2)).mean((1,2))
    clarity = np.minimum(1,detail/24)*contrast*exposed
    change = np.abs(np.diff(seq,axis=0)).mean((1,2))
    motion = np.clip(change/18,0,1)*np.clip((85-change)/35,0,1)
    duplicate = following is not None and np.abs(seq[-1]-following).mean()<9
    return float(.55*clarity.min()+.32*motion.mean()-.45*duplicate)


def clean_joins(plan, events, fps):
    """Keep a clear stretch of picture between transitions. Clear both halves together."""
    previous = False
    last_flash = -float('inf')
    for a,b in zip(plan,plan[1:]):
        if any(p.get('card') or p.get('dialogue') or p.get('tmpl') for p in (a,b)):
            previous = False
            continue
        kind = b.get('tin')
        strength = max((g for t,g in events if abs(t-b['t0'])<=1/fps), default=0.)
        aligned = strength>0
        redundant = kind=='flash' and (b['t0']-last_flash < 1.6 or strength < .55)
        if kind in ('whip','zoom','blur','spin','dip','flash') and not b.get('is_drop') and (
                min(a['dur'],b['dur']) < .36 or previous and a['dur']<.62 or not aligned or redundant):
            b['tin'] = a['tout'] = None
            if b.get('sfx') == 'whoosh':
                b['sfx'] = None
            if kind=='flash':
                b['flash'] = False
        previous = bool(b.get('tin'))
        if b.get('tin')=='flash':
            b['flash'] = False  # never stack two exposure effects at one join
            last_flash = b['t0']
            b['flash_mix'] = .32+.17*strength
        if previous:
            width = min(.11, .23*min(a['dur'],b['dur']))
            a['tr_out'] = b['tr_in'] = width


def creative_intent(text):
    """Extract explicit style phrases. Bare names and track titles stay intact."""
    import re
    match = re.search(
        r"(?i)(?<!\S)((?:dark\s+)?(?:aura|sad|emotional|hard|smooth))\s*edit\b", text)
    if not match or re.search(r"(?i)\b(?:no|without|not)\s+$", text[:match.start()]):
        return text, ""
    return (text[:match.start()] + " " + text[match.end():]).strip(" ,"), match[1].lower().split()[-1]


def moment_bias(features, intent, role):
    """Bounded preferences among eligible shots, using existing analysis only."""
    if not features or not intent:
        return 0.
    motion = min(1., features["mot"])
    detail = min(1., features["detail"])
    still = 1 - motion
    face = features["face"]
    if intent == "aura":
        # Favor a readable portrait or a clear silhouette at the reveal.
        return (.85 if role in ("reaction", "payoff") else .28) * (
            .55 * face + .30 * detail + .15 * still)
    if intent in ("sad", "emotional"):
        return .65 * still * (.4 * detail + .6 * face)
    if intent == "hard":
        return .7 * motion * (features["peak"] if role == "payoff" else .45)
    if intent == "smooth":
        return .45 * detail / (1 + abs(features["rise"]) + abs(features["fall"]))
    return 0.
