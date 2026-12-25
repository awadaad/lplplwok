"""Offline recovery control replay. No media/model/network or owner data."""
import hashlib
import json
from pathlib import Path
import tempfile
from unittest import mock
from evaluation import frozen_scene_trigger_precision_policy as corrected_sports
from evaluation import frozen_original22_lexical as old22
from evaluation import frozen_sports_scene_policy68 as previous
from evaluation import sports_scene_admission_review as old68
from evaluation import sports_scene_transfer_review as transfer
from studio import references,sports_scene

ROOT=Path(__file__).resolve().parents[1]
LABELS=Path(__file__).with_name('scene_trigger_recovery_controls.json')
LABELS_SHA='3bf85fd808694113037d7dcb87435f5f96904b96560f82923804ae4ef50b0c66'  # pragma: allowlist secret
PREVIOUS_SHA='6c9684f6f07cdf83b4e1925b3d3c654833f146731fe7deca2b442ac1ef6e6fae'  # pragma: allowlist secret


def _evaluate():
    raw=json.loads(LABELS.read_bytes())['frozen_utf8'].encode('utf-8')
    if hashlib.sha256(raw).hexdigest()!=LABELS_SHA:raise ValueError('Frozen recovery controls changed')
    if hashlib.sha256(Path(previous.__file__).read_bytes()).hexdigest()!=PREVIOUS_SHA:raise ValueError('Frozen previous policy changed')
    declared=json.loads(raw);seed=(ROOT/'studio'/'reference_seed.json').read_bytes()
    if hashlib.sha256(seed).hexdigest()!=declared['seed_sha256']:raise ValueError('Exact 68 source seed changed')
    rows=json.loads(seed)['records'];assert len(rows)==68
    cases=[];controls={}
    with tempfile.TemporaryDirectory() as td,references.Index(Path(td)/'refs') as idx:
        assert idx.bootstrap_seed()==68
        for c in declared['cases']:
            ids=[]
            for e in c['expected_direct']:
                p=rows[e['index']-1]['payload']
                if (p['sha256'],p['title'])!=(e['sha256'],e['title']):raise ValueError('Expected source identity changed')
                ids.append('curated:'+e['sha256'])
            q=c['brief'];raw=idx.retrieve(q,limit=12,measured=True,scene_filter=False)
            a=[r['key'] for r in raw if previous.direct_admitted(q,r)]
            direct,withheld=idx.route_measured_scene(q,limit=12)
            b=[r['key'] for r in direct];w=[r['key'] for r in withheld]
            assert b==[r['key'] for r in raw if sports_scene.direct_admitted(q,r)]
            assert set(b).isdisjoint(w) and set(b)|set(w)=={r['key'] for r in raw}
            cases.append(dict(id=c['id'],brief=q,expected=ids,previous=a,corrected=b,advisory=w,
                              lost_relevant=sorted((set(a)-set(b))&set(ids))))
        for q in declared['unrelated_controls']:
            raw=idx.retrieve(q,limit=12,measured=True,scene_filter=False)
            a=[r['key'] for r in raw if previous.direct_admitted(q,r)]
            b=[r['key'] for r in idx.retrieve(q,limit=12,measured=True)]
            controls[q]=dict(previous=a,corrected=b,unchanged=a==b)
    def metrics(mode):
        pos=[r for r in cases if r['expected']];neg=[r for r in cases if not r['expected']]
        return dict(positives=len(pos),negatives=len(neg),correct_first=sum(bool(r[mode] and r[mode][0] in r['expected']) for r in pos),
                    correct_top3=sum(bool(set(r[mode][:3])&set(r['expected'])) for r in pos),positive_abstained=sum(not r[mode] for r in pos),
                    false_admits=sum(bool(r[mode]) for r in neg),correct_slots=sum(len(set(r[mode])&set(r['expected'])) for r in cases),
                    returned_slots=sum(len(r[mode]) for r in cases))
    historic_before=old68.evaluate(seed);historic_after=old68.evaluate(seed,predicate=sports_scene.direct_admitted)
    x22=old22.evaluate();y22=old22.evaluate(policy=sports_scene)
    t0=transfer.evaluate();t1=transfer.evaluate(policy=sports_scene)
    return dict(measured_works=68,labels_sha256=LABELS_SHA,classification=declared['classification'],cases=cases,unrelated_controls=controls,
        metrics={'previous':metrics('previous'),'corrected':metrics('corrected')},
        historic68={phase:{'previous':historic_before['results'][phase]['scene_gate'],'corrected':historic_after['results'][phase]['scene_gate'],
               'lost_relevant':[(a['id'],sorted((set(a['admitted'])-set(b['admitted']))&set(a['known_applicable'])))
                    for a,b in zip(historic_before['results'][phase]['cases'],historic_after['results'][phase]['cases'])
                    if (set(a['admitted'])-set(b['admitted']))&set(a['known_applicable'])]}
                for phase in ('calibration','challenger')},
        historic22={split:{'previous':x22[split]['metrics'],'corrected':y22[split]['metrics']} for split in ('calibration','held_out')},
        historic49_61={'unchanged':t0==t1,'previous':t0,'corrected':t1})



def evaluate():
    # Keep exact recovery-stage sports policy separate from later admission
    # additions. The historical 26 labels and results remain unchanged.
    with mock.patch.object(sports_scene,'direct_admitted',corrected_sports.direct_admitted):
        return _evaluate()


if __name__=='__main__':
    print(json.dumps(evaluate(),indent=2,ensure_ascii=False))
