"""Review-only explicit sports scene evidence gate; not the production selector.

The original lexical ranking remains intact. A source related only by sport,
not the explicitly requested scene, cannot become a direct quantitative prior
in this challenger. Its genuine observations can remain labeled advisory.
This code is deliberately narrow; it is not person recognition or a universal
semantic retrieval method. No model or media access.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from studio import references

LABELS=Path(__file__).with_name('sports_scene_holdout_new.json')
LABELS_SHA='64696da1b64ae6e5ff10c9b35894d66a5338bbc0154e693a9a1380997e0fe247'  # pragma: allowlist secret
# Archive the exact original 68-work evaluated policy for historical controls.
from evaluation.frozen_sports_scene_policy68 import admitted, positive_request, present, SCENES


def labels():
    raw=LABELS.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=LABELS_SHA:raise ValueError('Preregistered independent labels changed')
    return json.loads(raw)


def boot(index,raw):
    with mock.patch.object(Path,'read_bytes',return_value=raw), \
         mock.patch.object(references,'BUNDLED_REFERENCE_SHA256',hashlib.sha256(raw).hexdigest()):
        return index.bootstrap_seed()


def evaluate(raw, *, predicate=admitted):
    declared=labels();records=json.loads(raw)['records'];sources={r['origin'].get('source_sha1'):r['payload']['sha256'] for r in records}
    resolved={k:('curated:'+sources[v] if v in sources else None) for k,v in declared['sources'].items() if k!='_hash_note'}
    report={'measured_works':len(records),'manifest_sha256':LABELS_SHA,'resolved_sources':resolved,'review_only':True,'results':{}}
    with tempfile.TemporaryDirectory() as td,references.Index(Path(td)/'refs') as idx:
        if boot(idx,raw)!=len(records):raise ValueError('Exact candidate seed bootstrap failed')
        for phase in ('calibration','challenger'):
            results=[]
            for case in declared[phase]:
                allowed={resolved.get(k) for k in case['acceptable_source_keys']}-{None}
                advisory={resolved.get(k) for k in case['advisory_source_keys']}-{None}
                raw_rows=idx.retrieve(case['brief'],limit=12,measured=True,scene_filter=False)
                direct=[r for r in raw_rows if predicate(case['brief'],r)]
                withheld=[r for r in raw_rows if not predicate(case['brief'],r)]
                # A withheld reference is not asserted to be relevant; only an
                # independently labeled advisory match gets advisory credit.
                a=[r['key'] for r in raw_rows];b=[r['key'] for r in direct];w=[r['key'] for r in withheld]
                results.append(dict(id=case['id'],scene=case['scene'],brief=case['brief'],known_applicable=sorted(allowed),
                    known_advisory=sorted(advisory),raw=a,admitted=b,withheld_advisory=w,
                    needed_scenes=sorted(present(positive_request(case['brief']),SCENES))))
            def metrics(key):
                pos=[r for r in results if r['known_applicable']];neg=[r for r in results if not r['known_applicable']]
                return dict(positives=len(pos),negatives=len(neg),correct_first=sum(bool(r[key] and r[key][0] in r['known_applicable']) for r in pos),
                    correct_top3=sum(bool(set(r[key][:3])&set(r['known_applicable'])) for r in pos),
                    positive_abstained=sum(not r[key] for r in pos),false_admits=sum(bool(r[key]) for r in neg),
                    correct_slots=sum(sum(x in r['known_applicable'] for x in r[key]) for r in results),returned_slots=sum(len(r[key]) for r in results))
            report['results'][phase]=dict(raw=metrics('raw'),scene_gate=metrics('admitted'),
                  useful_advisory_cases=sum(bool(set(r['withheld_advisory'])&set(r['known_advisory'])) for r in results),cases=results)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('seed',nargs='?',type=Path,default=ROOT/'studio'/'reference_seed.json');a=p.parse_args()
    print(json.dumps(evaluate(a.seed.read_bytes()),indent=2))
