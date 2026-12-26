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
    from .sections import transient_mask
    strong = np.flatnonzero((rise >= .28 * peak) & (level >= .52 * peak))
    maxima = strong[(rise[strong] >= rise[np.maximum(0, strong - 1)]) &
                    (rise[strong] > rise[np.minimum(n - 1, strong + 1)])]
    ranked = maxima[np.argsort(-rise[maxima])]
    for i in transient_mask(level, ranked, hop / rate):
        j = i
        while j > max(0,i-5) and level[j-1] > prior[i] + .25*rise[i]:
            j -= 1
        # Suppress nearby attacks on the same reported onset clock. A crest
        # can move five bins earlier; comparing crest to onset is asymmetric.
        if any(abs(j-k) < 16 for k,_ in events):
            continue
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


_PRESETS = {"hard": "velocity", "velocity": "velocity", "smooth": "cinematic",
            "sad": "cinematic", "emotional": "cinematic", "cinematic": "cinematic",
            "aura": "aura"}


def parse_brief(text):
    """Parse style phrases after isolating song titles and quoted hooks."""
    import re
    options = {}
    blocked = set()
    word = r"(?:dark|cinematic|aura|hard|smooth|sad|emotional|velocity)"
    phrase = rf"{word}(?:\s+(?:and\s+)?{word})*"
    negative = r"(?:no|without|not|zonder)"

    def style(m):
        words = [w for w in m[2].lower().split() if w != 'and']
        if m[1]:
            for w in words:
                if w == 'aura':
                    options['no_glow'] = True
                if w in _PRESETS:
                    blocked.add(_PRESETS[w])
            if 'dark' in words:
                options['dark_grade'] = False
            return ' '
        if 'dark' in words:
            options['dark_grade'] = True
        if 'cinematic' in words:
            options['cinematic'] = True
        primary = next((w for w in reversed(words) if w not in ('dark', 'cinematic')), 'cinematic')
        if _PRESETS[primary] not in blocked:
            options.update(intent='hard' if primary == 'velocity' else primary, mode='montage')
        return ' '

    def effect(m):
        if m[1].lower() in ('aura', 'glow'):
            options['no_glow'] = True
            if m[1].lower() == 'aura':
                blocked.add('aura')
        else:
            options['no_flash'] = True
        return ' '

    text = re.sub(rf"(?i)(?<!\S)(?:({negative})\s+)?({phrase})\s+edit\b[,.!?]*", style, text)
    text = re.sub(rf"(?i)(?<!\S){negative}\s+(aura|glow|flash(?:es|ing)?|strobes?|"
                  r"strobing|flicker(?:ing)?)\b[,.!?]*", effect, text)
    if blocked:
        options['excluded_presets'] = sorted(blocked)
        if requested_preset(options) in blocked:
            options.pop('intent')
    text = re.sub(r"(?i)(?<!\S)edit[,.!?]*(?=\s|$)", " ", text)
    return text.strip(" ,"), options


def creative_intent(text):
    subject, options = parse_brief(text)
    return subject, options.get("intent", "")


def requested_preset(options):
    return _PRESETS.get(options.get("intent"))


def constrain_effects(plan, style):
    """Remove generated effects again on retries and template renders."""
    for shot in plan:
        if style.get('no_glow'):
            shot['aura'] = False
        if style.get('no_flash'):
            shot['flash'] = False
            for key in ('tin', 'tout'):
                if shot.get(key) in ('flash', 'dip'):
                    shot[key] = 'hard'
            shot['hits'] = [h for h in shot.get('hits', ())
                            if h[1] not in ('exposure', 'black', 'strobe', 'glitch', 'look')]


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


def rhythm_report(cuts,fps=30):
    durations=np.diff(np.asarray(cuts,float))
    if not len(durations):return dict(shots=0,dominant_ratio=0.,max_uniform_run=0)
    # Group near-identical frame lengths rather than gaming hundredth-seconds.
    step=max(1.,round(.07*fps))
    groups=np.rint(durations*fps/step).astype(int)
    _,counts=np.unique(groups,return_counts=True)
    longest=run=1
    for a,b in zip(durations[:-1],durations[1:]):
        run=run+1 if abs(a-b)<=max(2/fps,.12*min(a,b)) else 1
        longest=max(run,longest)
    return dict(shots=len(durations),dominant_ratio=round(float(counts.max()/len(durations)),3),
                max_uniform_run=longest)


def anticipation_pickup(cuts,strengths,music,length,protected=0.,fps=30,attacks=()):
    """Breathe into an observed hit without erasing another real hit/phrase.

    This is the one optional early pickup, not a new beat detector. Only
    actual kick/snare observations on the selected source clock or the
    separately measured excerpt attacks authorize it. A generated grid's
    strength, a bar label, or a proposed vocal cue cannot prove a payoff.
    No cut is retimed and no source excerpt is relocated.
    """
    if len(cuts)<=5 or len(strengths)!=len(cuts)-1 or not music or music.get("_unmetered_excerpt"):
        return cuts,strengths
    try:
        from .timing import cut_accent_strengths
        start=float(music["start"]);period=float(music["period"])
        if not (np.isfinite([start,period,length,protected,fps]).all()
                and start>=0 and period>0 and length>0 and fps>0
                and np.isfinite(cuts).all() and np.all(np.diff(cuts)>0)):
            return cuts,strengths
        # Reuse the final-render frame-clock and full-track RMS validation.
        # Do not let beat tracker weights alone authorize an extra creative
        # hold. Do protect a prior strong beat whose exact source pair exists.
        percussion_only=dict(music,beats=[])
        payoff=cut_accent_strengths(percussion_only,cuts[:-1],fps,attacks)
        prior=(cut_accent_strengths(music,cuts[:-1],fps,attacks)
               if music.get("beats_abs") is not None and music.get("strength_abs") is not None else payoff)
        section_rows=[(float(a),float(b),label) for a,b,label in (music.get("sections") or ())]
        phrases=music.get("phrases")
        boundaries=[float(t) for t in (phrases if phrases is not None else ())]
        boundaries.extend(t for a,b,_ in section_rows for t in (a,b))
        if music.get("drop") is not None:
            boundaries.append(float(music["drop"]))
        if not np.isfinite(boundaries).all():
            return cuts,strengths
    except (TypeError,ValueError,KeyError,AttributeError,OverflowError):
        return cuts,strengths
    edge_tol=max(1/fps+1e-9,.10*period)
    choices=[]
    for i in range(2,len(cuts)-2):
        a,b,c=cuts[i-2:i+1]
        if not (b>protected and c<=length*.65 and c-a<=1.8):
            continue
        # A pickup must not hold across a distinct existing phrase/section
        # boundary or slow an already measured build. End AT a payoff edge
        # without removing that edge itself.
        if (any(abs(b-t)<=edge_tol or a+edge_tol<t<c-edge_tol for t in boundaries)
                or any(label=="build" and lo<=b<hi for lo,hi,label in section_rows)):
            continue
        before,after=prior[i-1],payoff[i]
        if before>=.5 or after<.5:
            continue
        choices.append((after-.2*before,-i,i-1))
    if not choices:
        return cuts,strengths
    removed=max(choices)[2]
    return ([x for i,x in enumerate(cuts) if i!=removed],
            [g for i,g in enumerate(strengths) if i!=removed])


def shape_rhythm(cuts,strengths,period,sections=(),phrases=(),drop=None,protected=0.,fps=30):
    """Create contrast in mechanically uniform runs without inventing cuts.

    Retain the real accent timings and all protected section/phrase boundaries.
    Do not slow a musical build or erase an especially strong individual accent.
    """
    cuts=list(cuts);strengths=list(strengths)
    before=rhythm_report(cuts,fps)
    audit=dict(before=before,after=before,holds=[])
    if len(cuts)<7 or before["dominant_ratio"]<.65 or before["max_uniform_run"]<4 or not period:
        return cuts,strengths,audit
    d=np.diff(cuts)
    sec=list(sections or ())
    def at(t):
        return next((label for a,b,label in sec if a<=t<b),"mid")
    edges=[float(t) for a,b,_ in sec for t in (a,b)]
    protected_times=edges+[float(x) for x in phrases if x is not None]
    if drop is not None:protected_times.append(float(drop))
    tol=max(1/fps,.10*period)
    choices=[]
    def strength(i):
        return float(strengths[i]) if i<len(strengths) else 0.
    for i in range(2,len(cuts)-2):
        a,b,c=cuts[i-1:i+2]
        if a<protected+tol or any(abs(b-t)<=tol for t in protected_times):
            continue
        if at(a+tol)!=at(c-tol) or at(b)=="build":
            continue
        if any(a+tol<t<c-tol for t in protected_times):
            continue
        if abs(d[i-1]-d[i])>max(2/fps,.13*period) or min(d[i-1],d[i])>.95:
            continue
        limit=1.3 if at(b) in ("high","drop") else 1.9
        if c-a>limit+.02:
            continue
        if strength(i)>max(strength(i-1),strength(i+1))+.18:
            continue
        run=2
        for direction in (-1,1):
            k=i-2 if direction<0 else i+1
            while 0<=k<len(d) and abs(d[k]-d[i])<=max(2/fps,.13*period):
                run+=1;k+=direction
        if run<4:
            continue
        pos=(b-cuts[0])/max(.01,cuts[-1]-cuts[0])
        score=(strength(i+1)-strength(i))+.15*(1-abs(pos-.55))+.05*(at(b)=="breakdown")
        choices.append((score,i))
    removed=[]
    budget=min(4,max(1,int(len(d)*.18)))
    for _,i in sorted(choices,reverse=True):
        if any(abs(i-k)<3 for k in removed):continue
        removed.append(i)
        audit["holds"].append(dict(removed_cut_s=round(cuts[i],4),start_s=round(cuts[i-1],4),
                                   end_s=round(cuts[i+1],4),reason="contrast in uniform beat-cut run"))
        if len(removed)>=budget:break
    if not removed:return cuts,strengths,audit
    new=[t for i,t in enumerate(cuts) if i not in removed]
    weights=[g for i,g in enumerate(strengths) if i not in removed]
    after=rhythm_report(new,fps)
    if after["dominant_ratio"]>=before["dominant_ratio"]:
        return cuts,strengths,dict(before=before,after=before,holds=[])
    audit["after"]=after
    return new,weights,audit


def corrections(history, note):
    """Keep only recognized corrections from the last eight ratings."""
    vocabulary = {"too fast":"slow", "slower":"slow", "too slow":"fast", "faster":"fast",
                  "too many flashes":"no_flash", "no flashes":"no_flash", "less flashing":"no_flash",
                  "too much glow":"no_glow", "no glow":"no_glow"}
    return (history + [vocabulary.get(note.casefold().strip().rstrip(".!"), "")])[-8:]


def learned_defaults(history):
    votes = history[-8:]
    result = {k:True for k in ("no_flash","no_glow") if votes.count(k)>=2}
    diff = votes.count("fast") - votes.count("slow")
    if abs(diff)>=2:
        result["pace"] = "fast" if diff>0 else "slow"
    return result


def apply_defaults(opts, prefs):
    if any(opts.get(k) for k in ("ref_style","style_profile","template")):
        return {}
    applied = {}
    learned = prefs.get("learned_defaults") or {}
    if (opts.get("pace") in (None,"auto") and not opts.get("preset") and not opts.get("intent")
            and learned.get("pace") in ("slow","fast")):
        applied["pace"] = learned["pace"]
    requested = {"no_flash":opts.get("flicker"),
                 "no_glow":opts.get("aura_on") or opts.get("intent")=="aura"}
    for k in ("no_flash","no_glow"):
        if (learned.get(k) is True and k not in opts and not requested[k]
                and k[3:] not in (opts.get("_music_brief") or "").lower()):
            applied[k] = True
    opts.update(applied)
    return applied


def payoffs(energy, threshold, drop):
    """Reserve the musical drop before spacing secondary climaxes."""
    n = len(energy)
    if not n:
        return []
    chosen = [drop] if drop is not None else []
    if np.ptp(energy) < 1e-5:
        return chosen or [round((n-1)*.7)]
    for i in sorted(range(n), key=lambda k:-energy[k]):
        if energy[i]<threshold:
            break
        if all(abs(i-j)>=3 for j in chosen):
            chosen.append(i)
    return sorted(chosen)
