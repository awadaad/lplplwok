"""Review-only explicit rap vocal scene routing against existing measured evidence.

No genre/identity inference from a silent still, no music retrieval. Existing
sports gate is unchanged. Current source catalogue contains no observed rap
vocal performance; synthetic owner/source examples exercise future acceptance
but cannot establish positive recall. No production selector changes here.
"""
import hashlib
import json
from pathlib import Path
import re
import tempfile
from studio import references,sports_scene

ROOT=Path(__file__).resolve().parents[1]
LABELS=Path(__file__).with_name('performance_scene_holdout.json')
LABELS_SHA='a219189d2d15468b11ec00409a782060402bd9c27a3a9d5774c4ca53eb7443f1'  # pragma: allowlist secret

# A rapper/genre alone may name soundtrack/style. Require an explicit positive
# role and performance action or genre vocal-performance phrase, plus visual
# context. Do not equate hip-hop choreography with rap vocals.
ROLE=r'(?:rappers?|rap artists?|hip[ -]hop (?:artists?|emcees?))'
ACTION=r'(?:perform(?:ance|ing|s|ed)?|rapping|recording vocals|delivering verses|freestyl(?:e|ing)|on[ -]stage|on (?:a |the )?stage|with (?:a |the )?microphone|at (?:a |the )?microphone|at (?:a |the )?mic)'
ROLE_ACTION=re.compile(r'\b'+ROLE+r'\s+'+ACTION+r'\b',re.I)
GENRE_SCENE=re.compile(r'\b(?:rap (?:concert|performance|battle|freestyle|cypher|vocal performance|artist performance)|hip[ -]hop vocal performance)\b',re.I)
VISUAL=re.compile(r'\b(?:visuals?|footage|shot(?:s)?|close[ -]?up(?:s)?|camera(?:s)?|angles?|crowd|audience|stage|onstage|microphones?|mics?|recording booths?|concert hall|studio|portrait|performers?|cypher)\b',re.I)
AUDIO_PREFIX=re.compile(r'\b(?:audio from|soundtrack from|song from|track from|music from|set to|cut to|soundtrack by|backing track by)\s+(?:a |the )?$',re.I)
AUDIO_SUFFIX=re.compile(r'^\s*(?:audio|soundtrack|song|track|lyrics|recording\s+(?:as|for)\s+(?:background|backing))\b',re.I)
PERSON=re.compile(r'\b(?:person|people|man|woman|men|women|performers?|artists?|vocalists?|rappers?|emcees?|musicians?|singers?)\b',re.I)
OBSERVED_CONTEXT=re.compile(r'\b(?:microphones?|mics?|stage|onstage|concert|recording booths?|rapping|freestyle|cypher|perform(?:ance|ing))\b',re.I)


def explicit_vocal_scene(query):
    q=sports_scene.positive_request(str(query))
    for pattern in (ROLE_ACTION,GENRE_SCENE):
        if pattern is GENRE_SCENE and not VISUAL.search(q):continue
        for m in pattern.finditer(q):
            # One locally scoped soundtrack phrase doesn't silence a distinct
            # positive visual request elsewhere in the brief.
            if AUDIO_PREFIX.search(q[max(0,m.start()-64):m.start()]):continue
            if AUDIO_SUFFIX.match(q[m.end():m.end()+64]):continue
            return True
    return False


def source_eligible(row):
    """Creator genre assertion + actual sampled visible performer context.

    The exact source attribution suggests genre/applicability; silent imagery
    does not establish vocal content or person identity. An explicit local
    owner label is an owner assertion, never a visually verified fact.
    """
    if not isinstance(row,dict):return False
    mode=row.get('mode')
    if mode not in references.MEASURED_MODES or not isinstance(row.get('profile'),dict):return False
    tags=row.get('tags')
    if not isinstance(tags,list):return False
    label=' '.join([str(row.get('title','')),*[x for x in tags if isinstance(x,str)]])
    if mode=='local-authorized':
        aliases=row.get('aliases')
        if isinstance(aliases,list):label+=' '+' '.join(x for x in aliases if isinstance(x,str))
        if ROLE_ACTION.search(label) or GENRE_SCENE.search(label):return True
    if not (ROLE_ACTION.search(label) or GENRE_SCENE.search(label)):return False
    ai=row['profile'].get('ai')
    if not isinstance(ai,dict) or references.valid_sample_times(ai.get('sample_times')) is None:return False
    content=ai.get('content')
    return isinstance(content,str) and bool(PERSON.search(content) and OBSERVED_CONTEXT.search(content))


def direct_admitted(query,row):
    return sports_scene.direct_admitted(query,row) and (not explicit_vocal_scene(query) or source_eligible(row))


def load_labels():
    # Current prereg artifact may be held in an exact UTF-8 envelope for the
    # package's public digest provenance annotation; decoded bytes stay fixed.
    raw=LABELS.read_bytes()
    obj=json.loads(raw)
    if 'frozen_utf8' in obj:raw=obj['frozen_utf8'].encode('utf-8')
    if hashlib.sha256(raw).hexdigest()!=LABELS_SHA:raise ValueError('Preregistered metadata labels changed')
    return json.loads(raw)


def evaluate():
    labels=load_labels()
    seed=(ROOT/'studio'/'reference_seed.json').read_bytes()
    if hashlib.sha256(seed).hexdigest()!=labels['seed_sha256']:raise ValueError('Exact 68 source seed changed')
    rows=json.loads(seed)['records'];assert len(rows)==68
    report=[];controls=[]
    with tempfile.TemporaryDirectory() as td,references.Index(Path(td)/'refs') as idx:
        assert idx.bootstrap_seed()==68
        def retrieve(q):
            raw=idx.retrieve(q,limit=12,measured=True,scene_filter=False)
            a=idx.retrieve(q,limit=12,measured=True)
            assert [r['key'] for r in a]==[r['key'] for r in raw if sports_scene.direct_admitted(q,r)]
            b=[r for r in raw if direct_admitted(q,r)]
            return [r['key'] for r in a],[r['key'] for r in b]
        for c in labels['cases']:
            ids=[]
            for e in c['expected_direct']:
                p=rows[e['record']-1]['payload']
                if (p['sha256'],p['title'])!=(e['sha256'],e['title']):raise ValueError('Expected source identity changed')
                ids.append('curated:'+e['sha256'])
            q=c['brief'];a,b=retrieve(q)
            report.append(dict(id=c['id'],brief=q,expected=ids,requires_rap_vocal_scene=explicit_vocal_scene(q),
                               baseline=a,candidate=b,withheld=sorted(set(a)-set(b)),
                               relevant_removed=sorted(set(ids)&(set(a)-set(b)))))
        for q in labels['unchanged_generic_controls']:
            a,b=retrieve(q);controls.append(dict(brief=q,activated=explicit_vocal_scene(q),unchanged=a==b,baseline=a,candidate=b))
    def metrics(mode):
        pos=[r for r in report if r['expected']];neg=[r for r in report if not r['expected']]
        return dict(positives=len(pos),negatives=len(neg),correct_first=sum(bool(r[mode] and r[mode][0] in r['expected']) for r in pos),
                    correct_top3=sum(bool(set(r[mode][:3])&set(r['expected'])) for r in pos),positive_abstained=sum(not r[mode] for r in pos),
                    false_admits=sum(bool(r[mode]) for r in neg),correct_slots=sum(len(set(r[mode])&set(r['expected'])) for r in report),
                    returned_slots=sum(len(r[mode]) for r in report))
    return dict(measured_works=68,actual_rap_positive_sources=0,labels_sha256=LABELS_SHA,classification=labels['classification'],
                metrics={'baseline':metrics('baseline'),'candidate':metrics('candidate')},cases=report,controls=controls)


if __name__=='__main__':
    print(json.dumps(evaluate(),indent=2,ensure_ascii=False))
