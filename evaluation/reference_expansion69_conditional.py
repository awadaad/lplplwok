"""Validate actual sports B hosted observations; all remain outside installed seed.

This review-only evidence builder never writes an index, seed, downloads media,
fetches a model or changes a production count. It constructs an in-memory
conditional 69-record preview solely to demonstrate historical prefix fidelity.
No admission until additional independent visual source-cut evidence is obtained
on the exact authorized edition and production retrieval is re-evaluated.
"""
import hashlib
import json
from pathlib import Path

from evaluation import reference_expansion_sports as previous
from evaluation import content_enrichment61 as spans
from studio import references

ROOT=Path(__file__).resolve().parents[1]
EVIDENCE=Path(__file__).with_name('reference_expansion69_evidence.json')
PIN='22be0c4865eeb5253aa0e1c2e7844383fa09be0e2f0126fa6af29ad9eb4db235'  # pragma: allowlist secret
BASE='758bed43dfcdfc37a4cd3b470f32cbb88ae3db5e61b246bda27347e8a75381a4'  # pragma: allowlist secret
RUN=51743018451; JOB=159958148341
WORKFLOW='607f5276821e3b5e14e13bfc3a82c51bb12f7107'  # pragma: allowlist secret


def validate(evidence,old):
    if (evidence.get('schema')!=1 or evidence.get('source_commit')!=previous.SOURCE or evidence.get('model_sha256')!=previous.MODEL_SHA or
        evidence.get('workflow_commit')!=WORKFLOW or evidence.get('run_id')!=RUN or evidence.get('artifact_count')!=0):
        raise ValueError('Incorrect exact source/run/model provenance or retained artifacts')
    job=evidence.get('job') or {}
    if (job.get('batch'),job.get('id'),job.get('conclusion'),job.get('cleanup'),job.get('verified_model_digest'))!=('b',JOB,'success','success',previous.MODEL_SHA):
        raise ValueError('Exact successful job, pin or cleanup missing')
    rows=evidence.get('sources')
    if not isinstance(rows,list) or len(rows)!=2 or [row['manifest']['id'] for row in rows]!=[70,71]:
        raise ValueError('Exact reviewed sources changed')
    review=evidence.get('visual_review') or {}
    if (review.get('source_id'),review.get('independent_frame_review'),review.get('http_status'),review.get('media_bytes_received'),review.get('source_bytes_retained'),review.get('alternative_source_attempted'))!=(70,'not completed',429,0,0,False):
        raise ValueError('Independent frame verification has not completed; do not infer admission')
    old_hashes={r['payload']['sha256'] for r in old};old_urls={r['payload']['url'] for r in old};records=[]
    for item in rows:
        m=item['manifest'];v=item['verified_source'];o=item['observation'];r=item['record']
        if m['batch']!='b' or not isinstance(item.get('review_hold'),str) or not item['review_hold']:
            raise ValueError('Every source-B result must retain its hold')
        row=previous.admission(m,v,o,r,RUN,JOB,old_hashes,old_urls)
        z=row['profile'];p=row['payload']
        # Preserve numeric scope as measured, do not relabel events as
        # independently verified cuts or extrapolate pace to whole source.
        if m['id']==70:
            if (p['source_duration'],z['dur'],z['cuts'],z['pace_shots'],z['pace_coverage'],z.get('shot'),z['observed_hold_max'])!=(171.56,36.,15.,6.,.525,1.7,6.9):
                raise ValueError('Scoped Hillstrike observation changed')
            if p['credit']!=review.get('creator') or review.get('rights')!='CC BY 3.0' or review.get('rights_reviewed')!='2017-02-19':
                raise ValueError('Independent source credit/license context missing')
            disposition='conditional independent visual review required'
        else:
            if (p['source_duration'],z['dur'],z['cuts'],z['pace_shots'],z['pace_coverage'],z.get('shot'))!=(71.686,36.,1.,0.,0.,None):
                raise ValueError('Single-event portrait lead changed')
            disposition='lead only; insufficient multi-shot evidence'
        old_hashes.add(p['sha256']);old_urls.add(p['url']);records.append(dict(id=m['id'],disposition=disposition,hold=item['review_hold'],record=row))
    return records


def build():
    old,_,_=previous.build()
    if hashlib.sha256(old).hexdigest()!=BASE or references.BUNDLED_REFERENCE_SHA256!=BASE or (ROOT/'studio'/'reference_seed.json').read_bytes()!=old:
        raise ValueError('Authoritative exact 68 changed; conditional review not applicable')
    raw=EVIDENCE.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=PIN:raise ValueError('Exact hosted compact/independent review evidence changed')
    original=json.loads(old)['records'];rows=validate(json.loads(raw),original)
    text=old.decode('utf-8');old_spans=spans.record_spans(text);at=old_spans[-1][1]
    # This preview is in memory only. Do not write or publish as seed until a
    # separate verified review explicitly authorizes admission. No OSEN record.
    one=json.dumps(rows[0]['record'],ensure_ascii=True,indent=2,allow_nan=False);lines=one.splitlines();fixed=[];i=0
    while i<len(lines):
        if i+1<len(lines) and 'pragma: allowlist secret' in lines[i+1]:fixed.append(lines[i]+' '+lines[i+1].strip());i+=2
        else:fixed.append(lines[i]);i+=1
    preview=(text[:at]+',\n'+'\n'.join('    '+line for line in fixed)+text[at:]).encode('utf-8')
    new_text=preview.decode('utf-8');new_spans=spans.record_spans(new_text);new=json.loads(preview)['records']
    if len(new)!=69 or new[:68]!=original or new[68]!=rows[0]['record'] or any(text[a:b]!=new_text[c:d] for (a,b),(c,d) in zip(old_spans,new_spans)):
        raise ValueError('Historical reference bytes changed')
    return rows,hashlib.sha256(preview).hexdigest()


if __name__=='__main__':
    rows,preview=build()
    print(json.dumps(dict(authoritative_measured=68,admitted_now=0,conditional_preview_works=69,
        conditional_preview_sha256=preview,rows=[dict(id=r['id'],title=r['record']['payload']['title'],disposition=r['disposition'],hold=r['hold']) for r in rows],
        _hash_note='Conditional preview only; public content checksum; pragma: allowlist secret')))
