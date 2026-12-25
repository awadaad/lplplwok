"""Actual installed fail-closed routing, fixed source-bound controls, no media."""
import hashlib
import json
from pathlib import Path
import tempfile
from evaluation import performance_scene_review as labels
from evaluation import performance_scene_source_contract as contracts
from evaluation import frozen_scene_trigger_precision_policy as previous
from studio import references,sports_scene,vocal_scene

ROOT=Path(__file__).resolve().parents[1]


def evaluate():
    declared=labels.load_labels();seed=(ROOT/'studio'/'reference_seed.json').read_bytes()
    if hashlib.sha256(seed).hexdigest()!=declared['seed_sha256']:raise ValueError('Exact 68 source seed changed')
    assert not vocal_scene.APPROVED_SOURCE_BINDINGS
    rows=json.loads(seed)['records'];assert len(rows)==68
    cases=[];controls=[]
    with tempfile.TemporaryDirectory() as td,references.Index(Path(td)/'refs') as idx:
        assert idx.bootstrap_seed()==68
        def retrieve(q):
            raw=idx.retrieve(q,limit=12,measured=True,scene_filter=False)
            a=[r['key'] for r in raw if previous.direct_admitted(q,r)]
            direct,withheld=idx.route_measured_scene(q,limit=12)
            b=[r['key'] for r in direct];w=[r['key'] for r in withheld]
            assert b==[r['key'] for r in idx.retrieve(q,limit=12,measured=True)]
            assert set(b).isdisjoint(w) and set(b)|set(w)=={r['key'] for r in raw}
            return a,b,w
        for c in declared['cases']:
            ids=[]
            for e in c['expected_direct']:
                p=rows[e['record']-1]['payload']
                if (p['sha256'],p['title'])!=(e['sha256'],e['title']):raise ValueError('Expected source identity changed')
                ids.append('curated:'+e['sha256'])
            q=c['brief'];a,b,w=retrieve(q)
            cases.append(dict(id=c['id'],brief=q,expected=ids,requires_rap_vocal_scene=vocal_scene.explicit_vocal_scene(q),
                               baseline=a,installed=b,withheld=w,relevant_removed=sorted(set(ids)&(set(a)-set(b)))))
        for q in declared['unchanged_generic_controls']:
            a,b,_=retrieve(q)
            controls.append(dict(brief=q,activated=vocal_scene.explicit_vocal_scene(q),unchanged=a==b,baseline=a,installed=b))
    q='rapper performing on stage'
    synthetic=[dict(id=cid,admitted=vocal_scene.direct_admitted(q,example)) for cid,example,_ in contracts.CASES]
    def metrics(mode):
        pos=[r for r in cases if r['expected']];neg=[r for r in cases if not r['expected']]
        return dict(positives=len(pos),negatives=len(neg),correct_first=sum(bool(r[mode] and r[mode][0] in r['expected']) for r in pos),
                    correct_top3=sum(bool(set(r[mode][:3])&set(r['expected'])) for r in pos),positive_abstained=sum(not r[mode] for r in pos),
                    false_admits=sum(bool(r[mode]) for r in neg),correct_slots=sum(len(set(r[mode])&set(r['expected'])) for r in cases),
                    returned_slots=sum(len(r[mode]) for r in cases))
    return dict(measured_works=68,approved_rap_vocal_visual_source_bindings=0,actual_rap_positive_sources=0,
                metrics={'baseline':metrics('baseline'),'installed':metrics('installed')},cases=cases,controls=controls,
                synthetic_unverified=synthetic)


if __name__=='__main__':print(json.dumps(evaluate(),indent=2,ensure_ascii=False))
