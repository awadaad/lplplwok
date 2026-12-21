"""Conservative offline tracking for a single moving subject against a stable or panning scene."""
from dataclasses import dataclass

import cv2
import numpy as np


MAX_SECONDS = 8
_OPEN = np.ones((3, 3), np.uint8)
_CLOSE = np.ones((5, 5), np.uint8)


def _translation(a, b):
    """Estimate background translation from separated, well-matched corners."""
    points = cv2.goodFeaturesToTrack(a, 100, .008, 6)
    if points is None or len(points) < 8:
        return np.zeros(2)
    moved, ok, error = cv2.calcOpticalFlowPyrLK(a, b, points, None, winSize=(11, 11), maxLevel=1)
    good = (ok.ravel() > 0) & (error.ravel() < 12)
    if good.sum() < 8:
        return np.zeros(2)
    motion = (moved-points)[good, 0]
    shift = np.median(motion, axis=0)
    if np.mean(np.linalg.norm(motion-shift, axis=1) < 1.) <= .5:
        return np.zeros(2)
    return shift


def _warp(frame, shift):
    dx, dy = shift
    return cv2.warpAffine(frame, np.float32([[1,0,dx],[0,1,dy]]), frame.shape[::-1],
                          borderMode=cv2.BORDER_REPLICATE)


@dataclass(frozen=True)
class Region:
    x: float
    y: float
    width: int
    height: int
    area: int
    light: float
    polarity: int

    def similar(self, other):
        # Compare with the original appearance, never learn from a passing obstruction.
        return (self.polarity == other.polarity and abs(self.light-other.light) <= 40
                and .55 <= other.width/self.width <= 1.8
                and .55 <= other.height/self.height <= 1.8
                and .45 <= other.area/self.area <= 2.2)


def _regions(gray, background):
    h, w = gray.shape
    delta = gray.astype(np.int16)-background
    found = []
    # Keep brighter and darker objects separate even if their silhouettes touch.
    for sign in (-1, 1):
        mask = cv2.morphologyEx((sign*delta > 32).astype(np.uint8), cv2.MORPH_OPEN, _OPEN)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, _CLOSE)
        _, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
        for label, (x, y, width, height, area) in enumerate(stats[1:].tolist(), 1):
            if (min(x, y, w-x-width, h-y-height) <= 0 or min(width,height) < 4
                    or max(width,height) > 5*min(width,height)
                    or not .002*w*h <= area <= .18*w*h or area < .26*width*height):
                continue
            patch = np.s_[y:y+height, x:x+width]
            light = float(gray[patch][labels[patch]==label].mean())
            found.append(Region((x+width/2)/w, (y+height/2)/h, width, height, area, light, sign))
    return found


def _follow(seed, observations, fps):
    """Bridge a disappearance only with consistent positions and movement on both sides."""
    indices, points = [], []
    for i, regions in enumerate(observations):
        matches = [r for r in regions if seed.similar(r)]
        if len(matches) == 1:
            indices.append(i)
            points.append((matches[0].x, matches[0].y))
    n = len(observations)
    if len(points) < .65*n or indices[0] > 2 or indices[-1] < n-3:
        return None
    xy = np.array(points)
    dt = np.diff(indices)
    if np.ptp(xy[:,0]) < .05 or dt.max() > fps:
        return None
    step = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    if np.any(step > np.minimum(.35, 1.1*dt/fps)):
        return None
    for j in np.flatnonzero(dt > 3):
        if j < 3 or j+4 >= len(indices):
            return None
        before = (xy[j]-xy[j-3])/(indices[j]-indices[j-3])
        after = (xy[j+4]-xy[j+1])/(indices[j+4]-indices[j+1])
        bridge = xy[j+1]-xy[j]
        if max(np.linalg.norm(bridge-v*dt[j]) for v in (before,after)) > .16:
            return None
    return np.column_stack([np.interp(np.arange(n),indices,axis) for axis in xy.T])


def foreground_path(frames, fps, width):
    """Return normalized (source seconds, center x) pairs or defer to optical flow.

    Input is bounded grayscale tracker thumbnails. No identity, trajectory labels
    or information from the evaluation harness enters this decision.
    """
    if not .8*fps <= len(frames) <= MAX_SECONDS*fps:
        return None
    shifts = [np.zeros(2)]
    for a, b in zip(frames,frames[1:]):
        if cv2.absdiff(a,b).mean() > 40:
            return None
        shifts.append(_translation(a,b))
    offsets = np.cumsum(shifts,axis=0)
    if np.any(np.ptp(offsets,axis=0) > .45*np.array(frames[0].shape[::-1])):
        return None
    offsets -= np.median(offsets,axis=0)
    aligned = np.stack([_warp(gray,-offset) for gray,offset in zip(frames,offsets)])
    background = np.median(aligned,axis=0,overwrite_input=True).astype(np.uint8)
    observations = []
    for gray, offset in zip(frames,offsets):
        regions = _regions(gray,_warp(background,offset))
        if len(regions) > 8:
            return None
        observations.append(regions)
    # A track must span the shot. A large object entering halfway cannot take over.
    best = None
    for start in observations[:3]:
        for seed in start:
            path = _follow(seed, observations, fps)
            if path is None:
                continue
            if best is not None and np.max(np.linalg.norm(path-best,axis=1)) > .08:
                return None
            if best is None:
                best = path
    if best is None:
        return None
    smooth = np.convolve(np.pad(best[:,0],2,mode='edge'), [1,4,6,4,1], 'valid')/16
    return [(i/fps, float(x)) for i,x in enumerate(np.clip(smooth,width/2,1-width/2))]


def scene_window(info, start, span):
    """Reuse a short source scene across rapid cuts without crossing a detected edit."""
    cuts = info.get('cut_times')
    if not cuts or span >= 1.5:
        return None
    left = 0.
    for right in [*cuts, info['duration']]:
        if left <= start < right:
            if start+span <= right and 1.5 <= right-left <= 4.:
                return left, right-left
            break
        left = right
    return None
