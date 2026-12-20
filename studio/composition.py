"""Small bounded animation tracks and a two-layer portrait composition."""
from bisect import bisect_right
from dataclasses import dataclass
import math

import cv2
import numpy as np

from .timing import frame_counts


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

    def composite(self, close, source, t, cx, cy):
        """Reveal a second view of this exact source frame, keeping the tracked center."""
        aperture = self.aperture.sample(t)
        if aperture <= 0:
            return close
        h, w = close.shape[:2]
        sh, sw = source.shape[:2]
        # Open from the same full-height framing as the close view. The
        # edge moves inward only as the wide view makes room for it.
        height = min(h, round(w*.8))
        half = round((h - aperture*(h-height))/2)
        wide = max(w/sw, height/sh)*self.panel_zoom.sample(t)
        tight = max(w/sw, h/sh)*self.camera.sample(t)
        scale = max(w/sw, 2*half/sh, tight + aperture*(wide-tight))
        x = np.clip(cx, w/(2*scale), sw-w/(2*scale))
        y = np.clip(cy, half/scale, sh-half/scale)
        transform = np.array([[scale,0,w/2-x*scale],[0,scale,half-y*scale]])
        strip = cv2.warpAffine(source, transform, (w, 2*half), borderMode=cv2.BORDER_REPLICATE)
        # Diffuse the outer layer so a second sharp outline never cuts the subject.
        small = cv2.resize(close, (24, 42), interpolation=cv2.INTER_AREA)
        soft = cv2.GaussianBlur(small, (7, 7), 2)
        output = cv2.resize(cv2.convertScaleAbs(soft, alpha=self.backdrop.sample(t)), (w, h))
        output[h//2-half:h//2+half] = strip
        if aperture < .25:
            output = cv2.addWeighted(close, 1-4*aperture, output, 4*aperture, 0)
        return output


def direct(plan, infos, events, fps, intent, portrait):
    """Pick a single measured interior audio attack. No arbitrary fallback timestamps."""
    for shot in plan:
        shot.pop('reveal_s', None)
    if not portrait or intent not in ('aura','hard') or not events or not plan:
        return
    counts = frame_counts([s['dur'] for s in plan], fps)
    first = 0
    choices = []
    for index, (shot, count) in enumerate(zip(plan, counts)):
        start = first
        first += count
        if count < .78*fps or any(shot.get(k) for k in (
                'dialogue','card','censor','tmpl','fx3d','loop_tail','echo','flicker')):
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
    if choices:
        _, _, index, offset = max(choices)
        plan[index]['reveal_s'] = offset
