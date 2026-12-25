"""Paired, visual-only alpha-edge controls for the optional GLSL prototype.

From repository root: python -m evaluation.gpu_compositor_probe [--gl] [--profile]
No media, recording, driver download, or external model is used.
"""
import argparse
import json
import math
import statistics
import time

import cv2
import numpy as np

from studio.gpu_compositor import Layer,LayerCompositor,cpu_composite,opaque_layer


def old_card_blend(background,layer):
    """The opaque zero-border color warp and second mask multiply from fx_card."""
    h,w=background.shape[:2]
    card=cv2.warpPerspective(layer.bgra[...,:3],layer.transform,(w,h),
                             flags=cv2.INTER_LINEAR,borderValue=(0,0,0))
    mask=cv2.warpPerspective(layer.bgra[...,3],layer.transform,(w,h))
    alpha=mask.astype(np.float32)[...,None]/255
    return (background*(1-alpha)+card*alpha).astype(np.uint8)


def minimal_card_fix(background,layer):
    """Proposed minimal CPU correction: do not multiply premultiplied color twice."""
    h,w=background.shape[:2]
    card=cv2.warpPerspective(layer.bgra[...,:3],layer.transform,(w,h),
                             flags=cv2.INTER_LINEAR,borderValue=(0,0,0))
    mask=cv2.warpPerspective(layer.bgra[...,3],layer.transform,(w,h))
    alpha=mask.astype(np.float32)[...,None]/255
    return np.clip(background*(1-alpha)+card,0,255).astype(np.uint8)


def reference(background,layers):
    """Independent double-precision four-source-pixel reference in BGR samples.

    Unlike the GPU and OpenCV, evaluate each source point's tent-kernel
    contribution explicitly; round the compositing result after each layer.
    """
    h,w=background.shape[:2]
    yy,xx=np.indices((h,w),dtype=np.float64)
    coords=np.stack((xx,yy,np.ones_like(xx)),axis=-1)
    out=background.copy()
    for layer in layers:
        point=coords@np.linalg.inv(layer.transform).T
        sx,sy=point[...,0]/point[...,2],point[...,1]/point[...,2]
        ix,iy=np.floor(sx).astype(np.int32),np.floor(sy).astype(np.int32)
        sh,sw=layer.bgra.shape[:2]
        premul=np.zeros((h,w,3),np.float64)
        coverage=np.zeros((h,w),np.float64)
        for dx,dy in ((0,0),(1,0),(0,1),(1,1)):
            x,y=ix+dx,iy+dy
            valid=(x>=0)&(x<sw)&(y>=0)&(y<sh)
            weight=np.maximum(0,1-np.abs(sx-x))*np.maximum(0,1-np.abs(sy-y))*valid
            sample=layer.bgra[y.clip(0,sh-1),x.clip(0,sw-1)]
            contribution=weight*sample[...,3]/255*layer.opacity
            coverage+=contribution
            premul+=sample[...,:3]*contribution[...,None]
        out=np.rint(np.clip(premul+out*(1-coverage[...,None]),0,255)).astype(np.uint8)
    return out


def card_transform(w,h,t):
    # Reproduce fx_card's measured pilot camera geometry, without involving its
    # soundtrack, neural components or final decorative border.
    q=t
    angle=math.radians(-28+22*q)
    tilt=math.radians(8-6*q)
    cw,ch=w*.58,h*.58
    pts=np.array([[-cw/2,-ch/2,0],[cw/2,-ch/2,0],[cw/2,ch/2,0],[-cw/2,ch/2,0]])
    ry=np.array([[math.cos(angle),0,math.sin(angle)],[0,1,0],[-math.sin(angle),0,math.cos(angle)]])
    rx=np.array([[1,0,0],[0,math.cos(tilt),-math.sin(tilt)],[0,math.sin(tilt),math.cos(tilt)]])
    f=w*.75
    dst=np.float32([[w/2+f*x/(f+z),h/2+f*y/(f+z)] for x,y,z in pts@(rx@ry).T])
    return cv2.getPerspectiveTransform(np.float32([[0,0],[w,0],[w,h],[0,h]]),dst)


def metric(image,expected,mask=None):
    diff=np.abs(image.astype(np.int16)-expected.astype(np.int16))
    diff=diff if mask is None else diff[mask]
    return dict(mae=round(float(diff.mean()),5),max=int(diff.max()),
                over_2=int(np.count_nonzero(diff>2)))


def control(w,h):
    y,x=np.indices((h,w))
    # Asymmetric color fields and deliberately hidden saturated RGBA color
    # distinguish alpha errors from a flipped or channel-swapped image.
    background=np.stack((20+(x%61),35+(y%53),105+((x+2*y)%89)),axis=-1).astype(np.uint8)
    sh,sw=max(12,h//3),max(14,w//2)
    y,x=np.indices((sh,sw))
    radius=min(sw,sh)*.29
    disk=np.hypot(x-sw*.38,y-sh*.63)
    alpha=np.rint(np.clip((radius-disk+1.5)/3,0,1)*255).astype(np.uint8)
    fg=np.zeros((sh,sw,4),np.uint8)
    fg[...,:3]=(255,0,255) # intentionally irrelevant hidden RGB
    fg[alpha>0,:3]=(28,214,119)
    fg[...,3]=alpha
    # White bars serve as fine title strokes, one layer behind a translucent
    # mask. These are geometric marks, not a reconstruction of another edit.
    marks=np.zeros((max(12,sh//3),sw,4),np.uint8)
    marks[...,0:3]=(245,245,245)
    marks[2:4,2:-3,3]=255
    marks[6:8,5:sw//2,3]=170
    m1=np.array([[.91,-.12,w*.42],[.07,.96,h*.27],[.0002,-.00015,1.]])
    m2=np.array([[1.1,.06,w*.18],[-.04,1.0,h*.29],[0.,0.,1.]])
    return background,[Layer(marks,m2),Layer(fg,m1,.78)]


def eye_strip_control(compositor=None):
    """Three unbordered affine eye-strip panels, as in fx_eyestrip.

    Independently constructed picture band (no actual eyes/identity model).
    All paths receive exactly the same quantized BGR inputs and masks; keep
    the existing shadow treatment, and compare the edge operation alone.
    """
    w,h=320,192
    bh,bw=52,198
    y,x=np.indices((bh,bw))
    band=np.stack((166+x%83,130+y%101,90+(x+3*y)%144),axis=-1).astype(np.uint8)
    base=np.full((h,w,3),220,np.uint8)
    states={name:base.copy() for name in ['legacy','minimal_cpu','cpu','reference']+(['gl'] if compositor else [])}
    edge_union=np.zeros((h,w),bool)
    for k,(angle,dx,_) in enumerate(((-7,-.04,.55),(6,.04,.55),(0,0.,1.))):
        pixels=np.rint(band*.45+np.array((255,204,120))*.55).astype(np.uint8) if k<2 else band.copy()
        matrix=cv2.getRotationMatrix2D((bw/2,bh/2),angle+2*math.sin(.31*3+k),1.)
        matrix[0,2]+=w/2-bw/2+dx*w
        matrix[1,2]+=h/2-bh/2
        hom=np.vstack((matrix,[0,0,1.]))
        layer=opaque_layer(pixels,hom)
        warped=cv2.warpAffine(pixels.astype(np.float32),matrix,(w,h))
        mask=cv2.warpAffine(np.ones((bh,bw),np.float32),matrix,(w,h))
        edge_union|=(mask>0)&(mask<1.)
        shadow=cv2.GaussianBlur(mask,(0,0),12)[...,None]
        # All paths use the same opaque 8-bit background before each pass.
        for key,image in states.items():
            shaded=(image.astype(np.float32)*(1-.25*shadow)).astype(np.uint8)
            if key=='legacy':
                states[key]=(shaded*(1-mask[...,None])+warped*mask[...,None]).astype(np.uint8)
            elif key=='minimal_cpu':
                states[key]=np.clip(shaded*(1-mask[...,None])+warped,0,255).astype(np.uint8)
            elif key=='cpu':
                states[key]=cpu_composite(shaded,[layer])
            elif key=='reference':
                states[key]=reference(shaded,[layer])
            else:
                states[key]=compositor.render(shaded,[layer])
    exact=states.pop('reference')
    return dict(edge_pixels=int(edge_union.sum()),**{key:metric(image,exact,edge_union) for key,image in states.items()})


def _center(im):
    energy=im[...,0].astype(np.float64)
    y,x=np.indices(energy.shape)
    return np.array([(x*energy).sum(),(y*energy).sum()])/energy.sum()


def run(compositor=None):
    result={}
    for name,w,h in (("portrait",192,320),("square",240,240),("landscape",320,192)):
        # Same-color control has an independently known invariant: no dark
        # edge may appear when foreground and background match pointwise.
        bg=np.full((h,w,3),(232,180,117),np.uint8)
        layer=opaque_layer(bg,card_transform(w,h,.37))
        legacy=old_card_blend(bg,layer)
        corrected=cpu_composite(bg,[layer])
        mask=cv2.warpPerspective(layer.bgra[...,3],layer.transform,(w,h))
        edge=(mask>0)&(mask<255)
        row=dict(edge_pixels=int(edge.sum()),legacy_edge=metric(legacy,bg,edge),
                 minimal_cpu_edge=metric(minimal_card_fix(bg,layer),bg,edge),
                 cpu_edge=metric(corrected,bg,edge))
        if compositor is not None:
            row["gl_edge"]=metric(compositor.render(bg,[layer]),bg,edge)
        # Compare actual transformed colors against the independent reference.
        # This control includes two overlapping masks and nonuniform colors.
        bg,layers=control(w,h)
        expected=reference(bg,layers)
        row["cpu_mask"]=metric(cpu_composite(bg,layers),expected)
        if compositor is not None:
            actual=compositor.render(bg,layers)
            row["gl_mask"]=metric(actual,expected)
            row["shape"]=list(actual.shape)
        # Also evaluate the exact surrounding dark background/shadow and
        # anti-aliased white border of fx_card on a constructed colorful image.
        # The border can conceal the isolated blending defect, so report both.
        picture=np.indices((h,w))
        y,x=picture
        picture=np.stack((160+x%78,120+y%117,80+(x+3*y)%163),axis=-1).astype(np.uint8)
        transform=card_transform(w,h,.37)
        layer=opaque_layer(picture,transform)
        corners=cv2.perspectiveTransform(np.float32([[[0,0],[w,0],[w,h],[0,h]]]),transform)[0]
        shadow=np.zeros((h,w),np.uint8)
        cv2.fillConvexPoly(shadow,(corners+[w*.015,h*.03]).astype(np.int32),255)
        shadow=cv2.GaussianBlur(shadow,(0,0),w*.012).astype(np.float32)[...,None]/255
        backdrop=cv2.GaussianBlur(cv2.resize(picture,(w//8,h//8),interpolation=cv2.INTER_AREA),(0,0),3)
        backdrop=(cv2.resize(backdrop,(w,h))*.35).astype(np.uint8)
        backdrop=(backdrop.astype(np.float32)*(1-.75*shadow)).astype(np.uint8)
        def border(frame):
            cv2.polylines(frame,[corners.astype(np.int32)],True,(235,235,235),max(2,w//640),cv2.LINE_AA)
            return frame
        exact=border(reference(backdrop,[layer]))
        mask=cv2.warpPerspective(layer.bgra[...,3],transform,(w,h))
        edge=(mask>0)&(mask<255)
        row["card_with_border"]={
            "legacy":metric(border(old_card_blend(backdrop,layer)),exact,edge),
            "minimal_cpu":metric(border(minimal_card_fix(backdrop,layer)),exact,edge),
            "cpu":metric(border(cpu_composite(backdrop,[layer])),exact,edge)}
        if compositor is not None:
            row["card_with_border"]["gl"]=metric(border(compositor.render(backdrop,[layer])),exact,edge)
        result[name]=row

    # Animated horizontal movement of an off-center asymmetric, masked disk.
    # Measure per-frame center and actual displacement (not just one frame).
    w,h=160,240
    source=np.zeros((60,83,4),np.uint8)
    yy,xx=np.indices(source.shape[:2])
    source[...,:3]=(255,0,0)
    source[...,3]=np.rint(np.clip((17-np.hypot(xx-30,yy-39)+1.2)/2.4,0,1)*255)
    bg=np.zeros((h,w,3),np.uint8)
    targets=[];cpu_centers=[];gl_centers=[]
    for i in range(9):
        transform=np.array([[1.,0.,30+i*.375],[0.,1.,44.2+i*.125],[0.,0.,1.]])
        layer=Layer(source,transform)
        expected=reference(bg,[layer])
        targets.append(_center(expected))
        cpu_centers.append(_center(cpu_composite(bg,[layer])))
        if compositor is not None:
            gl_centers.append(_center(compositor.render(bg,[layer])))
    def motion(centers):
        a,b=np.asarray(centers),np.asarray(targets)
        return dict(max_center_error_px=round(float(np.max(np.linalg.norm(a-b,axis=1))),5),
                    max_step_error_px=round(float(np.max(np.linalg.norm(np.diff(a,axis=0)-np.diff(b,axis=0),axis=1))),5))
    result["eye_strip"]=eye_strip_control(compositor)
    result["motion"]={"cpu":motion(cpu_centers)}
    if gl_centers:
        result["motion"]["gl"]=motion(gl_centers)
    return result


def profile(compositor=None):
    h,w=1920,1080
    bg=np.full((h,w,3),(232,180,117),np.uint8)
    layer=opaque_layer(bg,card_transform(w,h,.37))
    fns={"legacy":lambda:old_card_blend(bg,layer),
         "minimal_cpu":lambda:minimal_card_fix(bg,layer),
         "cpu":lambda:cpu_composite(bg,[layer])}
    if compositor is not None:
        fns["gl"]=lambda:compositor.render(bg,[layer])
    report={}
    for key,fn in fns.items():
        fn() # warmup (context already created)
        elapsed=[]
        for _ in range(5):
            before=time.perf_counter()
            out=fn()
            elapsed.append((time.perf_counter()-before)*1000)
        assert out.shape==bg.shape
        report[key]=dict(median_ms=round(statistics.median(elapsed),2),
                         min_ms=round(min(elapsed),2),max_ms=round(max(elapsed),2))
    return dict(size=[w,h],one_opaque_layer=True,samples=5,includes_upload_readback=True,results=report)


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--gl",action="store_true")
    ap.add_argument("--backend",choices=["egl"],default=None)
    ap.add_argument("--profile",action="store_true")
    args=ap.parse_args()
    if args.gl:
        with LayerCompositor(enabled=True,backend=args.backend) as c:
            report=dict(backend=c.backend,quality=run(c))
            if args.profile:
                report["timing"]=profile(c)
    else:
        report=dict(quality=run())
        if args.profile:
            report["timing"]=profile()
    print(json.dumps(report,indent=2))
