"""Validate actual follow-up sports/game/portrait sampled visual references.

Input is exclusively pinned manifest and compact logs of exact hosted jobs.
An observed multi-shot work is admitted only after exact source, measurement,
model content, timestamp and cleanup verification. Zero-cut or otherwise
unobserved candidates remain separate abstentions, not bad edits. No media,
model or network access occurs during this offline bundle construction.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:sys.path.insert(0,str(ROOT))
from evaluation import reference_expansion64 as previous
from evaluation import content_enrichment61 as spans
from studio import references
from studio.curated_references import windows

EVIDENCE=Path(__file__).with_name('reference_expansion_sports_evidence.json')
BASE_SHA='a7e7340fb058d700a502824affe1d334e1a54864ffc25d6fd614f95868d020f9'  # pragma: allowlist secret
EVIDENCE_SHA='3c1c2fbf50e1a76222ad690fd494d8d97282ef01380b650fb4dc0ac8e090735f'  # pragma: allowlist secret
SOURCE='a2670f1ef46921a2dd85743a68db66f47e821d5a'  # pragma: allowlist secret
MODEL=references.SEED_CONTENT_MODEL
MODEL_SHA=references.SEED_CONTENT_MODEL_SHA256
SCOPE='title-blind sampled still images only; no temporal technique/audio/identity/quality inference'
EXPECTED={
    51741953585:dict(commit='c27f2a0315814d66636df57634f51c9921958e54',jobs={'a':159954683382},ids={64,65,66,67}),  # pragma: allowlist secret
    51743018451:dict(commit='607f5276821e3b5e14e13bfc3a82c51bb12f7107',jobs={'a':159958148670},ids={68,69,72}),  # pragma: allowlist secret
    51743298052:dict(commit='eb5e29f30e79abda491e49d361b70448953a9fbf',jobs={'a':159959044131},ids={73}),  # pragma: allowlist secret
}


def good_source(s,v):
    """The primary exact source metadata and independently measured bytes must agree."""
    return (isinstance(v,dict) and s['url'].startswith('https://upload.wikimedia.org/wikipedia/commons/') and
            v['id']==s['id'] and v['sha1']==s['sha1'] and bool(re.fullmatch('[a-f0-9]{40}',v['sha1'])) and
            bool(re.fullmatch('[a-f0-9]{64}',v['sha256'])) and type(v['bytes']) is int and v['bytes']==s['bytes'] and
            0<v['bytes']<=384*1024*1024 and abs(v['duration']-s['duration'])<=.001 and v['url']==s['url'] and
            v['page']==s['source_page'] and v['assessment']==s['assessment'])


def admission(s,v,o,r,run,job,old_digests,old_urls):
    p,z=r['payload'],r['profile'];digest=v['sha256'];times=o['sample_times'];content=o['content']
    if (not good_source(s,v) or digest in old_digests or digest!=p['sha256'] or digest!=o['sha256'] or
            p['url'] in old_urls or p['url']!=s['source_page'] or p['site']!='curated' or
            any(p[k]!=s[k] for k in ('title','credit','license','rights_url','tags')) or
            o['id']!=s['id'] or o['sha1']!=v['sha1'] or o['bytes']!=v['bytes'] or o['duration']!=v['duration'] or
            o['title']!=s['title'] or p['source_duration']!=v['duration'] or p['sample_windows']!=o['scope'] or
            o['source_commit']!=SOURCE or o['model']!=MODEL or o['model_sha256']!=MODEL_SHA or o['observation_scope']!=SCOPE):
        raise ValueError('Source, provenance or content observation mismatch')
    measured=p['sample_windows']; expected=[[round(a,3),round(b,3)] for a,b in windows(p['source_duration'])]
    valid_scope=(isinstance(measured,list) and len(measured)==len(expected) and
        all(isinstance(w,list) and len(w)==2 and all(type(x) in (float,int) and math.isfinite(x) for x in w)
            and abs(w[0]-a)<=.001 and a<w[1]<=b+.001 and b-w[1]<=.1 for w,(a,b) in zip(measured,expected)))
    if (not valid_scope or references.compact_profile(z,False)!=z or
            abs(z['dur']-sum(b-a for a,b in measured))>.25 or z['cuts']<1 or not float(z['cuts']).is_integer() or
            abs(z['cuts']-z['cut_density']*z['dur'])>.005 or not float(z['pace_shots']).is_integer() or
            not 0<=z['pace_shots']<=z['cuts'] or ('shot' in z)!=(z['pace_shots']>=3 and z['pace_coverage']>=.5) or
            not set(z).isdisjoint({'bpm','drop','loud','on_beat','shot_main','shot_intro','shot_quantiles'}) or
            len(measured)>1 and not set(z).isdisjoint({'motion_arc','cut_arc','fade_out'}) or
            not isinstance(content,str) or not content.strip() or len(content)>160 or
            content.strip().casefold().rstrip('. ') in {'unknown','unclear','none','n/a','not sure','cannot determine','no visible content'} or
            z['ai']!=dict(content=content,sample_times=times) or references.valid_sample_times(times)!=times or
            not references._content_sample_scope(times,measured)):
        raise ValueError('Invalid actual multi-shot measurement, sampled content or pace coverage')
    origin=dict(measured_on='2026-12-25',model=MODEL,validation_run=run,source_commit=SOURCE,
        source_commit_note='public Git commit; pragma: allowlist secret',
        scope='Visual-only measured windows; title-blind sampled still content observation only; no motion technique, audio, identity, quality or popularity inference',
        observation_run=run,observation_commit=EXPECTED[run]['commit'],observation_commit_note='public Git commit; pragma: allowlist secret',
        source_edition=s['url'],source_sha1=v['sha1'],source_sha256=digest,source_hash_note='public source digests; pragma: allowlist secret',
        source_bytes=v['bytes'],assessment=s['assessment'],observation_model_sha256=MODEL_SHA,
        observation_model_hash_note='public model digest; pragma: allowlist secret',observation_source_commit=SOURCE,
        observation_source_commit_note='public Git commit; pragma: allowlist secret',observation_job=job,observation_scope=SCOPE)
    if not references._pinned_content_observation(origin,z,measured):raise ValueError('Invalid pinned content observation')
    return dict(payload=dict(p,_hash_note='public content digest; pragma: allowlist secret'),profile=z,origin=origin)


def validate(evidence,old):
    if evidence.get('schema')!=1 or evidence.get('source_commit')!=SOURCE or evidence.get('model_sha256')!=MODEL_SHA:
        raise ValueError('Incorrect source/model pin')
    batches=evidence.get('batches')
    if not isinstance(batches,list) or len(batches)!=len(EXPECTED) or {b['run_id'] for b in batches}!=set(EXPECTED):
        raise ValueError('Missing or duplicated exact run')
    old_digests={r['payload']['sha256'] for r in old};old_urls={r['payload']['url'] for r in old}
    accepted=[];abstained=[]
    for batch in batches:
        run=batch['run_id'];e=EXPECTED[run]
        if batch['workflow_commit']!=e['commit'] or batch['artifact_count']!=0 or len(batch['jobs'])!=len(e['jobs']):
            raise ValueError('Wrong workflow commit, job or retained artifact')
        jobs={x['batch']:x for x in batch['jobs']}
        if set(jobs)!=set(e['jobs']) or any(jobs[k]['id']!=v or jobs[k]['cleanup']!='success' or jobs[k]['conclusion'] not in ('success','failure') for k,v in e['jobs'].items()):
            raise ValueError('Incomplete job or cleanup unverified')
        rows=batch['sources']
        if len(rows)!=len(e['ids']) or {r['manifest']['id'] for r in rows}!=e['ids']:
            raise ValueError('Missing or duplicated exact source manifest')
        for item in rows:
            s=item['manifest'];v=item.get('verified_source');j=jobs[s['batch']]
            # Actual observed failure is auditable and never a measured profile.
            if item.get('abstain') is not None:
                a=item['abstain']
                if a['id']!=s['id'] or a['title']!=s['title'] or not a.get('reason') or item.get('record') is not None or item.get('observation') is not None:
                    raise ValueError('Ambiguous failed candidate record')
                if v is not None and not good_source(s,v):raise ValueError('Failed candidate source provenance mismatch')
                abstained.append(dict(id=s['id'],title=s['title'],reason=a['reason']));continue
            if j['conclusion']!='success' or j.get('verified_model_digest')!=MODEL_SHA or not v:
                raise ValueError('Successful measurement without verified job/model/source')
            r=admission(s,v,item['observation'],item['record'],run,j['id'],old_digests,old_urls)
            if item.get('review_hold') is not None:
                # Independently reviewed raw-motion lead, not established edit.
                # Preserve actual positive detector result but never count it as
                # a measured edited reference or use it for numeric priors.
                z=r['profile']
                if (s['id']!=72 or z.get('observed_hold_max')!=17.2 or z.get('dur')!=19.3 or z.get('pace_shots')!=0 or
                        z.get('cut_arc')!=[0.,0.,0.,3.] or not isinstance(item['review_hold'],str)):
                    raise ValueError('Raw-motion hold evidence mismatch')
                abstained.append(dict(id=s['id'],title=s['title'],reason=item['review_hold']));continue
            old_digests.add(r['payload']['sha256']);old_urls.add(r['payload']['url']);accepted.append(r)
    return accepted,abstained


def build():
    base=previous.build()
    if hashlib.sha256(base).hexdigest()!=BASE_SHA:raise ValueError('Exact prior 64-work seed changed')
    raw=EVIDENCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=EVIDENCE_SHA:raise ValueError('Exact hosted compact observation log changed')
    old=json.loads(base)['records'];add,abstain=validate(json.loads(raw),old)
    if not add:raise ValueError('No valid new observed edited reference')
    text=base.decode('utf-8');original_spans=spans.record_spans(text);at=original_spans[-1][1]
    serialized=[]
    for row in add:
        one=json.dumps(row,ensure_ascii=True,indent=2,allow_nan=False)
        lines=one.splitlines();fixed=[];i=0
        while i<len(lines):
            if i+1<len(lines) and 'pragma: allowlist secret' in lines[i+1]:
                fixed.append(lines[i]+' '+lines[i+1].strip());i+=2
            else:fixed.append(lines[i]);i+=1
        serialized.append('\n'.join('    '+line for line in fixed))
    result=(text[:at]+',\n'+',\n'.join(serialized)+text[at:]).encode('utf-8')
    r=json.loads(result)['records'];new_text=result.decode('utf-8');new_spans=spans.record_spans(new_text)
    if len(r)!=len(old)+len(add) or r[:len(old)]!=old or r[len(old):]!=add or any(text[a:b]!=new_text[c:d] for (a,b),(c,d) in zip(original_spans,new_spans)):
        raise ValueError('Prior seed bytes changed')
    return result,add,abstain


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--write',action='store_true');args=p.parse_args()
    result,add,abstain=build()
    if args.write:(ROOT/'studio'/'reference_seed.json').write_bytes(result)
    print(json.dumps(dict(total=len(json.loads(result)['records']),admitted=[r['payload']['title'] for r in add],abstained=abstain,sha256=hashlib.sha256(result).hexdigest())))
