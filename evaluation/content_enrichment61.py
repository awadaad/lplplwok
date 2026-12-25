"""Validate actual content-only hosted observations and preserve original source records.

No network, media/model access or fabricated observations. Input is compact
source-linked JSON distilled from the completed hosted jobs' actual log lines.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0,str(ROOT))
from studio import references

PRE=Path(__file__).with_name('pre_content_enrichment_seed61.json')
SOURCES=Path(__file__).with_name('content_enrichment61_sources.json')
OBSERVATIONS=Path(__file__).with_name('content_enrichment61_observations.json')
PRE_SHA='a2130830b79f84e297cf661315b9f1ff936736e9853b0844f6f7b1e79c3a3c24'  # pragma: allowlist secret
SOURCES_SHA='8a2262b7093a33be21e2791a31f79fe3cafb3c790f04b5d60ad14dc7063cdeb6'  # pragma: allowlist secret
OBSERVATIONS_SHA='3c7909f8860d9e9be6216f7b44b0c9960295c89e4c3db67c30696fab49dbed68'  # pragma: allowlist secret
RUN=51737159159
JOBS={'a':159939370144,'b':159939370598}
MODEL='qwen3-vl:4b-instruct'
MODEL_SHA='84f7ed8042fa7cdbd902f7dcb7d0370e032095047cc3244179f263b77b5bc318'  # pragma: allowlist secret
WORKFLOW_COMMIT='c4da734ad6021a8734d7867f0c8663cf8477829d'  # pragma: allowlist secret
SOURCE_COMMIT='a2670f1ef46921a2dd85743a68db66f47e821d5a'  # pragma: allowlist secret
OBSERVATION_SCOPE='title-blind sampled still images only; no temporal technique/audio/identity/quality inference'


def canonical(x):return json.dumps(x,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False)


def source_data():
    raw=PRE.read_bytes();spec_raw=SOURCES.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=PRE_SHA or hashlib.sha256(spec_raw).hexdigest()!=SOURCES_SHA:
        raise ValueError('Pre-enrichment seed or exact source manifest changed')
    data=json.loads(raw); specs=json.loads(spec_raw)
    if (len(data['records'])!=61 or sum(bool(r['origin']['model']) for r in data['records'])!=39 or
            specs['run_id']!=RUN or specs['model_sha256']!=MODEL_SHA or specs['workflow_commit']!=WORKFLOW_COMMIT or specs['source_commit']!=SOURCE_COMMIT):
        raise ValueError('Unexpected original evidence or run provenance')
    by_id={s['id']:s for s in specs['sources']}
    if set(by_id)!=set(range(49,61)) or len(specs['sources'])!=12:
        raise ValueError('Unexpected source count')
    for i,s in by_id.items():
        r=data['records'][i];p=r['payload'];o=r['origin']
        if (p['sha256']!=s['sha256'] or o['source_sha256']!=s['sha256'] or o['source_sha1']!=s['sha1'] or
                o['source_edition']!=s['url'] or p['title']!=s['title'] or p['sample_windows']!=s['expected_scope'] or
                p['source_duration']!=s['source_duration'] or o['model'] is not None or 'ai' in r['profile'] or
                o['validation_run']!=(51728394314 if i<59 else 51732073820) or type(s['bytes']) is not int or s['bytes']<=0):
            raise ValueError('Source specification differs from prior accepted measured record')
    return raw,data,by_id


def validate_observations(evidence,by_id):
    """Accept only independently matched source-linked real log observations."""
    if (evidence.get('run_id')!=RUN or evidence.get('workflow_commit')!=WORKFLOW_COMMIT or evidence.get('artifact_count')!=0 or
            evidence.get('jobs')!=[dict(id=JOBS[b],conclusion='success',cleanup='success') for b in ('a','b')]):
        raise ValueError('Wrong observation run or unverified cleanup/artifact state')
    rows=evidence.get('observations')
    if not isinstance(rows,list):raise ValueError('Invalid observation list')
    accepted={};rejected={}
    for i,s in by_id.items():
        matches=[x for x in rows if isinstance(x,dict) and x.get('id')==i]
        if len(matches)!=1:
            rejected[i]='missing or nonunique real observation';continue
        x=matches[0];verified=x.get('verified_source') or {};expected_job=JOBS[s['batch']]
        content=x.get('content');times=x.get('sample_times')
        if (x.get('job_id')!=expected_job or x.get('cleanup_conclusion')!='success' or
                x.get('verified_model_digest')!=MODEL_SHA or x.get('title')!=s['title'] or
                x.get('sha1')!=s['sha1'] or x.get('sha256')!=s['sha256'] or x.get('bytes')!=s['bytes'] or
                type(x.get('duration')) not in (int,float) or abs(x['duration']-s['source_duration'])>.001 or x.get('scope')!=s['expected_scope'] or
                verified.get('id')!=i or verified.get('sha1')!=s['sha1'] or verified.get('sha256')!=s['sha256'] or
                verified.get('bytes')!=s['bytes'] or verified.get('duration')!=x['duration'] or
                x.get('model')!=MODEL or x.get('model_sha256')!=MODEL_SHA or x.get('source_commit')!=SOURCE_COMMIT or
                x.get('observation_scope')!=OBSERVATION_SCOPE):
            rejected[i]='source/model/run/cleanup provenance mismatch';continue
        if (not isinstance(content,str) or not content.strip() or len(content)>160 or
                content.strip().casefold().rstrip('. ') in {'unknown','unclear','not sure','none','n/a','cannot determine','no visible content'} or
                references.valid_sample_times(times)!=times or not references._content_sample_scope(times,s['expected_scope'])):
            rejected[i]='missing nonplaceholder content or invalid nine source timestamps';continue
        accepted[i]=x
    return accepted,rejected


def skip_space(text,i):
    while i<len(text) and text[i].isspace(): i+=1
    return i


def members(text,start):
    """Map object keys to exact value-byte-equivalent text spans."""
    dec=json.JSONDecoder();i=skip_space(text,start)
    if text[i]!='{':raise ValueError('Expected object')
    result={};i=skip_space(text,i+1)
    while text[i]!='}':
        key,i=dec.raw_decode(text,i);i=skip_space(text,i)
        if text[i]!=':' or key in result:raise ValueError('Invalid object member')
        a=skip_space(text,i+1);_,b=dec.raw_decode(text,a);result[key]=(a,b)
        i=skip_space(text,b)
        if text[i]=='}':break
        if text[i]!=',':raise ValueError('Invalid JSON separator')
        i=skip_space(text,i+1)
    return result


def record_spans(text):
    a,b=members(text,0)['records'];i=skip_space(text,a+1);d=json.JSONDecoder();out=[]
    while i<b and text[i]!=']':
        _,end=d.raw_decode(text,i);out.append((i,end));i=skip_space(text,end)
        if text[i]==']':break
        if text[i]!=',':raise ValueError('Invalid record separator')
        i=skip_space(text,i+1)
    return out


def append_position(text,end):
    i=end-1
    if text[i]!='}':raise ValueError('Expected closing object')
    while text[i-1].isspace():i-=1
    return i


def profile_insertion(obs):
    return ',\n        "ai": '+json.dumps(dict(content=obs['content'],sample_times=obs['sample_times']),ensure_ascii=True,separators=(',',':'))


def enrich_bytes(raw,original,accepted):
    """Only edit exact numeric-only record profile/origin member spans.

    Preserve every original profile measurement character and every untouched
    record's text, rather than reserializing the whole historical library.
    """
    text=raw.decode('utf-8');spans=record_spans(text);edits=[]
    if len(spans)!=len(original['records']):raise ValueError('Record boundary mismatch')
    js=lambda x:json.dumps(x,ensure_ascii=True,separators=(',',':'))
    for i,x in accepted.items():
        old=original['records'][i];fields=members(text,spans[i][0]);pa,pb=fields['profile'];oa,ob=fields['origin']
        if 'ai' in old['profile']:raise ValueError('Existing observation cannot be replaced')
        at=append_position(text,pb);edits.append((at,at,profile_insertion(x)))
        origin_fields=members(text,oa)
        changes={'model':js(MODEL),'scope':js('Original numeric measurements unchanged; title-blind sampled still content observation only; no temporal technique, audio, identity, quality or popularity inference'),
                 'observation_run':js(RUN),'observation_commit':js(WORKFLOW_COMMIT)+', "observation_commit_note": "public Git commit; pragma: allowlist secret"'}
        for field,value in changes.items():
            a,b=origin_fields[field];edits.append((a,b,value))
        added=(',\n        "numeric_scope": '+js(old['origin']['scope'])+',\n        "observation_model_sha256": '+js(MODEL_SHA)+', "observation_model_hash_note": "public model digest; pragma: allowlist secret"'+
               ',\n        "observation_source_commit": '+js(SOURCE_COMMIT)+', "observation_source_commit_note": "public Git commit; pragma: allowlist secret"'+
               ',\n        "observation_job": '+js(x['job_id'])+',\n        "observation_scope": '+js(OBSERVATION_SCOPE))
        at=append_position(text,ob);edits.append((at,at,added))
    for a,b,v in sorted(edits,reverse=True): text=text[:a]+v+text[b:]
    result=json.loads(text);new_spans=record_spans(text);old_text=raw.decode('utf-8')
    if len(new_spans)!=61:raise ValueError('Reference count changed')
    for i,(before,after) in enumerate(zip(original['records'],result['records'])):
        old_a,old_b=spans[i];a,b=new_spans[i]
        if i not in accepted:
            if old_text[old_a:old_b]!=text[a:b]:raise ValueError('Untouched record bytes changed')
            continue
        old_pa,old_pb=members(old_text,old_a)['profile'];pa,pb=members(text,a)['profile']
        offset=append_position(old_text,old_pb)-old_pa;old_profile=old_text[old_pa:old_pb]
        if text[pa:pb]!=old_profile[:offset]+profile_insertion(accepted[i])+old_profile[offset:]:
            raise ValueError('Original numeric profile text changed')
        if canonical(before['payload'])!=canonical(after['payload']) or canonical(before['profile'])!=canonical({k:v for k,v in after['profile'].items() if k!='ai'}):
            raise ValueError('Source identity or numeric profile changed')
    if sum(bool(r['origin']['model']) for r in result['records'])!=39+len(accepted):
        raise ValueError('Observation count mismatch')
    return text.encode('utf-8')


def build():
    raw,original,by_id=source_data();observed=OBSERVATIONS.read_bytes()
    if hashlib.sha256(observed).hexdigest()!=OBSERVATIONS_SHA:
        raise ValueError('Actual compact hosted observation evidence changed')
    evidence=json.loads(observed)
    accepted,rejected=validate_observations(evidence,by_id)
    return enrich_bytes(raw,original,accepted),accepted,rejected


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--write',action='store_true');args=p.parse_args()
    raw,accepted,rejected=build()
    print(json.dumps(dict(accepted=sorted(accepted),abstained=rejected,seed_sha256=hashlib.sha256(raw).hexdigest()),indent=2))
    path=ROOT/'studio'/'reference_seed.json'
    if args.write:path.write_bytes(raw)
    elif path.read_bytes()!=raw:raise SystemExit('Existing candidate differs from validated observation evidence')
