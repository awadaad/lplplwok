"""Frozen measured-reference intent admission evaluation, offline and media-free."""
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
from studio import reference_admission

MANIFEST=Path(__file__).with_name('intent_admission_holdout.json')
MANIFEST_SHA256='db3a7fe295db503257222e727a46cf7585eb5e74c263e451e63994b9d86e0c43'  # pragma: allowlist secret


def load_manifest():
    raw=MANIFEST.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=MANIFEST_SHA256:
        raise ValueError('Frozen admission labels changed')
    data=json.loads(raw)
    seed=ROOT/'studio'/'reference_seed.json'
    if hashlib.sha256(seed.read_bytes()).hexdigest()!=data['seed_sha256']:
        raise ValueError('Admission benchmark requires its exact frozen 49-work seed')
    titles={r['payload']['title'] for r in json.loads(seed.read_bytes())['records']}
    ids=set()
    for section in ('calibration','challenger'):
        for c in data[section]:
            if c['id'] in ids or not set(c['expected'])<=titles or not c['topic'].strip():
                raise ValueError('Invalid frozen label')
            ids.add(c['id'])
    return data


def measure(cases,rank):
    stats={k:0 for k in ('positive','negative','first','top3','positive_abstain','negative_false_accept',
                         'admitted','correct_first','slots','correct_slots','top3_slots','correct_top3_slots')}
    details=[]
    for c in cases:
        rows=rank(c)
        found=[r['title'] for r in rows]
        expected=set(c['expected'])
        first=bool(found and found[0] in expected)
        top3=bool(set(found[:3]) & expected)
        stats['admitted']+=bool(found)
        stats['correct_first']+=first
        stats['slots']+=len(found)
        stats['correct_slots']+=sum(t in expected for t in found)
        stats['top3_slots']+=len(found[:3]);stats['correct_top3_slots']+=sum(t in expected for t in found[:3])
        if expected:
            stats['positive']+=1;stats['first']+=first;stats['top3']+=top3;stats['positive_abstain']+=not found
        else:
            stats['negative']+=1;stats['negative_false_accept']+=bool(found)
        details.append(dict(id=c['id'],scope=c['scope'],topic=c['topic'],expected=c['expected'],anchors=sorted(reference_admission.anchors(c['topic'],c['brief'])),ranked=found,first=first,top3=top3))
    return {'metrics':stats,'cases':details}


def evaluate(section,lookup='full',calibration_coverage=None):
    m=load_manifest(); cases=m[section]
    query=lambda c: c['topic']+' '+c['brief'] if lookup=='full' else c['topic']+' edit'
    with tempfile.TemporaryDirectory() as td, references.Index(Path(td)/'index.db') as index:
        if index.bootstrap_seed()!=49:
            raise ValueError('Expected the exact original 49 measured works')
        baseline=measure(cases,lambda c:index.retrieve(query(c),limit=12,measured=True))
        if calibration_coverage is not None:
            if section!='calibration': raise ValueError('Do not tune on challenger')
            def proposed(c):
                required=reference_admission.anchors(c['topic'],c['brief'])
                return index.retrieve(query(c),limit=12,measured=True,
                    _admission=lambda row:reference_admission.permits(row,required,calibration_coverage),
                    _query_words=reference_admission.lookup_terms(required))
        else:
            def proposed(c):
                return index.retrieve_style(query(c),topic=c['topic'],brief=c['brief'],limit=12)
        return {'section':section,'lookup':lookup,'manifest_sha256':MANIFEST_SHA256,'baseline':baseline,
                'admission':measure(cases,proposed)}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--section',choices=['calibration','challenger'],required=True)
    ap.add_argument('--lookup',choices=['full','topic'],default='full')
    ap.add_argument('--calibration-coverage',choices=[1.,.75,.5],type=float)
    args=ap.parse_args()
    print(json.dumps(evaluate(args.section,args.lookup,args.calibration_coverage),indent=2))


if __name__=='__main__':main()
