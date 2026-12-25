"""Matched before/after comparison of actual content-only enrichment.

New preregistered labels and frozen policy. No runtime policy tuning and no
media/model access. Evaluator compares an unchanged old numeric seed to the
candidate enriched seed, both containing exactly the same 61 measured IDs.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))
from studio import references
from evaluation import content_enrichment61 as enrichment
from evaluation.frozen_routing_adapter_49 import FrozenRoutingIndex
from evaluation import frozen_reference_admission_49 as policy

MANIFEST=Path(__file__).with_name('content_enrichment61_holdout.json')
MANIFEST_SHA='6d2f5b4b237a0beaad1ba11a3a9bf553350d75b152411639dcdb22a6f958e607'  # pragma: allowlist secret


def load_manifest():
    raw=MANIFEST.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=MANIFEST_SHA:raise ValueError('Frozen comparison labels changed')
    manifest=json.loads(raw);before,old,_=enrichment.source_data()
    for key,path in [('frozen_policy_sha256','frozen_reference_admission_49.py'),('frozen_adapter_sha256','frozen_routing_adapter_49.py')]:
        if hashlib.sha256(MANIFEST.with_name(path).read_bytes()).hexdigest()!=manifest[key]:
            raise ValueError('Frozen policy changed')
    if hashlib.sha256(before).hexdigest()!=manifest['numeric_seed_sha256']:raise ValueError('Frozen before seed changed')
    expected={'curated:'+r['payload']['sha256'] for r in old['records']};seen=set()
    for c in manifest['cases']:
        if c['id'] in seen or not (set(c['expected_direct_ids'])|set(c['useful_advisory_ids']))<=expected:
            raise ValueError('Invalid measured-ID label')
        seen.add(c['id'])
    return manifest,before


def boot(index,raw):
    with mock.patch.object(Path,'read_bytes',return_value=raw), \
         mock.patch.object(references,'BUNDLED_REFERENCE_SHA256',hashlib.sha256(raw).hexdigest()):
        return index.bootstrap_seed()


def metrics(rows):
    pos=[r for r in rows if r['expected_direct_ids']];neg=[r for r in rows if not r['expected_direct_ids']]
    no_direct=[r for r in rows if not r['matched'] and r['useful_advisory_ids']]
    return dict(positive=len(pos),negative=len(neg),first=sum(r['first'] for r in pos),top3=sum(r['top3'] for r in pos),
        positive_abstain=sum(not r['matched'] for r in pos),negative_false_admit=sum(bool(r['matched']) for r in neg),
        correct_slots=sum(sum(x['key'] in r['expected_direct_ids'] for x in r['matched']) for r in rows),slots=sum(len(r['matched']) for r in rows),
        no_direct_with_advisory_label=len(no_direct),no_direct_recovered_useful_topic_advisory=sum(bool({x['key'] for x in r['advisory']}&set(r['useful_advisory_ids'])) for r in no_direct),
        topic_advisory_slots=sum(len(r['advisory']) for r in rows),useful_topic_advisory_slots=sum(sum(x['key'] in r['useful_advisory_ids'] for x in r['advisory']) for r in rows),
        advisory_with_text_observation=sum(bool(x['has_observed_text']) for r in rows for x in r['advisory']))


def evaluate():
    manifest,before=load_manifest();after,accepted,rejected=enrichment.build()
    # Keep the original frozen 61-record evaluation independent of future
    # append-only corpus expansions. Verify the exact raw record prefix.
    current=(ROOT/'studio'/'reference_seed.json').read_text(encoding='utf-8');frozen=after.decode('utf-8')
    orig=enrichment.record_spans(frozen);actual=enrichment.record_spans(current)
    if len(orig)!=61 or len(actual)<61 or any(frozen[a:b]!=current[c:d] for (a,b),(c,d) in zip(orig,actual)):
        raise ValueError('Candidate seed prefix not validated against actual log evidence')
    output={'manifest_sha256':MANIFEST_SHA,'actual_new_content_observations':len(accepted),'abstained_observations':rejected,'same_measured_work_count':61}
    display=lambda entries:[dict(key=e['key'],title=e['title'],has_observed_text=bool(policy.advisory_profile(e['profile']))) for e in entries]
    for state,raw in [('before',before),('after',after)]:
        output[state]={}
        with tempfile.TemporaryDirectory() as td,references.Index(Path(td)/'baseline.db') as baseline,FrozenRoutingIndex(Path(td)/'routing.db') as routed:
            if boot(baseline,raw)!=61 or boot(routed,raw)!=61:raise ValueError('Expected same exact 61-work corpus')
            for variant in ('expanded_lexical','topic_lexical','strict','routed'):
                rows=[]
                for c in manifest['cases']:
                    query=c['topic']+' '+c['brief'];advisory=[];kind='legacy lexical';reason=''
                    if variant=='expanded_lexical':matched=baseline.retrieve(query,limit=12,measured=True,scene_filter=False)
                    elif variant=='topic_lexical':matched=baseline.retrieve(c['topic'],limit=12,measured=True,scene_filter=False)
                    elif variant=='strict':matched=routed.retrieve_style(query,topic=c['topic'],brief=c['brief'],subject=c['subject'])
                    else:
                        result=routed.route_style(query,topic=c['topic'],brief=c['brief'],subject=c['subject'])
                        matched=result['matched'];advisory=result['advisory'];kind=result['kind'];reason=result['reason']
                    keys=[e['key'] for e in matched];expect=set(c['expected_direct_ids'])
                    rows.append(dict(id=c['id'],scope=c['scope'],topic=c['topic'],kind=kind,reason=reason,
                        expected_direct_ids=c['expected_direct_ids'],useful_advisory_ids=c['useful_advisory_ids'],
                        matched=display(matched),advisory=display(advisory),first=bool(keys and keys[0] in expect),top3=bool(set(keys[:3])&expect)))
                output[state][variant]=dict(metrics=metrics(rows),cases=rows)
    return output


if __name__=='__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(evaluate(),indent=2))
