"""Bounded, advisory pre-download visual evidence from provider stills.

Storyboard spacing is estimated by extractor metadata, not decoded source PTS.
No preview proves identity or actual downloadable content.
"""
from bisect import bisect_right
from dataclasses import dataclass
import hashlib
import math
import re
from urllib.parse import urlsplit

import numpy as np


STORYBOARD = "storyboard estimate"
AUTO = "auto preview (untimed)"
MAX_TILES = 64
_MAX_FRAGMENTS = 4096
_MAX_GRID_PIXELS = 8_388_608
_ID = re.compile(r"[A-Za-z0-9_-]{11}")


def video_id(value):
    return isinstance(value, str) and bool(_ID.fullmatch(value))


def _number(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value) and value > 0
    except OverflowError:
        return False


def _integer(value, high):
    return type(value) is int and 1 <= value <= high


def _sprite_url(url, ident):
    # The extractor's YouTube storyboard sprite belongs to this exact asset.
    # An unexpected host/path or another video cannot supply timed evidence.
    if not isinstance(url, str) or len(url) > 4096:
        return False
    try:
        p = urlsplit(url)
        return (p.scheme == "https" and p.netloc == "i.ytimg.com"
                and p.path.startswith("/sb/" + ident + "/"))
    except ValueError:
        return False


@dataclass(frozen=True)
class StoryboardPlan:
    width: int
    height: int
    rows: int
    cols: int
    spacing: float
    duration: float
    urls: tuple[str, ...]
    counts: tuple[int, ...]
    offsets: tuple[int, ...]


def storyboard_plan(ident, meta, duration_hint=None):
    """Validate extractor grid, estimated spacing and last-fragment occupancy.

    yt-dlp's storyboard fps is frame_count/duration, full fragment duration is
    cells/fps, and final duration is shortened. Older cached multi-fragment
    records can infer the same nominal spacing from the first full fragment.
    A lone old cache entry without fps cannot establish valid padding count.
    """
    if not video_id(ident) or not isinstance(meta, dict) or meta.get("id") != ident:
        return None
    sb = meta.get("storyboard")
    duration = meta.get("duration") or duration_hint
    if not isinstance(sb, dict) or not _number(duration) or duration > 7 * 86400:
        return None
    w, h, rows, cols = (sb.get(k) for k in ("w", "h", "rows", "cols"))
    if not (_integer(w, 1024) and _integer(h, 1024)
            and _integer(rows, 32) and _integer(cols, 32)):
        return None
    per = rows * cols
    if per > 256 or w * cols * h * rows > _MAX_GRID_PIXELS:
        return None
    frags = sb.get("frags")
    if not isinstance(frags, list) or not 1 <= len(frags) <= _MAX_FRAGMENTS:
        return None
    urls, durations = [], []
    for fr in frags:
        if (not isinstance(fr, dict) or not _sprite_url(fr.get("url"), ident)
                or not _number(fr.get("dur")) or fr["dur"] > duration + .05):
            return None
        urls.append(fr["url"])
        durations.append(float(fr["dur"]))
    if len(set(urls)) != len(urls) or abs(sum(durations) - duration) > max(.05, duration * 1e-4):
        return None
    fps = sb.get("fps")
    if fps is None and len(durations) >= 2:
        fps = per / durations[0]  # first of multiple sprites is full
    if not _number(fps) or fps > 30:
        return None
    counts, offsets, total = [], [], 0
    for i, fd in enumerate(durations):
        estimated_count = fd * fps
        count = round(estimated_count)
        if (abs(estimated_count - count) > max(1e-4, per * 1e-5)
                or not 1 <= count <= per
                or (i < len(durations)-1 and count != per)):
            return None
        counts.append(count)
        offsets.append(total)
        total += count
    if abs(total - duration * fps) > max(.005, total * 1e-5):
        return None
    return StoryboardPlan(w, h, rows, cols, 1.0 / fps, float(duration),
                          tuple(urls), tuple(counts), tuple(offsets))


def tile_budget(value):
    return min(MAX_TILES, value) if type(value) is int and value > 0 else 0


def sampled_cells(plan, budget):
    """At most budget actual occupied cells, uniformly including both ends."""
    total = sum(plan.counts)
    n = min(tile_budget(budget), total)
    if n <= 0:
        return {}
    indices = [total // 2] if n == 1 else [round(i * (total - 1) / (n - 1)) for i in range(n)]
    groups = {}
    for index in indices:
        fi = bisect_right(plan.offsets, index) - 1
        groups.setdefault(fi, []).append(index - plan.offsets[fi])
    return groups


def pixel_key(img):
    if (not isinstance(img, np.ndarray) or img.ndim != 3 or img.shape[2] != 3
            or img.dtype != np.uint8 or min(img.shape[:2]) < 8
            or img.shape[0] * img.shape[1] > _MAX_GRID_PIXELS):
        return None
    # Uniform saturated color is not spatial evidence: old whole-array std
    # accepted solid colored placeholder/padding even with zero spatial detail.
    if float(np.max(img.std(axis=(0, 1)))) <= 6:
        return None
    return (img.shape, hashlib.sha256(np.ascontiguousarray(img).tobytes()).digest())


def sprite_frames(plan, fi, image, cells):
    """Read only occupied cells of a verified actual grid; never stretch it."""
    if (not isinstance(image, np.ndarray) or image.ndim != 3 or image.shape[2] != 3
            or image.dtype != np.uint8):
        return []
    count = plan.counts[fi]
    occupied_rows = (count + plan.cols - 1) // plan.cols
    # Some final sprites may omit unused bottom rows; still use exact tile
    # geometry, never infer a cell height by blindly dividing image dimensions.
    shapes = {(plan.rows * plan.height, plan.cols * plan.width),
              (occupied_rows * plan.height, plan.cols * plan.width)}
    if occupied_rows == 1:
        shapes.add((plan.height, count * plan.width))
    if image.shape[:2] not in shapes:
        return []
    result = []
    for cell in cells:
        if not 0 <= cell < count:
            continue
        r, c = divmod(cell, plan.cols)
        tile = image[r*plan.height:(r+1)*plan.height, c*plan.width:(c+1)*plan.width].copy()
        if pixel_key(tile) is not None:
            # Nominal center of the extractor's estimated occupied interval.
            # Not actual decoded PTS; downloader may use only as a rough hint.
            t = (plan.offsets[fi] + cell + .5) * plan.spacing
            if 0 < t < plan.duration + 1e-7:
                result.append((min(t, plan.duration), tile, STORYBOARD))
    return result


def unique_frames(frames, budget=MAX_TILES, *, custom=None):
    """Within a single asset only. Prefer validated storyboard time over auto.

    Exact decoded pixel duplicates count once; no perceptual dedup of separate
    assets or presumed near-duplicates. Custom hqdefault pixels never become
    identity evidence via a returned untimed auto image.
    """
    budget = tile_budget(budget)
    if not budget:
        return []
    custom_key = pixel_key(custom)
    seen, out = set(), []
    # Inputs are already bounded provider previews; timed first is stable.
    for t, image, kind in sorted(frames, key=lambda row: row[2] != STORYBOARD):
        key = pixel_key(image)
        if key is None or key in seen:
            continue
        if kind != STORYBOARD or not _number(t):
            t, kind = None, AUTO
            if custom_key is not None and key == custom_key:
                continue
        seen.add(key)
        out.append((t, image, kind))
        if len(out) >= budget:
            break
    return out
