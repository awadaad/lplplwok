"""Frozen independent quantitative-vote versus advisory-routing assessment."""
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
MANIFEST=Path(__file__).with_name('evidence_routing_holdout.json')
MANIFEST_SHA256='20ec78612ae694015222038f7ed264a1efc967a12ca7210d127e289af38d26ae'  # pragma: allowlist secret


def load_manifest():
    raw=MANIFEST.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=MANIFEST_SHA256:
        raise ValueError('Frozen routing manifest changed')
    m=json.loads(raw);seed=ROOT/'studio'/'reference_seed.json'
    if hashlib.sha256(seed.read_bytes()).hexdigest()!=m['seed_sha256']:
        raise ValueError('Routing benchmark requires exact 49-work seed')
    titles={r['payload']['title'] for r in json.loads(seed.read_bytes())['records']}
    ids=set()
    for c in m['cases']:
        if c['id'] in ids or not (set(c['expected_direct'])|set(c['useful_advisory']))<=titles:
            raise ValueError('Invalid frozen label')
        ids.add(c['id'])
    return m


def direct_metrics(rows):
    pos=[r for r in rows if r['expected_direct']];neg=[r for r in rows if not r['expected_direct']]
    return dict(positive=len(pos),negative=len(neg),first=sum(r['first'] for r in pos),
        top3=sum(r['top3'] for r in pos),positive_abstain=sum(not r['matched'] for r in pos),
        negative_false_admit=sum(bool(r['matched']) for r in neg),
        correct_slots=sum(sum(t in r['expected_direct'] for t in r['matched']) for r in rows),
        slots=sum(len(r['matched']) for r in rows))


def evaluate():
    cases=load_manifest()['cases'];out=dict(manifest_sha256=MANIFEST_SHA256)
    with tempfile.TemporaryDirectory() as td,references.Index(Path(td)/'index.db') as idx:
        if idx.bootstrap_seed()!=49: raise ValueError('Expected original measured seed')
        for variant in ('expanded_lexical','topic_lexical','strict','routed'):
            rows=[]
            for c in cases:
                query=c['topic']+' '+c['brief'];advisory=[];general=[];kind='legacy lexical';reason=''
                if variant=='expanded_lexical': matched=idx.retrieve(query,limit=12,measured=True)
                elif variant=='topic_lexical':matched=idx.retrieve(c['topic'],limit=12,measured=True)
                elif variant=='strict':matched=idx.retrieve_style(query,topic=c['topic'],brief=c['brief'],subject=c['subject'])
                else:
                    r=idx.route_style(query,topic=c['topic'],brief=c['brief'],subject=c['subject'])
                    matched=r['matched'];advisory=r['advisory'];general=r['general'];kind=r['kind'];reason=r['reason']
                names=lambda entries:[e['title'] for e in entries]
                m,a,g=map(names,(matched,advisory,general));expected=set(c['expected_direct'])
                rows.append(dict(id=c['id'],scope=c['scope'],topic=c['topic'],kind=kind,reason=reason,
                    expected_direct=c['expected_direct'],useful_advisory=c['useful_advisory'],matched=m,
                    advisory=a,general=g,first=bool(m and m[0] in expected),top3=bool(set(m[:3])&expected)))
            direct=direct_metrics(rows)
            no_direct=[r for r in rows if not r['matched'] and r['useful_advisory']]
            direct['no_direct_with_useful_advisory_label']=len(no_direct)
            direct['no_direct_recovered_useful_topic_advisory']=sum(bool(set(r['advisory'])&set(r['useful_advisory'])) for r in no_direct)
            direct['no_direct_recovered_labeled_advice_including_generic']=sum(bool(set(r['advisory']+r['general'])&set(r['useful_advisory'])) for r in no_direct)
            direct['topic_advice_slots']=sum(len(r['advisory']) for r in rows)
            direct['useful_topic_advice_slots']=sum(sum(t in r['useful_advisory'] for t in r['advisory']) for r in rows)
            out[variant]=dict(metrics=direct,cases=rows)
    return out


if __name__=='__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(evaluate(),indent=2))
