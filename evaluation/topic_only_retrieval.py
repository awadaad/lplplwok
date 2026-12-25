"""Independent frozen topic-only versus expanded lexical reference test."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))
from studio import references
MANIFEST=Path(__file__).with_name('topic_only_holdout.json')
MANIFEST_SHA256='8c4d4db8c8ab09d43d5b5204d789d350851fad239c2bc8c5987c29e9767688bf'  # pragma: allowlist secret


def load_manifest():
    raw=MANIFEST.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=MANIFEST_SHA256:
        raise ValueError('Frozen topic-only labels changed')
    m=json.loads(raw);seed=ROOT/'studio'/'reference_seed.json'
    if hashlib.sha256(seed.read_bytes()).hexdigest()!=m['seed_sha256']:
        raise ValueError('Topic-only benchmark needs the exact 49-work seed')
    titles={r['payload']['title'] for r in json.loads(seed.read_bytes())['records']}
    ids=set()
    for c in m['cases']:
        if c['id'] in ids or not set(c['expected'])<=titles or not c['topic'].strip():
            raise ValueError('Invalid frozen label')
        ids.add(c['id'])
    return m


def lookup(c, mode):
    # Mirror find_inspiration's normal lookup inputs for expanded. For the
    # same parsed topic, narrow only the measured query; no metadata fetch.
    if mode=='expanded':
        return ' '.join(x for x in (c['topic'],c['topic']+' edit',c['track_metadata'],c['style_expansion']+' edit') if x)
    if mode=='topic':
        return c['topic']+' edit'
    if mode=='full_brief':
        return c['topic']+' '+c['brief']
    raise ValueError('Unknown lookup mode')


def score(rows):
    pos=[r for r in rows if r['expected']];neg=[r for r in rows if not r['expected']]
    return dict(positive=len(pos),negative=len(neg),first=sum(r['first'] for r in pos),
        top3=sum(r['top3'] for r in pos),positive_abstain=sum(not r['ranked'] for r in pos),
        negative_false_accept=sum(bool(r['ranked']) for r in neg),admitted=sum(bool(r['ranked']) for r in rows),
        correct_slots=sum(sum(t in r['expected'] for t in r['ranked']) for r in rows),
        slots=sum(len(r['ranked']) for r in rows),
        correct_top3_slots=sum(sum(t in r['expected'] for t in r['ranked'][:3]) for r in rows),
        top3_slots=sum(len(r['ranked'][:3]) for r in rows))


def evaluate():
    cases=load_manifest()['cases']; result=dict(manifest_sha256=MANIFEST_SHA256)
    with tempfile.TemporaryDirectory() as td,references.Index(Path(td)/'index.db') as idx:
        if idx.bootstrap_seed()!=49:
            raise ValueError('Expected exact 49 measured works')
        for mode in ('expanded','topic','full_brief'):
            rows=[]
            for c in cases:
                ranked=[r['title'] for r in idx.retrieve(lookup(c,mode),limit=12,measured=True)]
                rows.append(dict(id=c['id'],scope=c['scope'],topic=c['topic'],expected=c['expected'],ranked=ranked,
                    first=bool(ranked and ranked[0] in c['expected']),top3=bool(set(ranked[:3])&set(c['expected']))))
            result[mode]=dict(metrics=score(rows),by_scope={k:score([r for r in rows if r['scope']==k])
                for k in sorted({r['scope'] for r in rows})},cases=rows)
    return result


if __name__=='__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(evaluate(),indent=2))
