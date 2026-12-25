"""Exact c37f frozen detector functions for historical offline audit only."""
import os
import json
import subprocess
from pathlib import Path
import numpy as np
from editor_ai import CACHE,FFMPEG,NO_WIN,ensure_pkg,log

def dense_cuts(path, dur):
    """Every cut of the source video, frame-accurate (30 frames/s, tiny greyscale). The analysis grid (0.25 s)
    misses the 2-6 frame shots music videos are full of; those flashed through our shots as "weird cuts" and
    brought other faces (Lil Baby, the man in glasses) in for a split second. A cut = a big jump in the picture
    that the NEXT frame does not jump back from (a flash or a strobe is not a cut)."""
    cf = None
    try:                                          # cached per file (library clips come back in later edits)
        st_ = os.stat(path)
        import hashlib
        cf = CACHE / "cuts" / (hashlib.sha1(f"{Path(path).resolve()}|{st_.st_size}|{int(st_.st_mtime)}".encode())
                               .hexdigest()[:20] + ".json")
        if cf.exists():
            return json.loads(cf.read_text())
    except Exception:
        cf = None
    out = _dense_cuts(path, dur)
    if cf is not None:
        try:
            cf.parent.mkdir(parents=True, exist_ok=True)
            cf.write_text(json.dumps(out))
        except Exception:
            pass
    return out


def _dense_cuts(path, dur):
    try:
        # hardware decoding when the PC has it (same pictures, much less CPU); results are cached per file
        r = subprocess.run([FFMPEG, "-v", "error", "-hwaccel", "auto", "-threads", "0",
                            "-i", str(path), "-t", f"{min(dur, 600):.2f}", "-vf",
                            "fps=30,scale=48:27,format=gray", "-f", "rawvideo", "-"],
                           capture_output=True, timeout=180, creationflags=NO_WIN)
        fr = np.frombuffer(r.stdout, np.uint8)
        n = len(fr) // (48 * 27)
        if n < 3:
            return []
        fr = fr[:n * 48 * 27].reshape(n, 27 * 48).astype(np.float32)
        d = np.abs(np.diff(fr, axis=0)).mean(1)                          # d[k]: frame k -> k+1
        h = np.stack([np.histogram(f_, 16, (0, 256))[0] for f_ in fr]).astype(np.float32) / (48 * 27)
        hd = np.abs(np.diff(h, axis=0)).sum(1)
        out = []
        for k in range(len(d)):
            loc = np.median(d[max(0, k - 15):k + 16])
            if d[k] > max(14.0, 3.5 * loc) and hd[k] > 0.25:
                back = float(np.abs(fr[k + 2] - fr[k]).mean()) if k + 2 < n else 99.0
                if back > 0.5 * d[k]:                                  # not a 1-frame flash that returns
                    out.append((k + 1) / 30.0)
        return out
    except Exception as e:
        log("dense cuts:", e)
        return []


def scene_cuts(path, dur):
    """Exact cut times inside a long video (PySceneDetect AdaptiveDetector). [] when unavailable."""
    if dur < 20 or os.environ.get("EDITOR_SCENES", "").lower() == "off":
        return []
    if not ensure_pkg("scenedetect", "scenedetect[opencv-headless]"):
        return []
    try:
        from scenedetect import detect, AdaptiveDetector
        sc = detect(str(path), AdaptiveDetector(adaptive_threshold=3.0, min_scene_len=15))
        return [float(a.get_seconds()) for a, _ in sc[1:]]
    except Exception as e:
        log("scene detection failed:", e)
        return []
