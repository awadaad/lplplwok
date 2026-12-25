"""Frozen 49-work genre/scene retrieval holdout, metadata only, no tuning.

Does not use or alter the original 22-work MiniLM evaluation. The only retrieval
method evaluated is the normal measured, diverse editor Index.retrieve path.
"""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
MANIFEST=Path(__file__).with_name('genre_retrieval_holdout.json')
FROZEN_MANIFEST_SHA256='22d30b61b9c99a28c7a3dc5b7deff4b8a821fd1c424b0d7d33934db7cabfba65'  # pragma: allowlist secret
ORIGINAL_SEMANTIC_SHA256='9c8e5b57802424ed832a297ed52a0826077eb2d8d63d6bb51557fa4c7209b30e'  # pragma: allowlist secret


def require(ok,message):
    if not ok: raise ValueError(message)


def frozen():
    raw=MANIFEST.read_bytes()
    require(sha256(raw).hexdigest()==FROZEN_MANIFEST_SHA256,'Frozen genre labels changed; preregister a new holdout instead')
    label=json.loads(raw)
    seed_raw=(ROOT/'studio'/'reference_seed.json').read_bytes()
    # The bundle expands append-only. Check the original exact 49-record
    # bytes, reconstructed only by locating the 49th JSON record boundary.
    # This never relabels or admits new works into the old holdout.
    if sha256(seed_raw).hexdigest()!=label['seed_sha256']:
        full=seed_raw.decode('utf-8');start=full.index('"records": [')+len('"records": [')
        decoder=json.JSONDecoder()
        for i in range(label['source_count']):
            while start<len(full) and full[start] in ' \t\n\r,': start+=1
            _,start=decoder.raw_decode(full,start)
        seed_raw=(full[:start]+'\n  ]\n}\n').encode('utf-8')
    require(sha256(seed_raw).hexdigest()==label['seed_sha256'],'Frozen 49-work prefix changed; preregister a new holdout instead')
    require(sha256((ROOT/'evaluation'/'semantic_retrieval.py').read_bytes()).hexdigest()==ORIGINAL_SEMANTIC_SHA256,
            'Independent original22 semantic benchmark changed')
    seed=json.loads(seed_raw)
    require(seed.get('schema')==2 and label.get('schema')==1,'Unsupported benchmark/corpus schema')
    records=seed['records'];require(len(records)==label['source_count']==49,'Expected exact 49 works')
    by_id={r['payload']['sha256']:r['payload'] for r in records}
    require(len(by_id)==len({p['title'] for p in by_id.values()})==49,'Duplicate work ID or title')
    overrides=label['benchmark_only_group_overrides'];require(set(overrides)<=set(p['title'] for p in by_id.values()),'Unknown family override')
    groups={h:p.get('source_group') or overrides.get(p['title']) or 'work:'+h for h,p in by_id.items()}
    cases=label['cases'];require(len(cases)==len({r['id'] for r in cases})==40,'Expected 40 unique cases')
    require(len({x['brief'].casefold() for x in cases})==40,'Duplicate brief')
    for c in cases:
        require(isinstance(c['brief'],str) and c['brief'].strip() and c['annotation'],'Missing brief or rationale')
        expected=[x['sha256'] for x in c['acceptable']]
        require(len(expected)==len(set(expected)),'Duplicate expected work')
        require(all(h in by_id for h in expected),'Expected work missing from exact corpus')
        require(all(by_id[x['sha256']]['title']==x['title'] for x in c['acceptable']),'Expected work title changed')
        require(bool(expected)==(c['scope'] in ('style','scene')),'Scene/style positives and explicit negatives must remain distinct')
        require(not any(c['brief'].strip().casefold()==x['title'].strip().casefold() for x in c['acceptable']),'Exact title-copy shortcut')
    require(sum(bool(r['acceptable']) for r in cases)==28,'Expected 28 positives and 12 negatives')
    return label,by_id,groups


def case_result(case,returned,groups):
    """Strict work relevance; separate relaxed family coverage, not identity proof."""
    expected={x['sha256'] for x in case['acceptable']}
    expected_groups={groups[h] for h in expected}
    ids=[r['sha256'] for r in returned]
    require(len(ids)<=3 and len(set(ids))==len(ids),'Unexpected retrieval ranks')
    r_groups=[groups[h] for h in ids]
    relevant=set(ids)&expected
    hit_groups={groups[h] for h in relevant}
    return dict(id=case['id'],genre=case['genre'],scope=case['scope'],brief=case['brief'],
                annotation=case['annotation'],expected=case['acceptable'],
                expected_groups=sorted(expected_groups),ranked=returned,
                returned_groups=r_groups,strict_hit_groups=sorted(hit_groups),
                relaxed_hit_groups=sorted(set(r_groups)&expected_groups),
                positive=bool(expected),admitted=bool(ids),
                first_correct=bool(ids and ids[0] in expected),
                hit3=bool(relevant),
                group_first_correct=bool(r_groups and r_groups[0] in expected_groups),
                group_hit3=bool(set(r_groups)&expected_groups),
                returned_count=len(ids),relevant_returned=len(relevant),
                duplicate_group_slots=len(r_groups)-len(set(r_groups)))


def ratio(a,b):return a/b if b else None


def summarize(rows):
    p=[r for r in rows if r['positive']];n=[r for r in rows if not r['positive']]
    admitted=sum(r['admitted'] for r in rows)
    first=sum(r['first_correct'] for r in rows)
    hit3=sum(r['hit3'] for r in rows)
    positive_wrong_first=sum(r['admitted'] and not r['first_correct'] for r in p)
    negative_false=sum(r['admitted'] for r in n)
    returned=sum(r['returned_count'] for r in rows);relevant=sum(r['relevant_returned'] for r in rows)
    return dict(cases=len(rows),positives=len(p),negatives=len(n),admitted=admitted,
                correct_first=first,wrong_first=positive_wrong_first+negative_false,
                positive_wrong_first=positive_wrong_first,positive_abstained=sum(not r['admitted'] for r in p),
                negative_false_accept=negative_false,negative_abstained=len(n)-negative_false,
                abstained=len(rows)-admitted,hit3=hit3,
                group_correct_first=sum(r['group_first_correct'] for r in rows),
                group_hit3=sum(r['group_hit3'] for r in rows),
                positive_top1_recall=ratio(first,len(p)),positive_top3_recall=ratio(hit3,len(p)),
                admitted_top1_precision=ratio(first,admitted),negative_false_accept_rate=ratio(negative_false,len(n)),
                returned_slots=returned,relevant_slots=relevant,extraneous_slots=returned-relevant,
                returned_precision=ratio(relevant,returned),duplicate_independent_group_slots=sum(r['duplicate_group_slots'] for r in rows))


def independent_groups(rows):
    """A repeated event/creator family supplies one evidence group, not multiple votes."""
    by=defaultdict(list)
    for r in rows:
        for group in r['expected_groups']:
            by[group].append((group in r['strict_hit_groups'],group in r['relaxed_hit_groups']))
    details={k:dict(cases=len(v),strict_hits=sum(h for h,_ in v),relaxed_hits=sum(h for _,h in v)) for k,v in sorted(by.items())}
    return dict(expected_groups=len(by),strict_retrieved_groups=sum(any(h for h,_ in v) for v in by.values()),
                relaxed_retrieved_groups=sum(any(h for _,h in v) for v in by.values()),
                macro_group_strict_recall=statistics.mean(sum(h for h,_ in v)/len(v) for v in by.values()) if by else None,
                macro_group_relaxed_recall=statistics.mean(sum(h for _,h in v)/len(v) for v in by.values()) if by else None,
                by_expected_group=details)


def evaluate():
    # Seed is measured evidence data, not media. A fresh private temporary
    # index prevents owner library contamination and changes no editor state.
    sys.path.insert(0,str(ROOT))
    from studio.references import Index
    label,by_id,groups=frozen()
    rows=[];times=[]
    with tempfile.TemporaryDirectory(prefix='genre-reference-holdout-') as tmp, Index(Path(tmp)/'index.sqlite3') as index:
        require(index.bootstrap_seed()>=49,'Exact corpus bootstrap failed')
        # Fresh temporary database only; isolate the exact original works.
        keys=['curated:'+h for h in by_id]
        with index.db:
            marks=','.join('?' for _ in keys)
            index.db.execute(f'DELETE FROM terms WHERE key NOT IN ({marks})',keys)
            index.db.execute(f'DELETE FROM refs WHERE key NOT IN ({marks})',keys)
        require(index.stats()['measured']==49,'Unexpected measured work count')
        for case in label['cases']:
            begin=time.perf_counter()
            ranked=index.retrieve(case['brief'],limit=3,measured=True)
            times.append((time.perf_counter()-begin)*1000)
            returned=[]
            for rank,row in enumerate(ranked,1):
                h=row['key'].removeprefix('curated:')
                require(h in by_id and row['mode']=='curated-visual-only' and row['title']==by_id[h]['title'],'Unrecognized retrieval evidence')
                returned.append(dict(rank=rank,sha256=h,title=row['title'],source_group=groups[h],relevance=row['relevance']))
            rows.append(case_result(case,returned,groups))
    return dict(schema=1,source_commit=label['source_commit'],seed_sha256=label['seed_sha256'],frozen_manifest_sha256=FROZEN_MANIFEST_SHA256,
                note='Metadata-grounded visual relevance; not actual image review, identity verification, taste, popularity or human preference. Generic fallback inspiration is excluded from admissions.',
                measured_works=len(by_id),independent_corpus_groups=len(set(groups.values())),
                metrics=summarize(rows),independence=independent_groups(rows),
                by_genre={genre:summarize([r for r in rows if r['genre']==genre]) for genre in sorted({r['genre'] for r in rows})},
                by_scope={scope:summarize([r for r in rows if r['scope']==scope]) for scope in sorted({r['scope'] for r in rows})},
                median_query_ms=statistics.median(times),max_query_ms=max(times),cases=rows)


def main():
    # Intentional offline test: no model/runtime installation, subprocess,
    # media, provider requests, owner folders or API calls.
    def offline(event,args):
        if event.startswith('socket.') or event=='subprocess.Popen':
            raise RuntimeError('No network or subprocess during frozen genre retrieval benchmark')
    sys.addaudithook(offline)
    print(json.dumps(evaluate(),indent=2,ensure_ascii=False,allow_nan=False))


if __name__=='__main__':main()
