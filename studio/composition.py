"""Small bounded animation tracks and a two-layer portrait composition."""
from bisect import bisect_right
from dataclasses import dataclass, replace
import math

import cv2
import numpy as np

from .timing import frame_counts

TRACK_FPS = 15
PANEL_RATIOS = {'medium': 1.1, 'wide': .8}


def ease(x, controls):
    """Invert the time coordinate of a cubic Bézier with a bounded bisection."""
    a, b, c, d = controls
    def cubic(u, p, q):
        v = 1-u
        return 3*v*v*u*p + 3*v*u*u*q + u**3
    lo, hi = 0., 1.
    for _ in range(22):
        mid = (lo + hi) / 2
        if cubic(mid, a, c) < x:
            lo = mid
        else:
            hi = mid
    return cubic((lo + hi)/2, b, d)


@dataclass(frozen=True)
class Track:
    keys: tuple
    low: float
    high: float
    controls: tuple = (.33, 0., .33, 1.)

    def __post_init__(self):
        if not (1 <= len(self.keys) <= 64 and len(self.controls) == 4
                and all(0 <= v <= 1 for v in self.controls)
                and math.isfinite(self.low) and math.isfinite(self.high)):
            raise ValueError('Invalid track bounds or controls')
        previous = -1.
        for t, value in self.keys:
            if not (math.isfinite(t) and t >= 0 and t > previous and self.low <= value <= self.high):
                raise ValueError('Key outside track or out of order')
            previous = t

    def sample(self, t):
        if not math.isfinite(t):
            raise ValueError('Invalid sample time')
        i = bisect_right(self.keys, t, key=lambda k: k[0])
        if i == 0:
            return self.keys[0][1]
        a, start = self.keys[i-1]
        if i == len(self.keys) or t == a:
            return start
        b, end = self.keys[i]
        return start + (end-start)*ease((t-a)/(b-a), self.controls)


@dataclass(frozen=True)
class Reveal:
    camera: Track
    aperture: Track
    panel_zoom: Track
    backdrop: Track
    ratio: float = PANEL_RATIOS['wide']

    @classmethod
    def at(cls, peak, duration):
        start = peak - min(.28, peak*.85)
        end = peak + min(.57, (duration-peak)*.9)
        hold = peak + .42*(end-peak)
        return cls(
            Track(((0.,1.), (start,1.04), (peak,1.13), (end,1.)), 1., 1.15),
            Track(((start,0.), (peak,1.), (hold,1.), (end,0.)), 0., 1.),
            Track(((start,1.36), (peak,1.), (end,1.1)), 1., 1.4),
            Track(((start,1.), (peak,.38), (hold,.44), (end,1.)), .3, 1.))

    def probes(self, fps, tau):
        """Map late opening, peak and hold to the tracker's existing source clock."""
        (start, _), (peak, _), (hold, _), _ = self.aperture.keys
        indices = [round(t*fps) for t in (peak-.25*(peak-start), peak, hold)]
        return [(i, round(float(tau[i])*TRACK_FPS)) for i in indices]

    def panel(self, output_size, source_size, t, cx, cy):
        """Return the exact source-to-foreground transform and strip height."""
        w, h = output_size
        sw, sh = source_size
        aperture = self.aperture.sample(t)
        # Open from the same full-height framing as the close view. The
        # edge moves inward only as the wide view makes room for it.
        height = min(h, round(w*self.ratio))
        half = round((h - aperture*(h-height))/2)
        wide = max(w/sw, height/sh)*self.panel_zoom.sample(t)
        tight = max(w/sw, h/sh)*self.camera.sample(t)
        scale = max(w/sw, 2*half/sh, tight + aperture*(wide-tight))
        x = np.clip(cx, w/(2*scale), sw-w/(2*scale))
        y = np.clip(cy, half/scale, sh-half/scale)
        transform = np.array([[scale,0,w/2-x*scale],[0,scale,half-y*scale]])
        return transform, 2*half

    def composite(self, close, source, t, cx, cy):
        """Reveal a second view of this exact source frame, keeping the tracked center."""
        aperture = self.aperture.sample(t)
        if aperture <= 0:
            return close
        h, w = close.shape[:2]
        sh, sw = source.shape[:2]
        transform, height = self.panel((w, h), (sw, sh), t, cx, cy)
        half = height//2
        strip = cv2.warpAffine(source, transform, (w, 2*half), borderMode=cv2.BORDER_REPLICATE)
        # Diffuse the outer layer so a second sharp outline never cuts the subject.
        small = cv2.resize(close, (24, 42), interpolation=cv2.INTER_AREA)
        soft = cv2.GaussianBlur(small, (7, 7), 2)
        output = cv2.resize(cv2.convertScaleAbs(soft, alpha=self.backdrop.sample(t)), (w, h))
        output[h//2-half:h//2+half] = strip
        if aperture < .25:
            output = cv2.addWeighted(close, 1-4*aperture, output, 4*aperture, 0)
        return output


@dataclass(frozen=True)
class FramingSample:
    t: float
    cx: float
    cy: float
    bounds: tuple  # left, top, right, bottom in source pixels after bar removal
    clean: np.ndarray


def _coverage(bounds, transform, w, h):
    """Fraction of a projected rectangle inside a view, including camera rotation."""
    x, y, r, b = bounds
    points = np.float32([[x,y], [r,y], [r,b], [x,b]])
    projected = cv2.transform(points[None], transform)[0]
    area = cv2.contourArea(projected)
    if not math.isfinite(area) or area < 1:
        return 0., 0., 0.
    inside, _ = cv2.intersectConvexConvex(projected, np.float32([[0,0],[w,0],[w,h],[0,h]]))
    width, height = np.ptp(projected, axis=0)
    return max(0., min(1., inside/area)), float(width), float(height)


def transition_region_loss(bounds, output_size, source_size, clean, effects):
    """Prove that a normally framed region lies outside every actual shutter view.

    This is geometric evidence about a source region, not semantic identity.
    Enlarge its bounds conservatively and abstain if a reflected border could
    substitute another view, the normal camera is already clipped, or any of
    the actual shutter samples can show the region.
    """
    w,h=output_size; sw,sh=source_size
    if not effects or len(clean)!=len(effects):return None
    x,y,r,b=map(float,bounds)
    pad=max(2.,.05*max(r-x,b-y))
    region=(x-pad,y-pad,r+pad,b+pad)
    if not (0<=region[0]<region[2]<=sw and 0<=region[1]<region[3]<=sh):return None
    viewport=np.float32([[[0,0],[w-1,0],[w-1,h-1],[0,h-1]]])
    retained=[];lost=[]
    for normal,effect in zip(clean,effects):
        if not (np.isfinite(normal).all() and np.isfinite(effect).all()):return None
        keep,width,height=_coverage(region,normal,w,h)
        if keep<.96 or width<.2*w or height<.08*h:return None
        retained.append(keep)
        if abs(np.linalg.det(effect[:,:2]))<1e-8:return None
        mapped=cv2.transform(viewport,cv2.invertAffineTransform(effect))[0]
        if (mapped[:,0].min()<1 or mapped[:,1].min()<1 or
                mapped[:,0].max()>sw-2 or mapped[:,1].max()>sh-2):return None
        visible,_,_=_coverage(region,effect,w,h)
        if visible>1e-4:return None
        lost.append(visible)
    return dict(clean_min=round(min(retained),6),effect_max=round(max(lost),6),samples=len(effects))


def review(layer, output_size, source_size, samples, evidence):
    """Retain the tightest readable framing that reliably recovers lost content.

    Three paired projections use the same source regions as the ordinary camera.
    This estimates framing only. The box is neither a subject ID nor a taste score.
    """
    w, h = output_size
    report = dict(peak_s=layer.aperture.keys[1][0], evidence=evidence,
                  decision='clean', reason='insufficient evidence', samples=len(samples))
    if len(samples) != 3:
        return None, report
    centers = []
    sizes = []
    for frame in samples:
        x, y, r, b = frame.bounds
        if not (0 <= x < r <= source_size[0] and 0 <= y < b <= source_size[1]):
            return None, report
        centers.append(((x+r)/2, (y+b)/2))
        sizes.append((r-x, b-y))
    if (np.max(np.abs(np.diff(centers, axis=0))/source_size) > .20 or
            np.any(np.max(sizes, axis=0) > 1.75*np.min(sizes, axis=0))):
        report['reason'] = 'unstable subject'
        return None, report
    clean = [_coverage(f.bounds, f.clean, w, h)[0] for f in samples]
    report['retained'] = {'clean': [round(v, 4) for v in clean]}
    report['reason'] = 'already framed' if min(clean) >= .94 else 'no reliable gain'
    choice = None
    for name, ratio in PANEL_RATIOS.items():
        option = replace(layer, ratio=ratio)
        scores = []
        readable = True
        for frame in samples:
            transform, height = option.panel(output_size, source_size, frame.t, frame.cx, frame.cy)
            retained, width, tall = _coverage(frame.bounds, transform, w, height)
            scores.append(retained)
            readable &= width >= .2*w and tall >= .08*h
        report['retained'][name] = [round(v, 4) for v in scores]
        gain = np.subtract(scores, clean)
        # A momentary improvement cannot compensate for a new clipping problem.
        if (choice is None and readable and min(scores) >= .96 and min(gain) >= -.01
                and gain[1] >= .05 and np.mean(gain) >= .06):
            choice = option
            report.update(decision=name, reason='recovers clipped subject')
    return choice, report


def reveal_options(plan, infos, events, fps, intent, portrait):
    """Enumerate only feasible measured interior audio attacks."""
    if not portrait or intent not in ('aura','hard') or not events or not plan:
        return []
    counts = frame_counts([s['dur'] for s in plan], fps)
    first = 0
    choices = []
    for index, (shot, count) in enumerate(zip(plan, counts)):
        start = first
        first += count
        if count < .78*fps or any(shot.get(k) for k in (
                'dialogue','card','censor','tmpl','fx3d','loop_tail','echo','flicker','dutch','layered_treatment')):
            continue
        if shot.get('zc') is not None or shot.get('zoom') == 'rate':
            continue
        info = infos[shot['src']]
        if info['w'] <= info['h']:
            continue
        for beat, strength in events:
            if not np.isfinite(beat) or not np.isfinite(strength) or strength <= 0:
                continue
            offset = (round(beat*fps)-start)/fps
            tail = (count-1)/fps - offset
            if offset < (.45 if shot.get('tin') else .24) or tail < (.68 if shot.get('tout') else .36):
                continue
            if index == len(plan)-1 and tail < 1.02:
                continue
            choices.append((float(strength), min(offset,tail), index, offset))
    return choices


def direct(plan, infos, events, fps, intent, portrait, preferred=None):
    """Pick a measured interior attack; honor an eligible nominated shot."""
    for shot in plan:
        shot.pop('reveal_s', None)
        shot.pop('reveal_review', None)
        shot.pop('_reveal', None)
    choices=reveal_options(plan,infos,events,fps,intent,portrait)
    if choices:
        eligible=[c for c in choices if c[2]==preferred]
        _,_,index,offset=max(eligible or choices)
        plan[index]['reveal_s']=offset


LAYER_OPERATIONS = ("depth_focus", "background_tone")


class ForegroundTreatment:
    """Bounded background-only treatment with frame-local matte guards.

    Never reuse a previous alpha on a different frame. A failed/intermittent
    matte invalidates the effect for the entire shot (renderer rerenders clean).
    """
    def __init__(self, operation):
        if operation not in LAYER_OPERATIONS:
            raise ValueError("Unknown layered treatment")
        self.operation = operation
        self.previous = None
        self.samples = self.valid = self.applied = self.bad = self.run = 0

    def protected(self, alpha, shape):
        if alpha is None or not isinstance(alpha, np.ndarray) or alpha.shape != shape:
            return None
        if not np.isfinite(alpha).all() or alpha.min() < 0 or alpha.max() > 1:
            return None
        h,w=shape
        small=cv2.resize(alpha.astype(np.float32),(max(32,w//4),max(32,h//4)),interpolation=cv2.INTER_AREA)
        hard=(small>=.62).astype(np.uint8)
        cover=float(hard.mean())
        if not .045<=cover<=.72 or float((small>.15).mean())>.86:
            return None
        n,labels,stats,centers=cv2.connectedComponentsWithStats(hard,8)
        if n<2:
            return None
        best=1+int(np.argmax(stats[1:,cv2.CC_STAT_AREA]))
        # Multiple strong silhouettes or offscreen subjects are unsafe.
        if stats[best,cv2.CC_STAT_AREA]<.90*hard.sum():
            return None
        x,y=centers[best]
        if not .18<=x/small.shape[1]<=.82 or not .1<=y/small.shape[0]<=.88:
            return None
        if self.previous is not None:
            a,b=hard>0,self.previous>0
            overlap=float((a&b).sum()/max(1,(a|b).sum()))
            if overlap<.76:
                return None
        self.previous=hard
        # Preserve *all* plausible foreground and a conservative band outside
        # it, rather than sharpening the matte into a visible cutout.
        uncertain=(alpha>.10).astype(np.uint8)
        radius=max(2,round(min(h,w)*.012))
        pad=cv2.dilate(uncertain,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*radius+1,2*radius+1)))
        feather=cv2.GaussianBlur(pad.astype(np.float32),(0,0),max(1.,radius*.75))
        return np.maximum(pad,feather).astype(np.float32)

    def apply(self, frame, alpha, t, duration):
        self.samples+=1
        mask=self.protected(alpha,frame.shape[:2])
        if mask is None:
            self.bad+=1;self.run=0;self.previous=None
            return frame
        self.valid+=1;self.run+=1
        # Enter and leave with a smooth, shot-relative envelope. No stale
        # foreground is ever composited if the next matte fails.
        q=min(1.,max(0.,t/.16),max(0.,(duration-t)/.16),self.run/4)
        weight=q*q*(3-2*q)
        if weight<.02 or self.run<3:
            return frame
        h,w=frame.shape[:2]
        color=frame.astype(np.float32)
        bg=1-mask
        if self.operation=="depth_focus":
            # Blur only background samples; normalized convolution excludes
            # foreground colors so light subject edges cannot bleed outward.
            size=(max(16,w//4),max(16,h//4))
            support=cv2.resize(bg,size,interpolation=cv2.INTER_AREA)
            rgb=cv2.resize(color*bg[...,None],size,interpolation=cv2.INTER_AREA)
            sigma=max(1.,min(size)*.025)
            support=cv2.GaussianBlur(support,(0,0),sigma)
            rgb=cv2.GaussianBlur(rgb,(0,0),sigma)
            blur=rgb/np.maximum(support[...,None],.04)
            target=cv2.resize(blur,(w,h),interpolation=cv2.INTER_LINEAR)
            reliable=cv2.resize(support,(w,h),interpolation=cv2.INTER_LINEAR)
            bg=bg*np.clip((reliable-.08)/.25,0,1)
            blend=.72*weight*bg
        else:
            gray=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY).astype(np.float32)
            target=.84*(.54*color+.46*gray[...,None])
            blend=.85*weight*bg
        amt=blend[...,None]
        output=np.clip(np.rint(color*(1-amt)+target*amt),0,255).astype(np.uint8)
        self.applied+=int(np.any(output!=frame))
        return output

    def report(self):
        accepted=self.samples>=6 and self.bad==0 and self.applied>=max(3,self.samples//3)
        return dict(operation=self.operation,samples=self.samples,valid=self.valid,bad=self.bad,
                    applied=self.applied,decision="applied" if accepted else "clean fallback",
                    reason="stable foreground evidence" if accepted else "missing or unstable matte / no useful treatment")


def rejected_foregrounds(plan):
    """Clear rejected nominations, return whether painted frames need rerender."""
    rerender=False
    for p in plan:
        if p.get("layered_treatment") and (p.get("layer_review") or {}).get("decision")!="applied":
            review=p.get("layer_review") or {}
            rerender |= bool(review.get("applied"))
            p.pop("layered_treatment",None)
            p["layer_review"]=dict(review,decision="clean fallback",rerendered=bool(review.get("applied")))
    return rerender
