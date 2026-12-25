"""Reproduce the exact previous 49/61 holdouts with raw vs installed scene gate.

No relabeling, no thresholds fitted, no media or network. Published old holdouts
stay on their own exact seed snapshots, not the expanded corpus. The new sports
challenger separately uses actual admitted 68 works.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from evaluation import sports_scene_admission_review as scene,genre_retrieval as g,content_enrichment61 as ce
from studio import references,sports_scene
from evaluation import frozen_sports_scene_policy68 as frozen_policy

TRANSFER=Path(__file__).with_name('routing_transfer61_holdout_frozen.json')
TRANSFER_SHA='a9ef3dd11c9f884bc6034ee9a877f4f84c0cfb5826e0debe71f89131b6d9ec11'  # pragma: allowlist secret


def compare(raw,cases,case_type,query_mode,limit, *, policy=frozen_policy):
    rows=[]
    with tempfile.TemporaryDirectory() as td,references.Index(Path(td)/'refs') as i:
        if scene.boot(i,raw)!=len(json.loads(raw)['records']):raise ValueError('Incorrect frozen seed loaded')
        for c in cases:
            q=c['brief'] if query_mode=='brief' else c['topic']+' '+c['brief'] if query_mode=='expanded' else c['topic']
            expect={'curated:'+x['sha256'] for x in c['acceptable']} if case_type=='49' else set(c['expected_direct_ids'])
            a=i.retrieve(q,limit=limit,measured=True,scene_filter=False)
            with mock.patch.object(sports_scene,'direct_admitted',policy.direct_admitted):
                b=i.retrieve(q,limit=limit,measured=True)
            if [r['key'] for r in b]!=[r['key'] for r in a if policy.direct_admitted(q,r)]:raise ValueError('Installed gate does not match frozen tested policy')
            rows.append(dict(id=c['id'],expected=sorted(expect),raw=[r['key'] for r in a],admitted=[r['key'] for r in b]))
    def m(k):
        p=[r for r in rows if r['expected']];n=[r for r in rows if not r['expected']]
        return dict(positive=len(p),negative=len(n),first=sum(bool(r[k] and r[k][0] in r['expected']) for r in p),
            top3=sum(bool(set(r[k][:3])&set(r['expected'])) for r in p),abstains=sum(not r[k] for r in p),
            false=sum(bool(r[k]) for r in n),correct_slots=sum(sum(x in r['expected'] for x in r[k]) for r in rows),slots=sum(len(r[k]) for r in rows))
    return dict(raw=m('raw'),gate=m('admitted'),removed_relevant_cases=[r['id'] for r in rows if set(r['raw'][:3])&set(r['expected']) and not set(r['admitted'][:3])&set(r['expected'])])


def evaluate(*, policy=frozen_policy):
    seed68=(ROOT/'studio'/'reference_seed.json').read_bytes()
    label49,_,_=g.frozen();text=seed68.decode();s=ce.record_spans(text);seed49=(text[:s[48][1]]+'\n  ]\n}\n').encode()
    if hashlib.sha256(seed49).hexdigest()!=label49['seed_sha256']:raise ValueError('Exact 49 seed changed')
    raw61,_,_=ce.source_data();after61,_,_=ce.build()
    transfer_raw=TRANSFER.read_bytes()
    if hashlib.sha256(transfer_raw).hexdigest()!=TRANSFER_SHA:raise ValueError('Exact frozen transfer61 holdout changed')
    transfer=json.loads(transfer_raw)
    if hashlib.sha256(raw61).hexdigest()!=transfer['seed_sha256']:raise ValueError('Exact 61 numeric seed changed')
    from evaluation import content_enrichment_comparison61 as cec
    label_enriched,_=cec.load_manifest()
    report={}
    report['frozen49_brief_limit3']=compare(seed49,label49['cases'],'49','brief',3,policy=policy)
    report['frozen61_numeric_transfer_expanded']=compare(raw61,transfer['cases'],'61','expanded',12,policy=policy)
    report['frozen61_numeric_transfer_topic']=compare(raw61,transfer['cases'],'61','topic',12,policy=policy)
    report['frozen61_enriched_transfer_expanded']=compare(after61,transfer['cases'],'61','expanded',12,policy=policy)
    report['frozen61_enriched_transfer_topic']=compare(after61,transfer['cases'],'61','topic',12,policy=policy)
    report['frozen61_enrichment_expanded']=compare(after61,label_enriched['cases'],'61','expanded',12,policy=policy)
    report['frozen61_enrichment_topic']=compare(after61,label_enriched['cases'],'61','topic',12,policy=policy)
    with tempfile.TemporaryDirectory() as td,references.Index(Path(td)/'refs') as i:
        scene.boot(i,seed68)
        raw=i.retrieve('football penalty',measured=True,scene_filter=False)
        with mock.patch.object(sports_scene,'direct_admitted',policy.direct_admitted):
            direct,withheld=i.route_measured_scene('football penalty')
            gated=i.retrieve('football penalty',measured=True)
        if [r['key'] for r in direct]!=[r['key'] for r in gated]:raise ValueError('Direct scene route mismatch')
        report['football_penalty_68']={'raw':[x['title'] for x in raw],'scene_gate':[x['title'] for x in direct]}
    return report


if __name__=='__main__':
    argparse.ArgumentParser(description=__doc__).parse_args();print(json.dumps(evaluate(),indent=2))
