"""Preregistered silent shot-boundary controls; no real media or model download.

This review benchmark compares actual editor cut measurement, current sparse
windows, installed stock PySceneDetect presets and FFmpeg scdet on encoded
procedurally constructed visual controls. The authored cut and dissolve labels
are generated independently of detector scores. No production detector change.
"""
import argparse
import bisect
import hashlib
import json
from pathlib import Path
import math
import os
import re
import resource
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
MANIFEST=Path(__file__).with_name('cut_boundary_controls_preregister.json')
MANIFEST_SHA='c6710d0af48cfbeca6707f4583134b73b1a999c8021b13b76d2908b5f297d7b2'  # pragma: allowlist secret
FPS=30;W=160;H=90


def controls():
    raw=MANIFEST.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=MANIFEST_SHA:raise ValueError('Preregistered labels/settings changed')
    m=json.loads(raw);all_cases=m['calibration']+m['held_out']
    if (m['fps'],m['width'],m['height'],len(m['calibration']),len(m['held_out']))!=(FPS,W,H,8,14):raise ValueError('Unexpected locked fixture shape')
    if len({c['id'] for c in all_cases})!=len(all_cases):raise ValueError('Duplicate fixture')
    for c in all_cases:
        cuts=[s[0] for s in c['segments'][1:] if len(s)<4];transitions=[[s[0],s[0]+s[3]-1] for s in c['segments'][1:] if len(s)>3]
        if cuts!=c['hard'] or transitions!=c['transitions'] or c['segments'][0][0]!=0 or any(not 0<x<c['frames'] for x in cuts):raise ValueError('Authored generator and preregistered labels differ')
    return m


def base(scene,seed,palette):
    rng=np.random.default_rng(seed*1009+scene*719+17)
    palette_hue=(seed*7+scene*47)%180 if palette=='distinct' else seed*7%180
    # Texture and composition differ by scene ID. The exact same-color hard
    # controls instead transform one base image without changing its pixels.
    yy,xx=np.indices((H,W));hsv=np.empty((H,W,3),np.uint8)
    hsv[...,0]=np.clip(palette_hue + 10*np.sin((xx+seed)/31)+7*np.cos((yy+scene)/13),0,179).astype(np.uint8)
    hsv[...,1]=np.clip(140+25*np.sin(xx/9)+rng.normal(0,7,(H,W)),0,255).astype(np.uint8)
    hsv[...,2]=np.clip(95+30*np.sin((xx+scene*13)/26)+28*np.cos((yy+seed)/17)+rng.normal(0,4,(H,W)),10,255).astype(np.uint8)
    img=cv2.cvtColor(hsv,cv2.COLOR_HSV2BGR)
    for i in range(13):
        x,y=int(rng.integers(10,W-10)),int(rng.integers(8,H-8));r=int(rng.integers(5,21))
        h=int((palette_hue+(i%3)*15)%180);v=int(rng.integers(65,235));sat=int(rng.integers(65,220))
        col=tuple(map(int,cv2.cvtColor(np.array([[[h,sat,v]]],np.uint8),cv2.COLOR_HSV2BGR)[0,0]))
        if i%3==0:cv2.rectangle(img,(max(0,x-r),max(0,y-r//2)),(min(W-1,x+r),min(H-1,y+r//2)),col,-1)
        elif i%3==1:cv2.circle(img,(x,y),r,col,-1)
        else:cv2.line(img,(max(0,x-r),max(0,y-r)),(min(W-1,x+r),min(H-1,y+r)),col,3)
    if palette=='dark':img=(img.astype(np.float32)*.22).astype(np.uint8)
    return np.ascontiguousarray(img)


def transformed(img,style,t):
    if style=='static':return img.copy()
    if style=='flipx':return np.flip(img,axis=1).copy()
    if style=='flipy':return np.flip(img,axis=0).copy()
    if style=='flipxy':return np.flip(img,axis=(0,1)).copy()
    if style=='tiles':return np.roll(np.roll(img,H//2,axis=0),W//2,axis=1).copy()
    if style=='pan':return np.roll(np.roll(img,round(3*math.sin(t/18)),axis=0),round(1.7*t),axis=1).copy()
    if style=='whip':
        # Same source, varying speed and large displacements. Periodic texture
        # wrap avoids replacing camera motion with a manufactured source cut.
        shift=round(7*t+37*math.sin(t/3));vert=round(6*math.sin(t/2.5))
        return np.roll(np.roll(img,vert,axis=0),shift,axis=1).copy()
    if style=='zoom':
        z=1.0+.21*(1+math.sin(t/18));mat=cv2.getRotationMatrix2D((W/2,H/2),2*math.sin(t/6),z)
        mat[0,2]+=5*math.sin(t/3);mat[1,2]+=4*math.cos(t/5)
        return cv2.warpAffine(img,mat,(W,H),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
    if style=='object':
        out=img.copy();x=round(-45+(W+90)*(t%85)/84);y=10+round(10*math.sin(t/8))
        cv2.rectangle(out,(x,y),(x+50,y+65),(13,15,231),-1)
        return out
    raise ValueError('Unknown preregistered scene transform')


def frames(case):
    seg=case['segments'];starts=[s[0] for s in seg];palette=case.get('palette','distinct')
    bases={s[1]:base(s[1],case['seed'],palette) for s in seg}
    for t in range(case['frames']):
        k=bisect.bisect_right(starts,t)-1;s=seg[k];img=transformed(bases[s[1]],s[2],t-s[0])
        if len(s)>3 and t<s[0]+s[3]:
            prev=seg[k-1];a=transformed(bases[prev[1]],prev[2],t-prev[0]);f=(t-s[0]+1)/s[3]
            img=cv2.addWeighted(a,1-f,img,f,0)
        for mode,a,b in case['effects']:
            if not a<=t<b:continue
            if mode=='flash':img=cv2.addWeighted(img,.08,np.full_like(img,255),.92,0)
            elif mode=='grade':img=np.clip(img.astype(np.float32)*1.3+55,0,255).astype(np.uint8)
            elif mode=='grade2':img=np.clip(img.astype(np.float32)*.48+12,0,255).astype(np.uint8)
            elif mode in ('overlay','overlay2'):
                color=(255,245,30) if mode=='overlay' else (20,50,230)
                cv2.rectangle(img,(0,20),(W-1,70),color,-1)
                cv2.putText(img,'SCENE LABEL' if mode=='overlay' else 'NEW LABEL',(8,52),cv2.FONT_HERSHEY_SIMPLEX,.65,(0,0,0),2,cv2.LINE_AA)
            else:raise ValueError('Unknown effect')
        yield np.ascontiguousarray(img)


def encode(case,path,ffmpeg,ffprobe):
    cmd=[ffmpeg,'-v','error','-nostdin','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(FPS),'-i','pipe:0',
         '-an','-sn','-dn','-c:v','libx264','-preset','ultrafast','-crf','18','-pix_fmt','yuv420p','-threads','2','-y',str(path)]
    p=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    try:
        for fr in frames(case):p.stdin.write(fr.tobytes())
        p.stdin.close();err=p.stderr.read();code=p.wait(timeout=60)
        if code:raise RuntimeError('Silent fixture encoder failed: '+err.decode(errors='replace')[-300:])
    finally:
        if p.poll() is None:p.kill();p.wait()
        p.stderr.close()
    probe=json.loads(subprocess.check_output([ffprobe,'-v','error','-show_entries','stream=codec_type,r_frame_rate,nb_frames,duration:format=duration','-of','json',str(path)],timeout=30))
    if len(probe['streams'])!=1 or probe['streams'][0]['codec_type']!='video' or probe['streams'][0]['r_frame_rate']!='30/1' or int(probe['streams'][0]['nb_frames'])!=case['frames']:
        raise ValueError('Encoded fixture not exact silent known-frame video')
    return float(probe['format']['duration'])


def one_to_one(pred,truth,tol):
    # Greedy minimum absolute error with deterministic ties; predictor cannot
    # get credit multiple times for multiple flashes near one real cut.
    pairs=sorted((abs(p-t),i,j) for i,p in enumerate(pred) for j,t in enumerate(truth) if abs(p-t)<=tol)
    ip=set();it=set();hits=[]
    for dist,i,j in pairs:
        if i not in ip and j not in it:
            ip.add(i);it.add(j);hits.append((pred[i],truth[j],dist))
    return hits,[p for i,p in enumerate(pred) if i not in ip],[t for j,t in enumerate(truth) if j not in it]


def assess(pred,c,scope=None):
    pred=sorted(set(int(t) for t in pred if 0<t<c['frames']))
    truth=c['hard'];inside=lambda t:any(a*FPS<=t<=b*FPS for a,b in scope) if scope is not None else True
    eligible=[t for t in truth if inside(t)]
    trans=c['transitions'];matches,unmatched,missed=one_to_one(pred,eligible,3);strict,_,_=one_to_one(pred,eligible,1)
    transition_event=[p for p in unmatched if any(a-3<=p<=b+3 for a,b in trans)]
    fp=[p for p in unmatched if p not in transition_event]
    transition_hit=sum(any(a-3<=p<=b+3 for p in transition_event) for a,b in trans)
    return dict(predicted_frames=pred,hard_hits=len(matches),strict_hits=len(strict),hard_truth=len(truth),
        sampled_hard_truth=len(eligible),unsampled_hard_truth=len(truth)-len(eligible),hard_misses=missed,
        hard_false=fp,matched=matches,transition_count=len(trans),transition_hits=transition_hit,
        transition_event_frames=transition_event,edited_work=bool(truth or trans),detector_positive=bool(pred),
        genuine_event_found=bool(matches or transition_hit),scope=scope)


def summarize(rows,variant):
    rows=[r['methods'][variant] for r in rows if r['methods'].get(variant,{}).get('available')]
    ed=[r for r in rows if r['edited_work']];raw=[r for r in rows if not r['edited_work']]
    hit=sum(r['hard_hits'] for r in rows);false=sum(len(r['hard_false']) for r in rows);truth=sum(r['sampled_hard_truth'] for r in rows)
    errors=[p[2]/FPS*1000 for r in rows for p in r['matched']]
    return dict(cases=len(rows),hard_hits=hit,sampled_hard_truth=truth,full_hard_truth=sum(r['hard_truth'] for r in rows),
        hard_false=false,hard_recall=round(hit/truth,4) if truth else None,
        hard_precision=round(hit/(hit+false),4) if hit+false else None,
        strict_hits=sum(r['strict_hits'] for r in rows),median_timing_error_ms=round(statistics.median(errors),2) if errors else None,
        transition_hits=sum(r['transition_hits'] for r in rows),transition_truth=sum(r['transition_count'] for r in rows),
        edited_works=len(ed),raw_works=len(raw),edited_abstain=sum(not r['detector_positive'] for r in ed),
        false_raw_admits=sum(r['detector_positive'] for r in raw),edited_with_genuine_event=sum(r['genuine_event_found'] for r in ed),
        unsampled_hard_truth=sum(r['unsampled_hard_truth'] for r in rows),wall_seconds=round(sum(r['seconds'] for r in rows),3))


def run(output):
    m=controls();started=time.monotonic()
    os.environ.setdefault('EDITOR_AI','off');os.environ['EDITOR_SCENES']='off'
    os.environ.setdefault('HF_HUB_OFFLINE','1');os.environ.setdefault('TRANSFORMERS_OFFLINE','1')
    sys.path.insert(0,str(ROOT));cv2.setNumThreads(2)
    import editor_ai as editor
    from studio.curated_references import windows
    ffmpeg=editor.FFMPEG;ffprobe=editor.FFPROBE
    try:
        import scenedetect
        from scenedetect import detect,AdaptiveDetector,ContentDetector
        if scenedetect.__version__!='0.6.7.1':raise RuntimeError('Wrong pinned PySceneDetect version')
        scene_version=scenedetect.__version__
    except ImportError:
        scene_version=None
    rows=[]
    with tempfile.TemporaryDirectory(prefix='silent-cut-controls-') as td:
        for case in m['calibration']+m['held_out']:
            path=Path(td)/(case['id']+'.mp4');duration=encode(case,path,ffmpeg,ffprobe)
            results={};truth=case['frames']/FPS
            def test(name,fn,scope=None):
                b=time.monotonic()
                try:
                    p=fn();result=assess(p,case,scope);result.update(available=True,seconds=round(time.monotonic()-b,4));results[name]=result
                except Exception as exc:
                    results[name]=dict(available=False,error=type(exc).__name__+': '+str(exc)[:160],seconds=round(time.monotonic()-b,4))
            def hist():
                r=editor.measure_clip(str(path),max_sec=duration,visual_only=True)
                if not r:raise ValueError('Actual histogram measurement absent')
                return [round(t*FPS) for t in r['_cuts']]
            scope=windows(truth)
            def sparse():
                result=[]
                for a,b in scope:
                    r=editor.measure_clip(str(path),max_sec=b-a,start_sec=a,visual_only=True)
                    if not r:raise ValueError('Actual sparse histogram measurement absent')
                    result.extend(round((a+t)*FPS) for t in r['_cuts'])
                return result
            test('actual_hist10',hist)
            test('actual_sparse_curated',sparse,scope)
            test('actual_dense30',lambda:[round(t*FPS) for t in editor._dense_cuts(str(path),duration)])
            if scene_version:
                def psd(det):return [a.get_frames() for a,_ in detect(str(path),det)[1:]]
                test('scenedetect_adaptive15',lambda:psd(AdaptiveDetector(adaptive_threshold=3.0,min_scene_len=15)))
                test('scenedetect_adaptive3',lambda:psd(AdaptiveDetector(adaptive_threshold=3.0,min_scene_len=3)))
                test('scenedetect_content15',lambda:psd(ContentDetector(threshold=27.0,min_scene_len=15)))
                test('scenedetect_content3',lambda:psd(ContentDetector(threshold=27.0,min_scene_len=3)))
            def scdet():
                p=subprocess.run([ffmpeg,'-hide_banner','-v','info','-nostdin','-threads','2','-i',str(path),'-an',
                    '-vf','scdet=t=10,metadata=print:key=lavfi.scd.time','-f','null','-'],capture_output=True,timeout=60,check=True,text=True)
                return [round(float(x)*FPS) for x in re.findall(r'lavfi\.scd\.time=([0-9.]+)',p.stderr)]
            test('ffmpeg_scdet10',scdet)
            rows.append(dict(id=case['id'],split=case['split'],description=case['desc'],duration=duration,truth_frames=case['hard'],truth_transitions=case['transitions'],
                encoded_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),methods=results))
            path.unlink()
            print(case['id'],{name:(r.get('hard_hits'),len(r.get('hard_false',[])),r.get('detector_positive')) if r.get('available') else r.get('error') for name,r in results.items()},flush=True)
    report=dict(schema=1,preregistration_sha256=MANIFEST_SHA,source_commit='1a5e260eaf7f36b1091d25d46c3a424415dba762',  # pragma: allowlist secret
        source_scope='synthetic silent controls only; no human creative quality/real-world cut performance claim',
        ffmpeg_version=subprocess.check_output([ffmpeg,'-version'],text=True).splitlines()[0],opencv=cv2.__version__,numpy=np.__version__,scenedetect=scene_version,
        wall_seconds=round(time.monotonic()-started,3),max_process_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        max_child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,raw_media_retained=0,rows=rows,
        _hash_note='Public source digests and synthetic encoded fixture hashes; pragma: allowlist secret')
    report['summary']={split:{v['id']:summarize([r for r in rows if r['split']==split],v['id']) for v in m['methods']} for split in ('calibration','held_out')}
    output.write_text(json.dumps(report,indent=2));print(json.dumps(report['summary'],indent=2))
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():raise SystemExit('Refuse to replace a prior result; use a new temporary report path')
    run(a.output)
