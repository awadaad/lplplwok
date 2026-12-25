"""One fixed four-picture sample of a licensed public editorial benchmark.

Read exact individual EXR picture objects only. No audio, movie, archive,
model or alternate provider; budget enforced before a request is attempted.
All complete source bytes are temporarily validated and deleted per picture.
Visualized downscaled images are for geometry inspection only, never grading
quality. This is separate partial evidence, not a measured reference import.
"""
import argparse
import hashlib
import json
from pathlib import Path
import os
import subprocess
import tempfile
import time

import requests
import numpy as np

MANIFEST=Path(__file__).with_name('editorial_boundary_preregister.json')
PIN='e301e093167965b1eee0a9393c00f394e3b04e9797089842385774b6e540357f'  # pragma: allowlist secret
CAP=256*1024*1024
FRAMES=(511,512,916,917)


def frozen():
    raw=MANIFEST.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=PIN:raise ValueError('Frozen verified metadata changed')
    m=json.loads(raw);rows=m['frames'];intervals=m['intervals']
    boundaries=[r['start'] for a,r in zip(intervals,intervals[1:]) if a['source']!=r['source']]
    if (len(intervals)!=39 or len(boundaries)!=38 or boundaries[:2]!=[512,917] or
        sum(x['duration'] for x in intervals)!=13777 or any(b['start']!=a['start']+a['duration'] for a,b in zip(intervals,intervals[1:])) or
        tuple(r['frame'] for r in rows)!=FRAMES or m['selection']['max_bytes']!=CAP or sum(r['bytes'] for r in rows)!=m['selection']['planned_bytes'] or sum(r['bytes'] for r in rows)>CAP):
        raise ValueError('Wrong frozen sample/range/coverage')
    for r in rows:
        f=r['frame'];expected=f'https://s3.amazonaws.com/download.opencontent.netflix.com/sparks/SPARKS_4K_P3_PQ_4000nits_EXR/SPARKS_P3_PQ_4000nit_{f:05d}.exr'
        if r['url']!=expected or r['bytes']!=53119100 or r['object_type']!='binary/octet-stream' or not r['etag'].startswith('"'):
            raise ValueError('Unexpected approved exact image object')
    return m


def preview(path):
    # HDR P3/PQ picture master; same display transform across all four frames.
    # For geometry only, not a measured color or quality judgement. Reduce image
    # in PQ code values before visualizing; avoid pretending full HDR fidelity.
    os.environ.setdefault('OPENCV_IO_ENABLE_OPENEXR','1')
    import cv2
    cv2.setNumThreads(2)
    rgb=cv2.imread(str(path),cv2.IMREAD_UNCHANGED)
    if rgb is None or rgb.shape!=(2160,4096,3) or rgb.dtype!=np.float32 or not np.isfinite(rgb).all():
        raise ValueError('Unexpected or invalid exact EXR image decode')
    metadata=dict(width=4096,height=2160,dtype=str(rgb.dtype),channels=3,original_min=float(rgb.min()),original_max=float(rgb.max()))
    x=np.clip(cv2.resize(rgb,(640,338),interpolation=cv2.INTER_AREA)[...,::-1],0,1)
    del rgb
    # SMPTE ST 2084 PQ EOTF then P3 D65-to-Rec709 RGB conversion. Simple
    # fixed luminance compression for human-readable geometry, not an HDR
    # mastering or grade comparison pipeline.
    m1=2610/16384;m2=2523/32;c1=3424/4096;c2=2413/128;c3=2392/128
    p=np.power(x,1/m2);light=np.power(np.maximum(p-c1,0)/np.maximum(c2-c3*p,1e-6),1/m1)*50.
    matrix=np.array([[1.224745,-.224904,0.],[-.042058,1.042081,0.],[-.019642,-.078655,1.098537]],np.float32)
    rgb=np.maximum(light @ matrix.T,0);y=rgb@np.array([.2126,.7152,.0722],np.float32)
    rgb=np.clip(rgb/(1+y[...,None]),0,1);srgb=np.where(rgb<=.0031308,12.92*rgb,1.055*np.power(rgb,1/2.4)-.055)
    display=np.ascontiguousarray(np.rint(srgb[...,::-1]*255).astype(np.uint8));metadata['visualization']='Fixed approximate display of PQ P3 D65: downscale in source code domain, PQ EOTF, P3D65->Rec709, simple luminance compression and sRGB; geometry inspection only'
    return display,metadata


def retrieve(output_dir):
    m=frozen();output_dir.mkdir(parents=False,exist_ok=False)
    reserved=0;received=0;rows=[];begin=time.monotonic()
    os.environ.setdefault('OPENCV_IO_ENABLE_OPENEXR','1')
    import cv2
    with tempfile.TemporaryDirectory(prefix='sparks-exact-exr-') as td:
        for r in m['frames']:
            frame=r['frame'];path=Path(td)/f'{frame:05d}.exr';entry=dict(frame=frame,url=r['url'],expected_bytes=r['bytes'],expected_etag=r['etag'],actual_bytes=0,status='unavailable')
            if reserved+r['bytes']>CAP:raise ValueError('Frozen media budget exhausted')
            reserved+=r['bytes'];t=time.monotonic();h=hashlib.sha256();n=0
            try:
                with requests.get(r['url'],headers={'If-Match':r['etag'],'Accept-Encoding':'identity','User-Agent':'EditorAI Research / authorized picture-only editorial validation'},stream=True,timeout=(25,35),allow_redirects=False) as response:
                    entry['http_status']=response.status_code;entry['actual_etag']=response.headers.get('ETag');entry['content_type']=response.headers.get('Content-Type')
                    if response.status_code!=200 or response.headers.get('ETag')!=r['etag'] or response.headers.get('Content-Type','').split(';')[0]!=r['object_type'] or int(response.headers.get('Content-Length','-1'))!=r['bytes']:
                        raise ValueError('Exact response/ETag/size/type mismatch; refuse payload')
                    chunks=response.iter_content(1024*1024);first=next(chunks)
                    if len(first)<4 or first[:4]!=b'\x76\x2f\x31\x01':
                        n+=len(first);received+=len(first);entry['actual_bytes']=n
                        raise ValueError('Not a valid standalone OpenEXR picture header')
                    import itertools
                    with path.open('wb') as f:
                        for b in itertools.chain((first,),chunks):
                            n+=len(b);received+=len(b);entry['actual_bytes']=n
                            if n>r['bytes'] or received>CAP or time.monotonic()-t>180:raise ValueError('Image byte or wall budget exceeded')
                            h.update(b);f.write(b)
                if n!=r['bytes'] or path.stat().st_size!=r['bytes']:raise ValueError('Incomplete exact pinned image')
                entry['sha256']=h.hexdigest()
                probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_name,codec_type,width,height','-of','json',str(path)],timeout=30))
                if probe.get('streams')!=[dict(codec_name='exr',codec_type='video',width=4096,height=2160)]:raise ValueError('Not an exact one-stream 4K standalone picture')
                entry['probe']=probe
                image,details=preview(path);entry['image']=details
                cv2.putText(image,f'Exact frame {frame}',(10,25),cv2.FONT_HERSHEY_SIMPLEX,.7,(255,255,255),2,cv2.LINE_AA)
                out=output_dir/f'preview-{frame:05d}.png'
                if not cv2.imwrite(str(out),image):raise ValueError('Could not write temporary visualization')
                entry['preview_sha256']=hashlib.sha256(out.read_bytes()).hexdigest();entry['status']='complete_verified_picture'
            except Exception as e:
                entry['error']=type(e).__name__+': '+str(e)[:200]
            finally:
                path.unlink(missing_ok=True);entry['seconds']=round(time.monotonic()-t,3);rows.append(entry);print(json.dumps(entry),flush=True)
            if entry.get('http_status') in (401,403,429):break # no alternate or retry
    report=dict(schema=1,prereg_sha256=PIN,rows=rows,reserved_bytes=reserved,received_bytes=received,cap_bytes=CAP,
                wall_seconds=round(time.monotonic()-begin,3),raw_picture_bytes_retained=0,scope='Partial structural sample only; not a measured edit reference or human preference benchmark; no audio.')
    (output_dir/'result.json').write_text(json.dumps(report,indent=2));print('RESULT',json.dumps(report),flush=True)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--temporary-review-dir',type=Path,required=True);a=p.parse_args();retrieve(a.temporary_review_dir)
