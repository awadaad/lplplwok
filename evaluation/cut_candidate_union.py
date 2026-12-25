"""Frozen candidate-union/ambiguity review; no production cut, media, or model changes."""
import argparse
import hashlib
import itertools
import json
from pathlib import Path
import math
import os
import resource
import sys
import tempfile
import time
from unittest import mock

import cv2
import numpy as np

from evaluation import cut_boundary_controls as old

ROOT=Path(__file__).resolve().parents[1]
MANIFEST=Path(__file__).with_name('cut_candidate_union_preregister.json')
PIN='4dcd09d2b4af9d323dbb84717151d1ceac0845e112af615e3f07653f170c3864'  # pragma: allowlist secret
PRIOR=Path(__file__).with_name('cut_boundary_controls_results.json')
METHODS=('scenedetect_adaptive3','actual_dense30','actual_hist10')


def labels():
    raw=MANIFEST.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=PIN:raise ValueError('Frozen new labels/settings changed')
    m=json.loads(raw);rows=m['calibration']+m['held_out']+m['ambiguity_pairs']
    if [len(m[k]) for k in ('calibration','held_out','ambiguity_pairs')]!=[12,18,4]:raise ValueError('Wrong split sizes')
    if len({r['id'] for r in rows})!=34:raise ValueError('Duplicate case IDs')
    for r in rows:
        cuts=[x[0] for x in r['segments'][1:] if len(x)==3]
        transitions=[[x[0],x[0]+x[3]-1] for x in r['segments'][1:] if len(x)>3]
        if cuts!=r['hard'] or transitions!=r['transitions']:raise ValueError('Generator/label mismatch')
    return m


def union(predictions):
    """One event per detector near each anchor, preserving short distinct anchors."""
    remaining={n:sorted(set(predictions[n])) for n in METHODS};out=[]
    for method in METHODS:
        while remaining[method]:
            at=remaining[method].pop(0);proposals={method:at}
            for other in METHODS:
                if other==method:continue
                nearby=[x for x in remaining[other] if abs(x-at)<=2]
                if nearby:
                    best=min(nearby,key=lambda t:(abs(t-at),t));remaining[other].remove(best);proposals[other]=best
            out.append(dict(frame=at,anchor=method,proposals=proposals))
    # Distinct unmatched same-method anchors are never collapsed. Different
    # methods can only share the exact same frame if each already paired with
    # a different nearby anchor, so retain every proposal record for audit.
    return sorted(out,key=lambda r:(r['frame'],METHODS.index(r['anchor'])))


def render_transform(img,style,t,base_transform):
    if style not in ('titlecard','darkcard'):return base_transform(img,style,t)
    rgb=tuple(map(int,img.mean(axis=(0,1))))
    # Locally invented generic graphic, not an external image, video or title.
    color=(12,13,16) if style=='darkcard' else tuple(180+(v%65) for v in rgb)
    text_color=(242,242,242) if style=='darkcard' else (14,16,19)
    out=np.full_like(img,color)
    cv2.putText(out,'NEXT SCENE',(13,48),cv2.FONT_HERSHEY_SIMPLEX,.6,text_color,2,cv2.LINE_AA)
    if style=='titlecard':
        x=15+(rgb[0]%60);cv2.rectangle(out,(x,58),(old.W-17,65),tuple(30+(v%110) for v in rgb),-1)
    return out


def decode_gray(path,expected):
    cap=cv2.VideoCapture(str(path));frames=[]
    try:
        while True:
            ok,frame=cap.read()
            if not ok:break
            if frame.shape[:2]!=(old.H,old.W):raise ValueError('Unexpected fixture dimensions')
            frames.append(cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY))
    finally:cap.release()
    if len(frames)!=expected:raise ValueError('Incomplete actual visual decode')
    return np.array(frames)


def texture_ncc(a,b,min_std=2.):
    af=a.astype(np.float32);bf=b.astype(np.float32)
    sa=float(af.std());sb=float(bf.std())
    if min(sa,sb)<min_std:return None
    af-=float(af.mean());bf-=float(bf.mean())
    return round(max(-1.,min(1.,float((af*bf).mean())/(sa*sb))),6)


def patches(a,b):
    """Photometrically normalized pattern similarity, 12 fixed spatial cells."""
    return [texture_ncc(a[i*30:(i+1)*30,j*40:(j+1)*40],b[i*30:(i+1)*30,j*40:(j+1)*40]) for i in range(3) for j in range(4)]


def uniform_stats(fr):
    mean=float(fr.mean());std=float(fr.std())
    uniform=(mean>=220. and std<=35.) or (mean<=32. and std<=12.)
    return dict(mean=round(mean,4),std=round(std,4),near_uniform=bool(uniform))


def flash_context(frames,at,uniform):
    """Bounded return inspection around near-uniform excursions."""
    n=len(frames);seed=at if uniform[at]['near_uniform'] else (at-1 if uniform[at-1]['near_uniform'] else None)
    if seed is None:return None
    a=b=seed
    while a>0 and seed-a<12 and uniform[a-1]['near_uniform']:a-=1
    while b+1<n and b-seed<12 and uniform[b+1]['near_uniform']:b+=1
    if a==0 or b+1>=n or uniform[a-1]['near_uniform'] or uniform[b+1]['near_uniform']:return None
    width=b-a+1
    if width>12:return None
    same=[x for x in patches(frames[a-1],frames[b+1]) if x is not None]
    return dict(start=a,end=b,width=width,return_valid_patches=len(same),return_similarity=round(float(np.mean(same)),6) if same else None)


def features(frames,candidates):
    uniform=[uniform_stats(f) for f in frames];out=[]
    for c in candidates:
        t=int(c['frame'])
        if not 0<t<len(frames):raise ValueError('Invalid detector candidate frame')
        out.append({**c,'adjacent_patch_ncc':patches(frames[t-1],frames[t]),'before':uniform[t-1],
                    'after':uniform[t], 'uniform_excursion':flash_context(frames,t,uniform)})
    return out


def decide(f,setting):
    ncc,fraction,return_context=setting
    x=f['adjacent_patch_ncc'];valid=[v for v in x if v is not None]
    before=f['before'];after=f['after'];exc=f['uniform_excursion']
    same=[v for v in valid if v>=ncc]
    # Two equal-looking frames may arise through transcode, effects, or a
    # deliberately authored cut. An unresolved appearance change never proves
    # a work unedited, so classify ambiguity rather than delete the candidate.
    if exc is not None and exc['width']<=return_context and exc['return_valid_patches']>=6 and exc['return_similarity'] is not None and exc['return_similarity']>=.80:
        return 'ambiguous_uniform_return'
    if before['near_uniform'] or after['near_uniform']:
        return 'ambiguous_near_uniform_frame'
    if len(valid)<6:return 'ambiguous_insufficient_texture'
    if len(same)/len(valid)>=fraction:return 'ambiguous_retained_structure'
    top=[v for v in x[:4] if v is not None];bottom=[v for v in x[-4:] if v is not None]
    if len(top)>=2 and len(bottom)>=2 and sum(v>=ncc for v in top)/len(top)>=.75 and sum(v>=ncc for v in bottom)/len(bottom)>=.75:
        return 'ambiguous_retained_margins'
    return 'supported_hard_candidate'


def score(rows,setting=None):
    out=[]
    for r in rows:
        selected=list(r['candidates']) if setting is None else [f for f in r['candidates'] if decide(f,setting)=='supported_hard_candidate']
        diag=[dict(frame=f['frame'],decision=decide(f,setting)) for f in r['candidates']] if setting is not None else []
        a=old.assess([f['frame'] for f in selected],r['case']);a.update(available=True,seconds=0.)
        out.append(dict(id=r['case']['id'],methods={'candidate':a},decisions=diag))
    metrics=old.summarize(out,'candidate');metrics.pop('wall_seconds')
    metrics['ambiguous_events']=sum(d['decision'].startswith('ambiguous') for r in out for d in r['decisions'])
    return metrics,out


def select(rows,m):
    union_score,_=score(rows);cfg=m['appearance_features'];grid=[];ok=[]
    floor=math.ceil(.85*union_score['hard_hits'])
    for i,setting in enumerate(itertools.product(cfg['ncc_thresholds'],cfg['same_patch_fractions'],cfg['return_context_max_frames'])):
        metrics,_=score(rows,setting);entry=dict(setting=list(setting),metrics=metrics)
        qualifying=metrics['hard_hits']>=floor and metrics['false_raw_admits']<union_score['false_raw_admits'];entry['qualifies']=qualifying;grid.append(entry)
        if qualifying:ok.append((metrics['false_raw_admits'],-metrics['hard_hits'],metrics['hard_false'],i,setting))
    winner=min(ok)[-1] if ok else (.88,.67,12)
    return tuple(winner),dict(winner_found=bool(ok),setting=list(winner),baseline=union_score,minimum_hits=floor,grid=grid)


def collect(case,folder,editor,detect,Adapter,prior=None):
    begin=time.monotonic();path=folder/(case['id']+'.mp4');original=old.transformed
    with mock.patch.object(old,'transformed',lambda image,style,t:render_transform(image,style,t,original)):
        duration=old.encode(case,path,editor.FFMPEG,editor.FFPROBE)
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    if prior is not None:
        if digest!=prior['encoded_sha256']:raise ValueError('Original transfer fixture differs from frozen bytes')
        predictions={n:prior['methods'][n]['predicted_frames'] for n in METHODS};seconds=0.
    else:
        a=time.monotonic();hist=editor.measure_clip(str(path),max_sec=duration,visual_only=True)
        if not hist:raise ValueError('Actual histogram observation missing')
        predictions={'actual_hist10':[round(x*old.FPS) for x in hist['_cuts']],
                     'actual_dense30':[round(x*old.FPS) for x in editor._dense_cuts(str(path),duration)],
                     'scenedetect_adaptive3':[start.get_frames() for start,_ in detect(str(path),Adapter(adaptive_threshold=3.,min_scene_len=3))[1:]]}
        seconds=time.monotonic()-a
    frames=decode_gray(path,case['frames']);decoded=hashlib.sha256(frames.tobytes()).hexdigest()
    c=features(frames,union(predictions));path.unlink()
    row=dict(case=case,encoded_sha256=digest,decoded_gray_sha256=decoded,predictions=predictions,candidates=c,detector_seconds=round(seconds,5),seconds=round(time.monotonic()-begin,5))
    print(case['id'],len(case['hard']),{k:len(v) for k,v in predictions.items()},len(c),flush=True)
    return row


def evaluated(rows,setting):
    metrics={};baseline={};detail={}
    for n in METHODS:
        vals=[]
        for r in rows:
            a=old.assess(r['predictions'][n],r['case']);a.update(available=True,seconds=0.);vals.append(dict(methods={n:a}))
        x=old.summarize(vals,n);x.pop('wall_seconds');baseline[n]=x
    metrics['union'],detail['union']=score(rows)
    metrics['supported'],detail['supported']=score(rows,setting)
    return dict(baseline=baseline,metrics=metrics,details=detail)


def run(output):
    m=labels();start=time.monotonic();cv2.setNumThreads(2)
    os.environ['EDITOR_AI']='off';os.environ['EDITOR_SCENES']='off';os.environ.setdefault('HF_HUB_OFFLINE','1');os.environ.setdefault('TRANSFORMERS_OFFLINE','1')
    sys.path.insert(0,str(ROOT));import editor_ai as editor
    import scenedetect
    from scenedetect import detect,AdaptiveDetector
    if scenedetect.__version__!='0.6.7.1':raise RuntimeError('Exact reviewed software required')
    prior=json.loads(PRIOR.read_text());prior_map={r['id']:r for r in prior['rows']}
    locked=old.controls();rows={};evaluations={}
    with tempfile.TemporaryDirectory(prefix='silent-candidate-union-') as td:
        folder=Path(td)
        # Crucially only generate and observe fresh calibration before selecting.
        rows['calibration']=[collect(c,folder,editor,detect,AdaptiveDetector) for c in m['calibration']]
        setting,selection=select(rows['calibration'],m)
        print('Frozen selected on calibration only:',selection['winner_found'],setting,flush=True)
        evaluations['calibration']=evaluated(rows['calibration'],setting)
        rows['held_out']=[collect(c,folder,editor,detect,AdaptiveDetector) for c in m['held_out']]
        evaluations['held_out']=evaluated(rows['held_out'],setting)
        rows['ambiguity_pairs']=[collect(c,folder,editor,detect,AdaptiveDetector) for c in m['ambiguity_pairs']]
        paired=[]
        for a,b in zip(rows['ambiguity_pairs'][::2],rows['ambiguity_pairs'][1::2]):
            if a['decoded_gray_sha256']!=b['decoded_gray_sha256'] or a['encoded_sha256']!=b['encoded_sha256']:raise ValueError('Ambiguity pair not exact same encoded visual')
            if a['predictions']!=b['predictions'] or a['candidates']!=b['candidates']:raise ValueError('Equal pixels produced different candidate features')
            _,aa=score([a],setting);_,bb=score([b],setting)
            if aa[0]['decisions']!=bb[0]['decisions']:raise ValueError('Pixel-identical authored causes got different decision')
            paired.append(dict(cohort=a['case']['cohort'],ids=[a['case']['id'],b['case']['id']],same_encoded=True,same_decoded=True,same_decisions=True,decisions=aa[0]['decisions'],authored_hard_truth=[a['case']['hard'],b['case']['hard']]))
        # Same exact original encoded byte hashes, predictions previously frozen;
        # no new original results used for parameter selection.
        rows['prior_calibration_transfer']=[collect(c,folder,editor,detect,AdaptiveDetector,prior_map[c['id']]) for c in locked['calibration']]
        rows['prior_held_out_transfer']=[collect(c,folder,editor,detect,AdaptiveDetector,prior_map[c['id']]) for c in locked['held_out']]
        for name in ('prior_calibration_transfer','prior_held_out_transfer'):evaluations[name]=evaluated(rows[name],setting)
    result=dict(schema=1,preregistration_sha256=PIN,selection=selection,evaluations=evaluations,ambiguity_pairs=paired,rows=rows,
                source='Synthetic silent controls only; no real media, model, protected audio, human preference, or production performance claims.',
                raw_media_retained=0,wall_seconds=round(time.monotonic()-start,3),max_process_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                max_child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,opencv=cv2.__version__,numpy=np.__version__,scenedetect=scenedetect.__version__,
                _hash_note='Public preregistration digest and generated synthetic fixture hashes; pragma: allowlist secret')
    output.write_text(json.dumps(result,separators=(',',':'))+'\n')
    print(json.dumps({k:v['metrics'] for k,v in evaluations.items()},indent=2));return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():raise SystemExit('Refuse to replace an earlier result')
    run(a.output)
