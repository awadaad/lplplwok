"""Read-only, scope-limited visual relationship advice; never a measured vote.

Separate from the full-source reference index. Bundled reviewed extracts
contain no audio, source media, model claims, global technique or pace prior.
A narrow brief match is not identity verification. Only compatible actual
eligible-card observations permit one optional relationship in story planning.
"""
import hashlib
import json
import math
from pathlib import Path
import re
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parents[1]
EVIDENCE=ROOT/'evaluation/dash_picture_extract_evidence.json'
SEED=ROOT/'studio/reference_seed.json'
EVIDENCE_SHA256='4c99b79f89e00c779f60a15bae7a0c043124b0e8ffb81930b3a282f128dbca28'  # pragma: allowlist secret -- public evidence digest
GROUP='blender-open-film-projects'
MODE='scoped-picture-observation-advisory'
NOTE='Three disjoint ten-second picture samples only; no full-work style, motion, audio, pace, identity or quality claim.'
IDS=('BigBuckBunny','ElephantsDream','TearsOfSteel')
TITLES={'BigBuckBunny':'Big Buck Bunny','ElephantsDream':'Elephants Dream','TearsOfSteel':'Tears of Steel'}
HEX=re.compile(r'[a-f0-9]{64}\Z')
NEG=re.compile(r"\b(?:no|not|never|avoid|exclude|without|instead of|don t|don't|do not)\b")
OTHER=re.compile(r"\b(?:rap|rapper|hip hop|hiphop|drill|singer|music video|car|cars|automotive|racing|football|soccer|basketball|sport|sports|athlete|gym|fitness|dance|fashion|travel|documentary|gaming|esports|anime|manga|cooking)\b")
VISUAL_REQUEST=re.compile(r"\b(?:visual|visuals|style|inspiration|inspired|framing|coverage|composition|edit|montage|study)\b")
AUDIO_ORIGIN=re.compile(r"\b(?:song|music|soundtrack|beat|audio)\s+(?:from|of|by)\b")
RULES={
    'BigBuckBunny':(
        re.compile(r"\b(?:animation|animated|cartoon|storybook|woodland animals?)\b"),
        re.compile(r"\b(?:rabbit|bunny|rabbits|woodland animals?|critters?|animal characters?)\b"),
        re.compile(r"\b(?:reaction|close up|closeup|wide|view|reveal|angle|framing)\b")),
    'ElephantsDream':(
        re.compile(r"\b(?:animation|animated|fantasy|surreal|clockwork)\b"),
        re.compile(r"\b(?:mechanical|machine|machines|machinery|industrial|clockwork|factory)\b"),
        re.compile(r"\b(?:character|characters|reaction|portrait|close up|closeup|angle|angles|contrast)\b")),
    'TearsOfSteel':(
        re.compile(r"\b(?:sci fi|science fiction|futuristic|live action|cinematic dialogue|film dialogue)\b"),
        re.compile(r"\b(?:dialogue|conversation|shot reverse shot|cybernetic|robotic|vfx)\b"),
        re.compile(r"\b(?:reaction|close up|closeup|insert|detail|shot|framing|angle|reverse shot)\b")),
}
# One literal relationship per work; choose a different observed relationship
# only for an explicitly requested detail/insert rather than conversation.
RELATIONS={'BigBuckBunny':2,'ElephantsDream':0,'TearsOfSteel':1}
def _norm(s):
    return ' '.join(re.sub(r'[^\w]+',' ',str(s or '').casefold().replace('’',"'")).split())
def _term(t):
    return re.compile(r'(?<!\w)'+re.escape(_norm(t))+r'(?!\w)')
def _require(condition,why='invalid scoped evidence'):
    if not condition:raise ValueError(why)
def _number(x):
    return type(x) in (int,float) and math.isfinite(x)
def _https(url):
    u=urlparse(url)
    return u.scheme=='https' and bool(u.hostname) and not any((u.username,u.password,u.query,u.fragment))
def _official(record,prefix):
    return (isinstance(record,dict) and isinstance(record.get('url'),str) and record['url'].startswith(prefix)
            and _https(record['url']) and type(record.get('bytes')) is int and record['bytes']>0
            and isinstance(record.get('etag'),str) and len(record['etag'])>2
            and isinstance(record.get('sha256'),str) and bool(HEX.fullmatch(record['sha256'])))

def validate(raw, known_titles=()):
    """Strictly project actual observed, coordinated relationships. No metrics."""
    _require(isinstance(raw,dict) and raw.get('schema')==1 and raw.get('audio_requests')==0
        and raw.get('model') is None and raw.get('raw_media_remaining') is False
        and raw.get('contact_sheets_remaining') is False)
    rows=raw.get('sources')
    _require(isinstance(rows,list) and len(rows)==len(IDS))
    seen=set();digests=set();out=[]
    for row in rows:
        key=row.get('key')
        _require(key in IDS and key not in seen and row.get('title')==TITLES[key]
            and row.get('advisory_only') is True and row.get('full_source_sha256') is None
            and row.get('work_group')=='Blender open movie production ecosystem; distinct authored project')
        seen.add(key)
        prefix='https://ftp.itec.aau.at/datasets/DASHDataset2014/'+key+'/10sec/'
        _require(all(isinstance(row.get(k),str) and 1<=len(row[k])<=512 for k in ('creator','rights','license'))
            and _https(row['rights']))
        duration=row.get('duration');windows=row.get('scope');segments=row.get('segments')
        _require(_number(duration) and duration>40 and isinstance(windows,list) and len(windows)==3
            and isinstance(segments,list) and len(segments)==3 and all(type(n) is int and n>0 for n in segments)
            and windows==[[(n-1)*10,n*10] for n in segments]
            and all(a[1]<=b[0] for a,b in zip(windows,windows[1:]))
            and windows[-1][1]<=duration and row['scoped_summary']['dur']==30
            and 'shot' not in row['scoped_summary'] and 'bpm' not in row['scoped_summary'])
        _require(_official(row['mpd'],prefix) and _official(row['init'],prefix)
            and row['mpd']['sha256']==row['manifest_sha256'] and row['init']['handler']=='vide'
            and row['init']['codec']=='avc1' and type(row['init']['track']) is int
            and row['init']['track']>0 and type(row['init']['timescale']) is int and row['init']['timescale']>0)
        obs=row.get('observations')
        _require(isinstance(obs,list) and len(obs)==3)
        _require(row['network']['picture_segments']==3 and 0<row['network']['bytes']<=24*1024*1024)
        actual=[]
        for o,w in zip(obs,windows):
            seg=o['segment'];tim=o.get('contact_times')
            _require(_official(seg,prefix) and seg.get('verified_picture_only_before_mdat') is True
                and seg['moof']['track']==row['init']['track'] and seg['moof']['samples']==240
                and abs(seg['moof']['decode_start']/row['init']['timescale']-w[0])<.001
                and o.get('sample_scope')==w and o['numeric']['dur']==10
                and [s['codec_type'] for s in o['ffprobe']['streams']]==['video']
                and o['ffprobe']['streams'][0]['codec_name']=='h264'
                and isinstance(tim,list) and 1<=len(tim)<=9 and all(_number(t) and w[0]<=t<w[1] for t in tim))
            actual.append(set(tim))
        assets=[row['mpd'],row['init'],*[o['segment'] for o in obs]]
        for x in assets:
            _require(x['sha256'] not in digests,'duplicated scoped content')
            digests.add(x['sha256'])
        review=row.get('manual_review')
        _require(review.get('reviewer')=='agent visual inspection of sampled stills, no model')
        relationships=review.get('observed_visual_relations')
        _require(isinstance(relationships,list) and 1<=len(relationships)<=8)
        rel=[]
        for r in relationships:
            pair=r.get('times');description=r.get('observation')
            _require(isinstance(pair,list) and len(pair)==2 and all(_number(t) for t in pair)
                and pair[0]<pair[1] and any(set(pair)<=t for t in actual)
                and isinstance(description,str) and 1<=len(description)<=180)
            rel.append({'sample_times':tuple(pair),'observed_relationship':description})
        if _norm(row['title']) not in {_norm(t) for t in known_titles}:
            out.append(dict(work_key=key,title=row['title'],credit=row['creator'],mode=MODE,cohort=GROUP,
                            sample_windows=tuple(tuple(w) for w in windows),relationships=tuple(rel),
                            observation_scope=NOTE))
    _require(seen==set(IDS))
    return out

def snapshot():
    """Local only. Fail closed on missing/malformed/checksum mismatch."""
    raw=EVIDENCE.read_bytes()
    _require(hashlib.sha256(raw).hexdigest()==EVIDENCE_SHA256,'scoped evidence checksum mismatch')
    known=json.loads(SEED.read_text(encoding='utf-8'))['records']
    return validate(json.loads(raw),[row['payload']['title'] for row in known])

def match(topic,brief,rows=None):
    """Match only narrow positive subject/scene language or explicit title.

    Unknown and negatively constrained requests abstain. No inference of
    identity, measure, ranking quality or audio; one result per shared cohort.
    """
    t=_norm(topic)[:160];b=_norm(brief)[:500];text=' '.join((t,b)).strip()
    if not text or NEG.search(text) or AUDIO_ORIGIN.search(text):return None
    if rows is None:
        try:rows=snapshot()
        except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):return None
    candidates=[]
    for row in rows:
        key=row['work_key'];title=_term(row['title'])
        explicit=bool(title.search(t) or (title.search(b) and VISUAL_REQUEST.search(b)))
        a,s,c=RULES[key]
        applicable=bool(not OTHER.search(t or b) and a.search(t or b) and s.search(text) and c.search(text))
        if not (explicit or applicable):continue
        rel=RELATIONS[key]
        if key=='TearsOfSteel' and re.search(r'\b(?:cybernetic|robotic)\b',text) and not re.search(r'\b(?:dialogue|conversation|shot reverse shot)\b',text):
            rel=4
        if rel>=len(row['relationships']):continue
        candidates.append((2 if explicit else 1,key,dict(work_key=key,title=row['title'],credit=row['credit'],mode=MODE,
            cohort=row['cohort'],relevance='explicit visual work request' if explicit else 'narrow scene/coverage advisory',
            sample_windows=row['sample_windows'],relationship=row['relationships'][rel],
            relationship_index=rel,observation_scope=NOTE)))
    if not candidates:return None
    # More than one same-rank distinct film means uncertain style reference.
    high=max(x[0] for x in candidates);best=[r for score,k,r in candidates if score==high]
    return best[0] if len(best)==1 else None

def _literal_card_text(card):
    row=card.get('temporal')
    if not isinstance(row,dict) or row.get('status')!='model advisory' or row.get('source')!=card.get('source'):
        return ''
    a=row.get('at');b=card.get('at')
    if not _number(a) or not _number(b) or abs(a-b)>.001:return ''
    if not all(isinstance(row.get(k),str) and 1<=len(row[k])<=120 for k in ('before','after')):return ''
    t=_norm(row['before']+' '+row['after'])
    return '' if not t or NEG.search(t) else t

def for_cards(advice,cards):
    """Require related literal visual evidence already present on eligible cards.

    No new source recognition or model calls. No unknown/card-only label as
    identity proof. Return only one short optional observation for the director.
    Source coordinates stay in audit data, not prompt or output timing.
    """
    if not advice or not isinstance(cards,list):return None
    key=advice.get('work_key');idx=advice.get('relationship_index')
    if key not in IDS or advice.get('mode')!=MODE or type(idx) is not int:return None
    # Match the returned projection to the immutable reviewed source again,
    # not an arbitrary caller-supplied title or relationship text.
    try:
        vetted=next((x for x in snapshot() if x['work_key']==key),None)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):return None
    if (vetted is None or not 0<=idx<len(vetted['relationships'])
            or advice.get('title')!=vetted['title'] or advice.get('cohort')!=vetted['cohort']
            or advice.get('relationship')!=vetted['relationships'][idx]
            or advice.get('sample_windows')!=vetted['sample_windows']):return None
    rows=[(c,_literal_card_text(c)) for c in cards if isinstance(c,dict) and c.get('fits')]
    rows=[(c,t) for c,t in rows if t]
    if len({c.get('n') for c,t in rows if type(c.get('n')) is int})<2:return None
    text=' '.join(t for c,t in rows)
    humans=re.compile(r'\b(?:person|people|man|woman|men|women|character|characters|face|faces|actor|actors)\b')
    def separate(a,b):
        return any(i!=j and a.search(x) and b.search(y)
                   for i,(_,x) in enumerate(rows) for j,(_,y) in enumerate(rows))
    if key=='BigBuckBunny':
        relevant=separate(re.compile(r'\b(?:rabbit|rabbits|bunny|bunnies|woodland animal)\b'),
                          re.compile(r'\b(?:rabbit|rabbits|bunny|bunnies|meadow|woodland|tree|animal)\b'))
    elif key=='ElephantsDream':
        relevant=separate(humans,re.compile(r'\b(?:machine|machines|machinery|mechanical|industrial|clockwork)\b'))
    elif idx==4:
        relevant=separate(re.compile(r'\b(?:chalkboard|blackboard)\b'),
                          re.compile(r'\b(?:cybernetic|robotic|robot|mechanical hand)\b'))
    else:
        relevant=sum(bool(humans.search(t)) for c,t in rows)>=2
    if not relevant:return None
    observation=advice['relationship'].get('observed_relationship')
    if not isinstance(observation,str) or not 1<=len(observation)<=180:return None
    return dict(title=advice['title'],observed_relationship=observation,
                scope='Three noncontiguous picture samples; optional framing/contrast inspiration only.')

def inventory(topic='',brief=''):
    """Public bundled inventory and brief match; no media or private DB access."""
    try:rows=snapshot()
    except (OSError,ValueError,TypeError,KeyError,AttributeError,OverflowError):return None
    return dict(works=len(rows),cohorts=len({r['cohort'] for r in rows}),
                brief_match=bool(match(topic,brief,rows)) if brief else None)
