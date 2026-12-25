"""Append three independently measured, title-blind hosted visual references.

Reads only pinned compact metadata from the actual successful run. No external
requests, media, model load, or changes to the first 61 evidence records.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from evaluation import content_enrichment61 as previous
from studio import references
from studio.curated_references import windows

EVIDENCE=Path(__file__).with_name('reference_expansion64_evidence.json')
BASE_SHA='64b0b06ce73ba8ffa57de9faad197427b255a45483962bdc68e43989f55b963b'  # pragma: allowlist secret
EVIDENCE_SHA='5caf87fe22addbe5b079b1dc9c789ac68d6e1b52a4b1b364a391ade9cc269832'  # pragma: allowlist secret
RUN=51740874063
JOB=159951235703
WORKFLOW='967d53b674488bd3dcecb532d429ed660b31ff34'  # pragma: allowlist secret
SOURCE='a2670f1ef46921a2dd85743a68db66f47e821d5a'  # pragma: allowlist secret
MODEL=references.SEED_CONTENT_MODEL
MODEL_SHA=references.SEED_CONTENT_MODEL_SHA256
SCOPE='title-blind sampled still images only; no temporal technique/audio/identity/quality inference'


def validate(evidence,old):
    if (evidence.get('schema')!=1 or evidence.get('run_id')!=RUN or evidence.get('job_id')!=JOB or
            evidence.get('workflow_commit')!=WORKFLOW or evidence.get('source_commit')!=SOURCE or
            evidence.get('model_sha256')!=MODEL_SHA or evidence.get('conclusion')!='success' or
            evidence.get('cleanup')!='success' or evidence.get('artifact_count')!=0):
        raise ValueError('Wrong run, model, source or cleanup provenance')
    used={r['payload']['sha256'] for r in old}; urls={r['payload']['url'] for r in old}
    accepted=[]
    sources=evidence.get('sources')
    if not isinstance(sources,list) or len(sources)!=3 or {s.get('manifest',{}).get('id') for s in sources}!={61,62,63}:
        raise ValueError('Missing or duplicated exact source manifest')
    for item in sources:
        s,v,x,r=(item[k] for k in ('manifest','verified_source','observation','record'))
        p,z=r['payload'],r['profile']; digest=v['sha256']; times=x['sample_times']; content=x['content']
        if not s['url'].startswith('https://upload.wikimedia.org/wikipedia/commons/'):
            raise ValueError('Non-reviewed exact source host')
        if (v['id']!=s['id'] or x['id']!=s['id'] or v['sha1']!=s['sha1'] or v['sha1']!=x['sha1'] or
                v['bytes']!=s['bytes'] or v['bytes']!=x['bytes'] or v['duration']!=x['duration'] or
                abs(v['duration']-s['duration'])>.001 or v['url']!=s['url'] or v['page']!=s['source_page'] or
                v['assessment']!=s['assessment'] or digest!=p['sha256'] or digest!=x['sha256'] or
                digest in used or p['url'] in urls or p['url']!=s['source_page'] or p['site']!='curated' or
                any(p[k]!=s[k] for k in ('credit','title','license','rights_url','tags')) or x['title']!=s['title'] or
                p['source_duration']!=v['duration'] or p['sample_windows']!=x['scope'] or
                x['source_commit']!=SOURCE or x['model']!=MODEL or x['model_sha256']!=MODEL_SHA or x['observation_scope']!=SCOPE):
            raise ValueError('Source, observation or attribution mismatch; no admission')
        scope=p['sample_windows']; expected=[[round(a,3),round(b,3)] for a,b in windows(p['source_duration'])]
        if (len(scope)!=len(expected) or any(abs(a-c)>.001 or not 0<=d-b<=.1 for (a,b),(c,d) in zip(scope,expected)) or
                references.compact_profile(z,False)!=z or z['dur']<35.9 or z.get('cuts',0)<1 or
                not float(z['cuts']).is_integer() or z['cuts']!=round(z['cut_density']*z['dur']) or
                z.get('shot') is not None or z.get('pace_coverage',1)>=.5 or
                set(z['ai'])!={'content','sample_times'} or z['ai']['sample_times']!=times or z['ai']['content']!=content or
                references.valid_sample_times(times)!=times or not references._content_sample_scope(times,scope) or
                not isinstance(content,str) or not content.strip() or len(content)>160 or
                content.strip().casefold().rstrip('. ') in {'unknown','unclear','none','n/a','not sure','cannot determine','no visible content'}):
            raise ValueError('Invalid actual multi-shot visual evidence or sampled observation; no admission')
        if not (set(z).isdisjoint({'bpm','drop','loud','on_beat','shot_main','shot_intro','shot_quantiles','motion_arc','cut_arc','fade_out'})):
            raise ValueError('Unmeasured soundtrack or continuous arc claim')
        origin=dict(measured_on='2026-12-25',model=MODEL,validation_run=RUN,source_commit=SOURCE,
            source_commit_note='public Git commit; pragma: allowlist secret',
            scope='Visual-only sampled windows, observed cut counts and palette; title-blind sampled still content observation only; no temporal technique, audio, identity, quality or popularity inference',
            observation_run=RUN,observation_commit=WORKFLOW,observation_commit_note='public Git commit; pragma: allowlist secret',
            source_edition=s['url'],source_sha1=v['sha1'],source_sha256=digest,source_hash_note='public source digests; pragma: allowlist secret',
            source_bytes=v['bytes'],assessment=s['assessment'],observation_model_sha256=MODEL_SHA,
            observation_model_hash_note='public model digest; pragma: allowlist secret',observation_source_commit=SOURCE,
            observation_source_commit_note='public Git commit; pragma: allowlist secret',observation_job=JOB,observation_scope=SCOPE)
        if not references._pinned_content_observation(origin,z,scope):raise ValueError('Invalid pinned content observation')
        # Authorization/identity comes from exact reviewed credit, not a model's text.
        used.add(digest);urls.add(p['url']);accepted.append(dict(payload=dict(p,_hash_note='public content digest; pragma: allowlist secret'),profile=z,origin=origin))
    return accepted


def build():
    raw,accepted,rejected=previous.build()
    if hashlib.sha256(raw).hexdigest()!=BASE_SHA or len(accepted)!=12 or rejected:raise ValueError('Prior enriched 61 records changed')
    evidence_raw=EVIDENCE.read_bytes()
    if hashlib.sha256(evidence_raw).hexdigest()!=EVIDENCE_SHA:raise ValueError('Actual hosted compact evidence changed')
    original=json.loads(raw)['records'];add=validate(json.loads(evidence_raw),original)
    text=raw.decode('utf-8');spans=previous.record_spans(text);at=spans[-1][1]
    # Keep every original raw record byte identical, including historical digests.
    serialized=[]
    for row in add:
        one=json.dumps(row,ensure_ascii=True,indent=2,allow_nan=False)
        # The publication secret scanner recognizes explicit public digest notes
        # on the same JSON line. No credentials or private sources exist here.
        lines=one.splitlines();fixed=[];i=0
        while i<len(lines):
            line=lines[i]
            if i+1<len(lines) and 'pragma: allowlist secret' in lines[i+1]:
                fixed.append(line+' '+lines[i+1].strip());i+=2
            else:fixed.append(line);i+=1
        serialized.append('\n'.join('    '+line for line in fixed))
    result=(text[:at]+',\n'+',\n'.join(serialized)+text[at:]).encode('utf-8')
    r=json.loads(result)['records'];new_spans=previous.record_spans(result.decode('utf-8'))
    if len(r)!=64 or r[:61]!=original or r[61:]!=add or any(text[a:b]!=result.decode('utf-8')[c:d] for (a,b),(c,d) in zip(spans,new_spans)):
        raise ValueError('Prior seed record bytes or record count changed')
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--write',action='store_true');args=p.parse_args()
    result=build()
    if args.write:(ROOT/'studio'/'reference_seed.json').write_bytes(result)
    print('64 distinct measured works, 54 actual model-observed works; SHA256 '+hashlib.sha256(result).hexdigest())
