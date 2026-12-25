"""Private, visual-only ground-truth upscaling evaluation.

No pretrained model is shipped or fetched. Compare bounded decoded outputs
from a future rights-verified challenger against the *same* downsampled
original. Synthetic controls detect obvious regressions, not authentic
facial identity preservation, new detail, temporal quality or human preference.
"""
import argparse
import hashlib
import json
import math
import time
import cv2
import numpy as np


METHODS = {"linear": cv2.INTER_LINEAR, "bicubic": cv2.INTER_CUBIC,
           "lanczos4": cv2.INTER_LANCZOS4}
MAX_PIXELS = 1920*1080


def image(x):
    arr=np.asarray(x)
    if (arr.ndim!=3 or arr.shape[2]!=3 or arr.dtype!=np.uint8
            or min(arr.shape[:2])<16 or arr.shape[0]*arr.shape[1]>MAX_PIXELS):
        raise ValueError("Expected bounded decoded BGR8 image")
    return arr


def fixture():
    """Deterministic original artwork: tiny lettering, lines and a face-like proxy."""
    w,h=512,384
    y,x=np.mgrid[:h,:w]
    img=np.stack([30+.17*x+.12*y, 70+.11*x+.08*y, 125-.07*x+.10*y],axis=-1).clip(0,255).astype(np.uint8)
    # Tiny glyph structures expose a local degradation that a whole-image
    # score may hide. They are original text, not logos or private material.
    cv2.rectangle(img,(16,16),(335,142),(228,228,228),-1)
    for k,(label,size) in enumerate((("EDIT 1080",1.3),("AbC 123 / 9:16",.75),
                                      ("fine letters 8oB6",.45),("0123456789",.36))):
        cv2.putText(img,label,(27,47+25*k),cv2.FONT_HERSHEY_SIMPLEX,size,
                    (25,25,25),1,cv2.LINE_AA)
    # A geometric portrait proxy gives known contour and facial-feature
    # locations. It is not a real person's face or an identity benchmark.
    cv2.rectangle(img,(348,12),(497,185),(193,176,139),-1)
    cv2.ellipse(img,(422,98),(48,69),0,0,360,(93,172,221),-1,cv2.LINE_AA)
    cv2.ellipse(img,(422,98),(48,69),0,180,360,(42,50,59),6,cv2.LINE_AA)
    for x0 in (404,440):
        cv2.ellipse(img,(x0,91),(11,6),0,0,360,(220,235,240),-1,cv2.LINE_AA)
        cv2.circle(img,(x0,91),4,(27,43,53),-1,cv2.LINE_AA)
    cv2.line(img,(425,97),(417,119),(63,124,170),2,cv2.LINE_AA)
    cv2.ellipse(img,(421,133),(17,8),0,12,168,(55,69,164),2,cv2.LINE_AA)
    # A set of architectural line patterns separates line ringing, aliasing,
    # and lost edges from perceived sharpening.
    for i in range(10):
        x0=22+31*i
        cv2.line(img,(x0,173),(x0+65,361),(27,203,215),1+i%3,cv2.LINE_AA)
        cv2.line(img,(x0,182),(x0+75,356),(32,34,40),1,cv2.LINE_AA)
    cv2.rectangle(img,(350,202),(495,360),(224,221,210),-1)
    # An intentional sub-pixel pattern at reduced resolution must not be
    # treated as evidence of recoverable real detail.
    yy,xx=np.mgrid[0:146,0:132]
    check=((xx//2+yy//3)%2)*80
    patch=(136+check+18*np.sin(xx/5.)).astype(np.uint8)
    img[207:353,355:487]=patch[...,None]
    return img, {"text": (16,16,336,143), "face_proxy": (348,12,498,186),
                 "architectural_edges": (12,159,344,364), "fine_texture": (350,202,496,361)}


def degrade(original,scale,kind):
    src=image(original)
    h,w=src.shape[:2]
    if type(scale) is not int or scale not in (2,4) or h%scale or w%scale or min(h,w)//scale<16:
        raise ValueError("Choose exact integer scale 2 or 4")
    if kind not in ("area","blur_jpeg"):
        raise ValueError("Unknown fixed degradation")
    src=cv2.GaussianBlur(src,(5,5),.9) if kind=="blur_jpeg" else src
    lr=cv2.resize(src,(w//scale,h//scale),interpolation=cv2.INTER_AREA)
    if kind=="blur_jpeg":
        ok,raw=cv2.imencode(".jpg",lr,[cv2.IMWRITE_JPEG_QUALITY,55])
        if not ok:
            raise RuntimeError("Visual compression control failed")
        lr=cv2.imdecode(raw,cv2.IMREAD_COLOR)
    return image(lr)


def baseline(lr,scale,method):
    src=image(lr)
    h,w=src.shape[:2]
    if type(scale) is not int or scale not in (2,4) or method not in METHODS or h*w*scale**2>MAX_PIXELS:
        raise ValueError("Invalid bounded upscale request")
    return image(cv2.resize(src,(w*scale,h*scale),interpolation=METHODS[method]))


def tiled_baseline(lr,scale,method,tile=32,pad=4):
    src=image(lr)
    h,w=src.shape[:2]
    if type(tile) is not int or type(pad) is not int or not 16<=tile<=256 or not 0<=pad<=32:
        raise ValueError("Invalid tile geometry")
    if type(scale) is not int or scale not in (2,4) or method not in METHODS or h*w*scale**2>MAX_PIXELS:
        raise ValueError("Invalid bounded upscale request")
    out=np.empty((h*scale,w*scale,3),np.uint8)
    for y in range(0,h,tile):
        for x in range(0,w,tile):
            z,k=min(h,y+tile),min(w,x+tile)
            a,b=max(0,y-pad),max(0,x-pad)
            c,d=min(h,z+pad),min(w,k+pad)
            # Tiny edge tiles are valid even if smaller than 16 pixels; the
            # original/padded input is already bounded and verified.
            buf=cv2.resize(src[a:c,b:d],((d-b)*scale,(c-a)*scale),interpolation=METHODS[method])
            out[y*scale:z*scale,x*scale:k*scale]=buf[(y-a)*scale:(z-a)*scale,(x-b)*scale:(k-b)*scale]
    return out


def matching(original,result):
    a,b=image(original),image(result)
    if a.shape!=b.shape:
        raise ValueError("Candidate changed dimensions, crop or sample correspondence")
    return a,b


def fidelity(original,result):
    a,b=matching(original,result)
    dif=a.astype(np.float32)-b.astype(np.float32)
    mse=float(np.mean(dif*dif))
    mae=float(np.mean(np.abs(dif)))
    # An exact match has unbounded PSNR. Encode explicitly instead of an
    # arbitrary value or nonstandard JSON Infinity.
    psnr=None if mse==0 else float(10*math.log10(255**2/mse))
    g=cv2.cvtColor(a,cv2.COLOR_BGR2GRAY).astype(np.float64)/255
    v=cv2.cvtColor(b,cv2.COLOR_BGR2GRAY).astype(np.float64)/255
    blur=lambda k:cv2.GaussianBlur(k,(11,11),1.5)
    mg,mv=blur(g),blur(v)
    vg=np.maximum(0,blur(g*g)-mg*mg);vv=np.maximum(0,blur(v*v)-mv*mv)
    cov=blur(g*v)-mg*mv
    ssim=float(np.mean((2*mg*mv+.01**2)*(2*cov+.03**2)/
                       ((mg*mg+mv*mv+.01**2)*(vg+vv+.03**2))))
    eg,ev=[cv2.Canny(k,50,110)>0 for k in (cv2.cvtColor(a,cv2.COLOR_BGR2GRAY),cv2.cvtColor(b,cv2.COLOR_BGR2GRAY))]
    kernel=np.ones((3,3),np.uint8)
    near_g=cv2.dilate(eg.astype(np.uint8),kernel)>0
    near_v=cv2.dilate(ev.astype(np.uint8),kernel)>0
    recall=float((eg&near_v).sum()/eg.sum()) if eg.any() else None
    precision=float((ev&near_g).sum()/ev.sum()) if ev.any() else (0. if eg.any() else None)
    if recall is not None and precision is not None:
        f1=2*recall*precision/max(1e-12,recall+precision)
    elif ev.any() or eg.any():
        f1=0.
    else:
        f1=None  # no edges, not evidence of winning
    return dict(mae=mae,psnr_db=psnr,exact_match=(mse==0),luma_ssim=1. if mse==0 else float(np.clip(ssim,-1,1)),
                edge_recall=recall,edge_precision=precision,edge_f1=f1)


def regions(original,result,rectangles):
    a,b=matching(original,result)
    h,w=a.shape[:2]
    values={}
    for name,box in rectangles.items():
        if not isinstance(name,str) or len(box)!=4 or any(type(v) is not int for v in box):
            raise ValueError("Invalid measured region")
        x0,y0,x1,y1=box
        if not 0<=x0<=x1-16<=w-16 or not 0<=y0<=y1-16<=h-16:
            raise ValueError("Region must correspond to original pixels")
        values[name]=fidelity(a[y0:y1,x0:x1],b[y0:y1,x0:x1])
    return values


def tiled_seams(full,tiled,tile,scale):
    """Same-method whole versus tiled image; do not penalize actual scene edges."""
    a,b=matching(full,tiled)
    if type(tile) is not int or not 16<=tile<=256 or type(scale) is not int or scale not in (2,4):
        raise ValueError("Invalid tile geometry")
    step=tile*scale;h,w=a.shape[:2]
    mask=np.zeros((h,w),bool)
    for x in range(step,w,step): mask[:,max(0,x-3):min(w,x+3)]=True
    for y in range(step,h,step): mask[max(0,y-3):min(h,y+3),:]=True
    err=np.abs(a.astype(np.float32)-b.astype(np.float32)).mean(2)
    return dict(full_tile_mae=float(err.mean()), seam_band_mae=float(err[mask].mean()) if mask.any() else None,
                nonseam_mae=float(err[~mask].mean()) if (~mask).any() else None,
                seam_pixels=int(mask.sum()), max_absolute_difference=int(np.max(np.abs(a.astype(np.int16)-b.astype(np.int16)))))


def compare(original,result,rectangles,tiled=None,tile=32,scale=4):
    """Measure precomputed image outputs only. No model or arbitrary code loader."""
    record=dict(overall=fidelity(original,result),regions=regions(original,result,rectangles),
                output_sha256=hashlib.sha256(image(result).tobytes()).hexdigest())
    if tiled is not None:
        record["seams"]=tiled_seams(result,tiled,tile,scale)
    return record


def probe():
    cv2.setNumThreads(1)
    original,rect=fixture()
    results=[]
    for scale in (2,4):
        for kind in ("area","blur_jpeg"):
            lr=degrade(original,scale,kind)
            row=dict(scale=scale,degradation=kind,input_sha256=hashlib.sha256(lr.tobytes()).hexdigest(),
                     methods={})
            for name in METHODS:
                start=time.perf_counter()
                full=baseline(lr,scale,name)
                elapsed=time.perf_counter()-start
                padded=tiled_baseline(lr,scale,name,32,4)
                row["methods"][name]=compare(original,full,rect,padded,32,scale)
                row["methods"][name]["seconds"]=round(elapsed,6)
            # Negative tile controls demonstrate measurable edge artifacts when
            # a context-dependent filter is naively stitched independently.
            row["lanczos_without_overlap"]=tiled_seams(baseline(lr,scale,"lanczos4"),
                                         tiled_baseline(lr,scale,"lanczos4",32,0),32,scale)
            results.append(row)
    report=dict(scope="constructed visual controls; not natural footage, identity, or human preference",
                original_sha256=hashlib.sha256(original.tobytes()).hexdigest(),cases=results,
                realesrgan=dict(status="not evaluated: exact pretrained weight rights and digest not verified"),
                selected="existing renderer unchanged")
    try:
        import resource
        import sys
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        report["process_peak_rss_bytes"]=int(rss*(1 if sys.platform=="darwin" else 1024))
    except (ImportError,AttributeError):
        report["process_peak_rss_bytes"]=None
    return report


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print(json.dumps(probe(),allow_nan=False))
