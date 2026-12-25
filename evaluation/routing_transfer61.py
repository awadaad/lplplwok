"""Evaluate unchanged 49-work admission policy on independently locked 61-work briefs."""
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
from evaluation.frozen_routing_adapter_49 import FrozenRoutingIndex
from evaluation import frozen_reference_admission_49 as frozen_policy

MANIFEST=Path(__file__).with_name('routing_transfer61_holdout.json')
MANIFEST_SHA256='a9ef3dd11c9f884bc6034ee9a877f4f84c0cfb5826e0debe71f89131b6d9ec11'  # pragma: allowlist secret
FROZEN_POLICY_SHA256='14678ea332db087a0c1bbcfca331a74b137ff4463f5ac515a58575cb8ea47a43'  # pragma: allowlist secret
FROZEN_ADAPTER_SHA256='8abf5603f9305878f5b54302ce1beee1e9a68d7b7b5b9120f8ed6238d315fe0c'  # pragma: allowlist secret


def load_manifest():
    for name,digest in (("frozen_reference_admission_49.py",FROZEN_POLICY_SHA256),
                        ("frozen_routing_adapter_49.py",FROZEN_ADAPTER_SHA256)):
        if hashlib.sha256(MANIFEST.with_name(name).read_bytes()).hexdigest()!=digest:
            raise ValueError('Frozen routing transfer policy changed')
    raw=MANIFEST.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=MANIFEST_SHA256:
        raise ValueError('Frozen transfer labels changed')
    m=json.loads(raw);seed=ROOT/'studio'/'reference_seed.json'
    if hashlib.sha256(seed.read_bytes()).hexdigest()!=m['seed_sha256']:
        raise ValueError('Transfer benchmark requires exact 61-work seed')
    rows=json.loads(seed.read_bytes())['records'];ids={'curated:'+r['payload']['sha256'] for r in rows}
    seen=set()
    for c in m['cases']:
        if c['id'] in seen or not (set(c['expected_direct_ids'])|set(c['useful_advisory_ids']))<=ids:
            raise ValueError('Invalid frozen measured-ID label')
        seen.add(c['id'])
    return m,{'curated:'+r['payload']['sha256']:r for r in rows}


def metrics(rows):
    pos=[r for r in rows if r['expected_direct_ids']];neg=[r for r in rows if not r['expected_direct_ids']]
    no_direct=[r for r in rows if not r['matched'] and r['useful_advisory_ids']]
    return dict(positive=len(pos),negative=len(neg),first=sum(r['first'] for r in pos),
        top3=sum(r['top3'] for r in pos),positive_abstain=sum(not r['matched'] for r in pos),
        negative_false_admit=sum(bool(r['matched']) for r in neg),
        correct_slots=sum(sum(x['key'] in r['expected_direct_ids'] for x in r['matched']) for r in rows),
        slots=sum(len(r['matched']) for r in rows),
        no_direct_with_advisory_label=len(no_direct),
        no_direct_recovered_useful_topic_advisory=sum(bool({x['key'] for x in r['advisory']}&set(r['useful_advisory_ids'])) for r in no_direct),
        topic_advisory_slots=sum(len(r['advisory']) for r in rows),
        useful_topic_advisory_slots=sum(sum(x['key'] in r['useful_advisory_ids'] for x in r['advisory']) for r in rows),
        advisory_with_text_observation=sum(bool(x['has_observed_text']) for r in rows for x in r['advisory']))


def evaluate():
    m,seed=load_manifest();result={'manifest_sha256':MANIFEST_SHA256}
    fresh={key for key,row in seed.items() if row['origin']['validation_run'] in (51728394314,51732073820)}
    if len(fresh)!=12: raise ValueError('Expected exact twelve newly measured works')
    def display(entries):
        return [dict(key=e['key'],title=e['title'],new61=e['key'] in fresh,
                     has_observed_text=bool(frozen_policy.advisory_profile(e['profile']))) for e in entries]
    with tempfile.TemporaryDirectory() as td, references.Index(Path(td)/'current.db') as baseline, \
         FrozenRoutingIndex(Path(td)/'frozen.db') as proposed:
        if baseline.bootstrap_seed()!=61 or proposed.bootstrap_seed()!=61:raise ValueError('Expected exact 61 measured works')
        for variant in ('expanded_lexical','topic_lexical','strict','routed'):
            rows=[]
            for c in m['cases']:
                query=c['topic']+' '+c['brief'];advisory=[];general=[];kind='legacy lexical';reason=''
                if variant=='expanded_lexical': matched=baseline.retrieve(query,limit=12,measured=True)
                elif variant=='topic_lexical':matched=baseline.retrieve(c['topic'],limit=12,measured=True)
                elif variant=='strict':matched=proposed.retrieve_style(query,topic=c['topic'],brief=c['brief'],subject=c['subject'])
                else:
                    r=proposed.route_style(query,topic=c['topic'],brief=c['brief'],subject=c['subject'])
                    matched=r['matched'];advisory=r['advisory'];general=r['general'];kind=r['kind'];reason=r['reason']
                expect=set(c['expected_direct_ids']);keys=[e['key'] for e in matched]
                rows.append(dict(id=c['id'],scope=c['scope'],topic=c['topic'],kind=kind,reason=reason,
                    expected_direct_ids=c['expected_direct_ids'],useful_advisory_ids=c['useful_advisory_ids'],
                    matched=display(matched),advisory=display(advisory),general=display(general),
                    first=bool(keys and keys[0] in expect),top3=bool(set(keys[:3])&expect)))
            result[variant]=dict(metrics=metrics(rows),by_scope={k:metrics([r for r in rows if r['scope']==k])
                for k in sorted({r['scope'] for r in rows})},cases=rows)
    # Full numeric/visual profiles never downloaded. New works have only numeric
    # measurements; log how many actually provide textual observed evidence.
    result['new_work_count']=len(fresh)
    result['new_works_with_observed_text']=sum(bool(frozen_policy.advisory_profile(seed[k]['profile'])) for k in fresh)
    return result


if __name__=='__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(evaluate(),indent=2))
