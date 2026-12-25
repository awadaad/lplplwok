"""Bounded footage acquisition planning and verified coverage accounting.

Search/preview ranks are discovery hints, not identity or quality proof.
Only independently qualified, source-bounded windows contribute to coverage.
This module is pure: no provider/media access, no model, no owner data.
"""
import math
import re
import unicodedata
from collections import defaultdict

MAX_QUERY_CALLS=32
MAX_PRESCREENS=40
MAX_SOURCE_ATTEMPTS=24
MAX_ROUNDS=8  # Safety ceilings, never a claim of adequate creative options.
SOFT_DEADLINE_S=900  # Stop launching new work; in-flight native calls have their own timeouts.
ID_RE=re.compile(r'^[A-Za-z0-9_-]{11}$')
HEX_RE=re.compile(r'^[0-9a-f]{64}$')

PURPOSES={
 'rap':(('performance','live performance'),('studio','studio session'),('portrait','interview'),
        ('visual','official music video'),('context','behind the scenes'),('archive','documentary'),('performance','live concert 4k')),
 'drill':(('performance','live performance'),('studio','freestyle session'),('portrait','interview'),
          ('visual','official music video'),('context','behind the scenes'),('archive','documentary')),
 'performance':(('performance','live performance'),('studio','studio session'),('portrait','interview'),
                ('visual','official video'),('context','behind the scenes'),('archive','documentary')),
 'football':(('action','goals skills'),('reaction','celebration reaction'),('context','tunnel entrance'),
             ('practice','training warm up'),('portrait','interview'),('action','match highlights')),
 'basketball':(('action','dunks crossovers'),('reaction','celebration reaction'),('practice','warm up training'),
               ('context','tunnel entrance'),('portrait','interview'),('action','game highlights')),
 'car':(('action','rolling shots 4k'),('detail','walkaround details'),('context','pov drive'),
        ('visual','cinematic'),('action','night drive'),('detail','interior exterior')),
 'gym':(('practice','training 4k'),('detail','exercise form'),('context','workout routine'),
        ('portrait','interview'),('action','physique posing')),
 'other':(('portrait','interview'),('archive','documentary'),('context','behind the scenes'),
          ('visual','public appearance'),('action','best moments'),('portrait','portrait footage'))
}
SCENE_CUES=(
 ('studio',r'\b(?:studio|recording booth|freestyle|cypher)\b'),
 ('portrait',r'\b(?:interview|portrait|podcast)\b'),
 ('performance',r'\b(?:concert|live performance|on stage)\b'),
 ('practice',r'\b(?:practice|training|warm[ -]?up|workout)\b'),
 ('action',r'\b(?:goals|skills|dunk|crossovers|rolling shots|drive|game action)\b'),
 ('reaction',r'\b(?:celebration|reaction)\b'),
 ('detail',r'\b(?:details?|interior|exterior|walkaround)\b'),
 ('context',r'\b(?:behind the scenes|tunnel entrance|public appearance)\b'),
 ('archive',r'\b(?:archive|documentary|historical)\b'),
)
AUDIO_TAIL=re.compile(r'\b(?:(?:set to|cut to|soundtrack|background music)\b|song\s*:|music\s*:)',re.I)
GENERIC_REQUEST=frozenset('make create generate produce build me a an the of about on with for edit edits editing video montage short shorts clip cinematic cool amazing good best jaw dropping jawdropping high quality better professional viral clean smooth hard soft emotional hype fast slow vertical landscape horizontal style aesthetic badass seconds second sec s length using please want like'.split())


def words(text):
    t=unicodedata.normalize('NFKD',str(text or '').casefold())
    return re.findall(r'[^\W_]+',''.join(c for c in t if not unicodedata.combining(c)))


def normalized(text):return ''.join(words(text))


def name_in_text(name,text):
    target=words(name);actual=words(text)
    return bool(target and any(actual[i:i+len(target)]==target for i in range(len(actual)-len(target)+1)))


def channel_hint(name,channel):
    """Exact contiguous name or compact name + known channel-label suffix.
    Never equate this with ownership (fan/Topic/impersonator possible)."""
    n=normalized(name);c=normalized(channel)
    return bool(n and (name_in_text(name,channel) or c in {n,n+'vevo',n+'topic',n+'official'}))


def scene_purposes(brief):
    positive=AUDIO_TAIL.split(str(brief or ''),maxsplit=1)[0]
    return [purpose for purpose,pattern in SCENE_CUES if re.search(pattern,positive,re.I)]


def person_name_only(name,brief):
    # Actual explicit scene/action semantics are not established by identity
    # alone. Only a narrowly recognized generic request may count verified
    # identity as relevance. Unknown residual words require scene evidence.
    positive=AUDIO_TAIL.split(str(brief or ''),maxsplit=1)[0]
    target=words(name);actual=words(positive)
    if not actual:return True
    if not target:return False
    residual=[];i=0
    while i<len(actual):
        if actual[i:i+len(target)]==target:i+=len(target)
        else:residual.append(actual[i]);i+=1
    return not scene_purposes(positive) and all(t in GENERIC_REQUEST or t.isdigit() or re.fullmatch(r'\d+(?:s|sec|k)',t) for t in residual)


def query_plan(name,category,brief='',aliases=()):
    """Distinct scene-purpose lanes; only source-provided alias labels.
    No invented identity, occupation or 'official' claim."""
    subject=' '.join(str(name or '').split())[:100]
    if not subject:return []
    ordered=[subject]
    for alias in aliases or ():
        if isinstance(alias,str):
            a=' '.join(alias.split())[:100]
            if a and normalized(a) not in {normalized(x) for x in ordered}:ordered.append(a)
        if len(ordered)>=3:break
    roles=list(PURPOSES.get(category,PURPOSES['other']))
    requested=scene_purposes(brief)
    defaults=dict(studio='studio session',portrait='interview',performance='live performance',practice='training',
                  action='action highlights',reaction='reaction moments',detail='visual details',context='behind the scenes',archive='documentary')
    roles += [(p,defaults[p]) for p in requested if p not in {r[0] for r in roles}]
    roles.sort(key=lambda r:(0 if r[0] in requested else 1,requested.index(r[0]) if r[0] in requested else 0))
    result=[dict(purpose='identity',query=subject,allow_shorts=False,n_res=12)]
    # For exact canonical/native source labels, preserve their own separate lane.
    result += [dict(purpose='identity_alias',query=a,allow_shorts=False,n_res=12) for a in ordered[1:]]
    result += [dict(purpose=purpose,query=f'{subject} {suffix}',allow_shorts=False,n_res=12) for purpose,suffix in roles]
    return unique_queries(result)


def unique_queries(rows):
    out=[];seen=set()
    for r in rows:
        key=(normalized(r.get('query')),bool(r.get('allow_shorts')))
        if key[0] and key not in seen:
            seen.add(key);out.append(r)
    return out


def preview_batch(candidates,screened,limit):
    """Round-robin purpose then channel, reserve one plausible text-rejected
    candidate. Absolutely no new identity, source or thumbnail dedup rule."""
    limit=max(0,int(limit));unseen=[e for e in candidates if e.get('id') not in screened]
    if not limit or not unseen:return []
    def score(e):return (float(e.get('rel') or 0),not bool(e.get('text_rejected')),str(e.get('id','')))
    ranked=sorted(unseen,key=score,reverse=True)
    regular=[e for e in ranked if not e.get('text_rejected')]
    uncertain=[e for e in ranked if e.get('text_rejected')]
    # Reserve one slot for lower-ranked/text-rejected metadata, never discard
    # the remaining reserve from future rounds.
    reserved=uncertain[0] if uncertain and regular and limit>=3 else None
    target=limit-bool(reserved)
    groups=defaultdict(list)
    for e in regular or uncertain:
        bucket=e.get('q_purpose') or 'unknown'
        groups[bucket].append(e)
    picked=[];channels=set();ids=set()
    order=sorted(groups,key=lambda g:score(groups[g][0]),reverse=True)
    while len(picked)<target:
        progress=False
        for g in order:
            xs=groups[g]
            candidate=next((x for x in xs if x.get('id') not in ids and
                            normalized(x.get('channel_id') or x.get('channel')) not in channels),None)
            if candidate is None:continue
            picked.append(candidate);ids.add(candidate['id'])
            channel=normalized(candidate.get('channel_id') or candidate.get('channel'))
            if channel:channels.add(channel)
            progress=True
            if len(picked)>=target:break
        if not progress:break
    # Fill remaining slots by lane diversity without a hard channel cap.
    while len(picked)<target:
        progress=False
        for g in order:
            candidate=next((x for x in groups[g] if x.get('id') not in ids),None)
            if candidate is not None:
                picked.append(candidate);ids.add(candidate['id']);progress=True
                if len(picked)>=target:break
        if not progress:break
    if reserved and reserved['id'] not in ids:
        picked.append(reserved);ids.add(reserved['id'])
    for e in ranked:
        if len(picked)>=limit:break
        if e['id'] not in ids:picked.append(e);ids.add(e['id'])
    return picked


def _number(x):return type(x) in (float,int) and math.isfinite(x)


def _merged(intervals):
    out=[]
    for a,b in sorted(intervals):
        if out and a<=out[-1][1]+1e-6:out[-1]=(out[-1][0],max(out[-1][1],b))
        else:out.append((a,b))
    return out


def required_coverage(length,clip_len,pace=None):
    length=max(6.,min(180.,float(length) if _number(length) else 30.))
    clip=max(2.,float(clip_len) if _number(clip_len) else 8.)
    # Two full requested durations of verified nonoverlapping coverage are
    # a planning headroom target, not proof of artistic quality. Faster
    # requested pacing benefits from more source diversity, not recycled clips.
    total=2.*length
    divisor=8. if pace in ('fast','insane') else 12. if pace=='slow' else 10.
    distinct=min(6,max(2,math.ceil(length/divisor)))
    per_source=max(clip*2.,length*.5)
    return dict(seconds=total,sources=distinct,per_source_cap=per_source)


def verified_coverage(receipts,length,clip_len,pace=None):
    need=required_coverage(length,clip_len,pace);groups=defaultdict(lambda:{'known':[],'unclocked':[]})
    digests=set();invalid=0;verified=0
    for r in receipts:
        if not isinstance(r,dict):invalid+=1;continue
        sha=r.get('sha256');vid=r.get('vid');duration=r.get('duration')
        if not isinstance(sha,str) or not HEX_RE.fullmatch(sha) or not isinstance(vid,str) or not vid or not _number(duration) or duration<=0:
            invalid+=1;continue
        if (r.get('identity') not in ('verified','not_required') or r.get('quality')!='verified' or r.get('relevance')!='verified'):
            invalid+=1;continue
        windows=r.get('windows')
        if not isinstance(windows,list) or not windows:invalid+=1;continue
        local=[]
        for w in windows:
            if not isinstance(w,dict):local=[];break
            a,b=w.get('start'),w.get('end')
            if not (_number(a) and _number(b) and 0<=a<b<=duration+1e-6):local=[];break
            local.append((float(a),float(b)))
        if not local:invalid+=1;continue
        if sha in digests:continue
        digests.add(sha);verified+=1
        local=_merged(local);group=groups[vid]
        start,end=r.get('section_start'),r.get('section_end')
        # Clock overlap can be unioned only when source and local extents
        # are explicitly verified to agree; otherwise count one best packet.
        known=(r.get('section_clock_verified') is True and _number(start) and _number(end)
               and 0<=start<end and abs((end-start)-duration)<=.1)
        if known:group['known'] += [(float(start)+a,float(start)+b) for a,b in local]
        else:group['unclocked'].append(sum(b-a for a,b in local))
    by_source={}
    for vid,g in groups.items():
        union=sum(b-a for a,b in _merged(g['known']))
        # An unknown source offset could overlap all known windows; don't add.
        total=max(union,max(g['unclocked'],default=0.))
        if total>0:by_source[vid]=min(total,need['per_source_cap'])
    seconds=sum(by_source.values());sources=len(by_source)
    return dict(seconds=seconds,sources=sources,verified_packets=verified,unverified_packets=invalid,
                by_source=by_source,target_seconds=need['seconds'],target_sources=need['sources'],
                met=seconds+1e-6>=need['seconds'] and sources>=need['sources'])


def next_batch_budget(coverage,remaining,clip_len):
    """Small adaptive batches: existing verified deficit + source diversity.
    A preview/download is never counted until the actual receipt qualifies."""
    deficit=max(0.,coverage['target_seconds']-coverage['seconds'])
    need_sources=max(0,coverage['target_sources']-coverage['sources'])
    estimate=max(need_sources,math.ceil(deficit/max(2.,float(clip_len))))
    return min(max(0,int(remaining)),max(1,min(4,estimate or 1)))

def work_budget(coverage,attempted,requested_sources,clip_len,initial_verified_seconds=0.):
    """Expand work estimates on actual yield, always bounded by safety ceilings.

    The initial estimate uses requested editorial headroom. Once real receipts
    arrive, estimate remaining work from observed qualifying seconds per source,
    not raw download count. Unknown coverage is not considered improvement.
    """
    base=max(2,int(requested_sources),math.ceil(coverage['target_seconds']/max(2.,float(clip_len)*1.5)))
    deficit=max(0.,coverage['target_seconds']-coverage['seconds'])
    need_sources=max(0,coverage['target_sources']-coverage['sources'])
    if attempted:
        observed=max(0.,coverage['seconds']-float(initial_verified_seconds))/attempted
        remaining=max(need_sources,math.ceil(deficit/max(.5,observed)))
        planned=max(base,attempted+remaining)
    else:
        planned=base
    sources=min(MAX_SOURCE_ATTEMPTS,planned)
    return dict(sources=sources,previews=min(MAX_PRESCREENS,max(16,2*sources+4)),
                queries=min(MAX_QUERY_CALLS,max(12,sources+8)),rounds=MAX_ROUNDS)
