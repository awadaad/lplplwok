"""Visual-only omitted-frame holdout using independently generated, decoded originals."""
import argparse
import contextlib
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np

W,H=320,192


def texture(rng,w,h):
    arr=rng.integers(30,200,(h,w,3),dtype=np.uint8)
    arr=cv2.GaussianBlur(arr,(0,0),1.1)
    for _ in range(65):
        x,y=int(rng.integers(0,w)),int(rng.integers(0,h))
        cv2.circle(arr,(x,y),int(rng.integers(2,9)),tuple(int(v) for v in rng.integers(30,230,3)),-1)
    return arr


def patch(scene,labels,tile,x,y,ident,round_shape=False):
    h,w=tile.shape[:2];mask=np.full((h,w),255,np.uint8)
    if round_shape:
        mask.fill(0);cv2.ellipse(mask,(w//2,h//2),(w//2-1,h//2-1),0,0,360,255,-1)
    xx,yy=int(x),int(y);roi=scene[yy:yy+h,xx:xx+w];region=labels[yy:yy+h,xx:xx+w]
    roi[mask>0]=tile[mask>0];region[mask>0]=ident


def decoded(frame):
    ok,raw=cv2.imencode('.png',frame)
    if not ok:raise RuntimeError('PNG encoding failed')
    out=cv2.imdecode(raw,cv2.IMREAD_COLOR)
    if out is None or not np.array_equal(out,frame):raise RuntimeError('PNG decoding failed')
    return out


def triplets():
    for kind in ('camera-pan','foreground-motion','crossing-occluders','rotation-detail','acceleration-thin'):
        for variant in range(6):
            rng=np.random.default_rng(10891+variant);bg=texture(rng,W+80,H+44)
            tile1=texture(rng,66,58)
            cv2.rectangle(tile1,(3,3),(62,54),(35,205,234),3)
            cv2.putText(tile1,'A7',(10,38),cv2.FONT_HERSHEY_SIMPLEX,.9,(250,250,250),2,cv2.LINE_AA)
            tile2=texture(rng,80,72)
            cv2.rectangle(tile2,(3,3),(76,68),(220,52,30),3)
            cv2.putText(tile2,'Q',(18,54),cv2.FONT_HERSHEY_SIMPLEX,1.3,(255,255,255),3,cv2.LINE_AA)
            images=[];labels=[]
            # Independently generate each native time, not an interpolated truth.
            for i in range(3):
                shift=(4+2*variant)*i if kind=='camera-pan' else 0
                scene=bg[12:12+H,shift:shift+W].copy();lab=np.zeros((H,W),np.uint8)
                if kind=='foreground-motion':patch(scene,lab,tile1,54+(8+2*variant)*i,56+2*i,1,True)
                elif kind=='crossing-occluders':
                    patch(scene,lab,tile1,67+(9+variant)*i,52,1)
                    patch(scene,lab,tile2,148-(10+variant)*i,63,2,True)
                elif kind=='rotation-detail':
                    mat=cv2.getRotationMatrix2D((33,29),(.5*variant+7)*i,1.0)
                    rotated=cv2.warpAffine(tile1,mat,(66,58),borderMode=cv2.BORDER_REFLECT)
                    patch(scene,lab,rotated,105+variant*i,66,1,True)
                elif kind=='acceleration-thin':
                    x=44+(4+variant)*i*i;patch(scene,lab,tile1,x,80-2*i*i,1,True)
                    cv2.line(scene,(x-8,20),(x+18,75),(235,215,35),2,cv2.LINE_AA)
                    cv2.line(lab,(x-8,20),(x+18,75),3,2)
                images.append(decoded(scene));labels.append(lab)
            a,truth,b=images
            motion=np.max(np.maximum(cv2.absdiff(a,truth),cv2.absdiff(b,truth)),axis=2)>12
            occlusion=(labels[0]!=labels[1])|(labels[2]!=labels[1])
            yield kind,variant,a,truth,b,motion,occlusion


def score(pred,truth,motion,occlusion):
    err=cv2.absdiff(pred,truth).astype(np.float32);mse=float(np.square(err).mean())
    return dict(mae=float(err.mean()),psnr_db=min(99.,10*math.log10(255**2/max(mse,1e-8))),
                motion_mae=float(err[motion].mean()) if motion.any() else None,
                occlusion_mae=float(err[occlusion].mean()) if occlusion.any() else None)


def grouped(rows):
    result={}
    for name in ('all',*sorted({r['case'] for r in rows})):
        s=[r for r in rows if name=='all' or r['case']==name]
        d=dict(pairs=len(s),valid=sum(r.get('mae') is not None for r in s),continuity_guarded=sum(not r['same_scene'] for r in s))
        for k in ('mae','psnr_db','motion_mae','occlusion_mae','latency_s'):
            vals=[r[k] for r in s if r.get(k) is not None];d[k]=float(np.mean(vals)) if vals else None
        vals=[r['latency_s'] for r in s if r.get('latency_s') is not None]
        d['p95_latency_s']=float(np.percentile(vals,95)) if vals else None;result[name]=d
    return result


def peak_rss_mib():
    try:
        import resource
        divisor=1024**2 if sys.platform=='darwin' else 1024
        return dict(python=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/divisor,
                    largest_child=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss/divisor)
    except (ImportError,OSError):return None


def evaluate(method,work):
    import editor_ai as e
    rows=[];fixture=hashlib.sha256();begin=time.perf_counter();rife_ready=method!='rife' or e.rife_setup()
    for kind,index,a,truth,b,motion,occlusion in triplets():
        for f in (a,truth,b):fixture.update(f.tobytes())
        row=dict(case=kind,variant=index,same_scene=e._same_temporal_scene(a,b),mae=None)
        clock=time.perf_counter()
        if method=='hold':pred=a
        elif method=='blend':pred=cv2.addWeighted(a,.5,b,.5,0)
        elif method=='dis':pred=e.flow_interp(a,b,.5,{})
        elif method=='dis-hq':pred=e.flow_interp2(a,b,.5,{})
        elif rife_ready and e.rife_setup():
            state=e._RIFE
            try:
                seq=e._rife_run_images(state['exe'],state['model'],[a,b],2,work,120,state['device'])
                pred=seq[1] if seq is not None and e._rife_assets_unchanged(state['assets']) else None
            except (OSError,ValueError,RuntimeError,subprocess.SubprocessError,cv2.error):pred=None
        else:pred=None
        if pred is not None:
            row['latency_s']=time.perf_counter()-clock;row.update(score(pred,truth,motion,occlusion))
        rows.append(row)
    left=np.full((H,W,3),20,np.uint8);right=np.full((H,W,3),230,np.uint8)
    hard_cut={'guard':not e._same_temporal_scene(left,right)}
    if method in ('dis','dis-hq'):
        fn=e.flow_interp if method=='dis' else e.flow_interp2
        hard_cut['exact_nearest_endpoints']=bool(np.array_equal(fn(left,right,.25,{}),left) and np.array_equal(fn(left,right,.75,{}),right))
    return dict(method=method,fixture_sha256=fixture.hexdigest(),opencv=cv2.__version__,threads=cv2.getNumThreads(),
                dimensions=[W,H],elapsed_s=time.perf_counter()-begin,peak_rss_mib=peak_rss_mib(),
                rife_ready=rife_ready if method=='rife' else None,hard_cut_control=hard_cut,
                groups=grouped(rows),pairs=rows,status='measured' if all(r.get('mae') is not None for r in rows) else 'unavailable_or_partial')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--method',choices=('hold','blend','dis','dis-hq','rife'),default='dis-hq');args=ap.parse_args()
    cv2.setNumThreads(2)
    with tempfile.TemporaryDirectory(prefix='editor-interpolation-') as temp:
        os.environ['EDITOR_DATA']=temp
        if args.method!='rife':os.environ['EDITOR_RIFE']='off'
        os.environ.update(EDITOR_AI='off',EDITOR_VISION='off',EDITOR_POSE='off',EDITOR_MATTE='off')
        with contextlib.redirect_stdout(sys.stderr):report=evaluate(args.method,Path(temp))
        print(json.dumps(report,indent=2,allow_nan=False))


if __name__=='__main__':main()
