"""Opt-in, local-only evaluation of beat analysis (does not edit or synthesize audio).

The incumbent remains authoritative in the editor. This comparison never
fetches songs or model weights, outputs audio, or promotes an analyzer.
"""
import argparse
import contextlib
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import sys
import time

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

LIBROSA_VERSION = "1.0.1"  # newest release supporting pinned Python 3.12
DECODE_SR = 48000
ANALYSIS_SR = 24000
HOP = 256
MAX_SAMPLES = 240 * DECODE_SR
EXTENSIONS = frozenset((".mp3", ".wav", ".flac", ".m4a", ".ogg", ".opus", ".aac", ".aiff"))


def package():
    """Never install a package, fetch an example recording or load weights."""
    import librosa
    if importlib.metadata.version("librosa") != LIBROSA_VERSION:
        raise RuntimeError("The optional analyzer requires reviewed Librosa 1.0.1")
    return librosa


def bounded_samples(value):
    arr = np.asarray(value, dtype=np.float32)
    if (arr.ndim != 2 or arr.shape[1] != 2 or not DECODE_SR <= len(arr) <= MAX_SAMPLES
            or not np.isfinite(arr).all()):
        raise ValueError("Invalid bounded stereo sample buffer")
    return arr


def checked_events(value, duration):
    if np.asarray(value).dtype.kind not in "iuf":
        raise ValueError("Event timestamps must be numeric")
    if isinstance(value, list) and any(isinstance(v, bool) for v in value):
        raise ValueError("Boolean event timestamps are invalid")
    arr = np.asarray(value, dtype=float)
    if (arr.ndim != 1 or not np.isfinite(arr).all() or np.any(arr < 0)
            or np.any(arr >= duration) or np.any(np.diff(arr) <= 0)):
        raise ValueError("Invalid event timestamps")
    return arr


def empty(status):
    return dict(status=status, bpm=None, beats=[], strength=[], supported=[])


def onset_evidence(envelope, duration, lib):
    """Distinguish observations from the mathematically predicted beat grid."""
    env = np.asarray(envelope, dtype=float)
    if (env.ndim != 1 or not len(env) or len(env) > math.ceil(duration * ANALYSIS_SR / HOP) + 2
            or not np.isfinite(env).all() or np.any(env < 0)):
        raise ValueError("Invalid onset envelope")
    if float(env.max()) < 1e-8:
        return empty("no measured onset")
    tempo, raw = lib.beat.beat_track(onset_envelope=env, sr=ANALYSIS_SR,
                                      hop_length=HOP, trim=True, units="frames")
    frames = np.asarray(raw)
    if (frames.ndim != 1 or not np.issubdtype(frames.dtype, np.integer)
            or np.any(frames < 0) or np.any(frames >= len(env)) or np.any(np.diff(frames) <= 0)):
        raise ValueError("Invalid analyzer beat frames")
    if not len(frames):
        return empty("no beat estimate")
    bpm = np.asarray(tempo, dtype=float).reshape(-1)
    if len(bpm) != 1 or not np.isfinite(bpm).all() or not 0 < bpm[0] <= 400:
        raise ValueError("Invalid analyzer tempo")
    # Centered feature frames align to their sample origin; do not add another
    # half-window delay. Reject padded endpoint frames beyond the recording.
    keep = frames * HOP / ANALYSIS_SR < duration
    frames = frames[keep]
    beats = checked_events(frames * HOP / ANALYSIS_SR, duration)
    weight = (env / env.max())[frames]
    return dict(status="estimated grid", bpm=float(bpm[0]), beats=beats.tolist(),
                strength=weight.tolist(), supported=beats[weight >= .04].tolist())


def audible_support(beats, weights, rms_window):
    """No onset label counts without local measured level on the same clock.

    rms_window is a callback for measurement only; callers may pass existing
    audio evidence or, in tests, numeric measured RMS values.
    """
    observed=[]
    for t,w in zip(beats,weights,strict=True):
        if w >= .04:
            rms=float(rms_window(t))
            if math.isfinite(rms) and rms >= .001:
                observed.append(float(t))
    return observed


def local_rms(samples,t):
    center=round(t*DECODE_SR)
    window=samples[max(0,center-2400):min(len(samples),center+2400)]
    return float(np.sqrt(np.mean(np.square(window,dtype=np.float64)))) if len(window) else 0.



def challenger(audio, lib=None):
    """Analyze the authorized existing stereo buffer; never return modified samples."""
    samples = bounded_samples(audio)
    # A quiet or silent input does not justify a nominal tempo or fabricated
    # accents. Do not initialize optional packages merely to analyze silence.
    if float(np.max(np.abs(samples))) < .001:
        return empty("silent or beneath onset evidence floor")
    library = package() if lib is None else lib
    # Preserve channel attacks even when mono downmix would cancel them.
    # Both choices use the same decoded recording; Librosa stays a challenger.
    from scipy.signal import resample_poly
    reduced = resample_poly(samples, 1, 2, axis=0)
    rows = [library.onset.onset_strength(y=reduced[:, c], sr=ANALYSIS_SR,
             hop_length=HOP) for c in range(2) if np.max(np.abs(reduced[:, c])) >= .001]
    if not rows:
        return empty("no measured onset")
    result = onset_evidence(np.max(np.stack(rows), axis=0), len(samples)/DECODE_SR, library)
    result["supported"]=audible_support(result["beats"],result["strength"],lambda t:local_rms(samples,t))
    return result


def events_against(prediction, reference, duration, tolerance=.05):
    """One-to-one timestamp matching; absent annotations never count as a win."""
    p = checked_events(prediction, duration)
    r = checked_events(reference, duration)
    if not math.isfinite(tolerance) or not 0 < tolerance <= .2:
        raise ValueError("Invalid annotation tolerance")
    if not len(r):
        return dict(status="no annotated beats", predicted=len(p))
    i = j = 0
    errors = []
    while i < len(p) and j < len(r):
        diff = p[i] - r[j]
        if abs(diff) <= tolerance:
            errors.append(abs(diff))
            i += 1
            j += 1
        elif diff < 0:
            i += 1
        else:
            j += 1
    n = len(errors)
    return dict(status="manual annotation comparison", predicted=len(p), annotated=len(r),
                matched=n, precision=n/max(1, len(p)), recall=n/len(r),
                f1=2*n/(len(p)+len(r)), median_error_ms=float(np.median(errors)*1000) if n else None)


def authorized_recording(relative, expected):
    """Resolve within the expressly authorized library; no remote input or symlink."""
    root = os.environ.get("EDITOR_MUSIC_LIBRARY")
    if not root or not re.fullmatch(r"[a-f0-9]{64}", expected):
        raise ValueError("The local music library and exact recording checksum are required")
    base = Path(root).resolve(strict=True)
    name = Path(relative)
    if name.is_absolute() or any(p in (".", "..") for p in name.parts):
        raise ValueError("Only a path inside the authorized local recording library is allowed")
    path = base
    for part in name.parts:
        path /= part
        if path.is_symlink() or path.is_junction():
            raise ValueError("Linked recordings are not admitted")
    if (not path.is_file() or path.suffix.casefold() not in EXTENSIONS
            or not 0 < path.stat().st_size <= 512*1024*1024 or not path.resolve().is_relative_to(base)):
        raise ValueError("Invalid local recording")
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != expected:
        raise ValueError("Recording checksum changed")
    return path


def decode_excerpt(path, start_sample, count):
    if (type(start_sample) is not int or type(count) is not int
            or start_sample < 0 or count < DECODE_SR or start_sample + count > MAX_SAMPLES):
        raise ValueError("Analysis is limited to the first 240 seconds of a recording")
    # Decode the prefix, then slice the exact decoded sample clock. An accurate
    # sample count is not inferred from rounded seek timestamps.
    stop = start_sample + count
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is missing")
    out = subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe",
           "-format_whitelist", "aac,mp3,flac,wav,mov,ogg,aiff",
           "-i", str(path), "-map", "0:a:0", "-vn", "-t", f"{stop/DECODE_SR + .01:.6f}",
           "-ac", "2", "-ar", str(DECODE_SR), "-f", "f32le", "-"],
           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=180).stdout
    if len(out) % 8 or len(out) < stop*8 or len(out) > (stop+DECODE_SR)*8:
        raise ValueError("Recording did not cover the exact requested sample window")
    return bounded_samples(np.frombuffer(out, dtype="<f4").reshape(-1, 2)[start_sample:stop])


def compare(audio, baseline, reference=None, lib=None):
    samples = bounded_samples(audio)
    duration = len(samples)/DECODE_SR
    baseline_start = time.perf_counter()
    if np.max(np.abs(samples)) < .001:
        old = empty("silent or beneath onset evidence floor")
    else:
        bpm, b, weight = baseline(samples.mean(1)[::2], ANALYSIS_SR)
        beats = np.asarray(b,dtype=float)
        weight = np.asarray(weight,dtype=float)
        if (beats.ndim != 1 or weight.shape != beats.shape or not np.isfinite(beats).all()
                or not np.isfinite(weight).all() or np.any(np.diff(beats) <= 0)):
            raise ValueError("Invalid incumbent beat evidence")
        # A tracker may produce an endpoint outside the decoded audio. It
        # cannot support a real edit anchor.
        inside = (beats >= 0) & (beats < duration)
        beats = beats[inside]
        weight = np.clip(weight[inside],0,1)
        old = dict(status="estimated grid" if len(beats) else "no beat estimate",
                   bpm=float(bpm) if len(beats) and math.isfinite(bpm) else None,
                   beats=beats.tolist(), strength=weight.tolist(),
                   supported=audible_support(beats,weight,lambda t:local_rms(samples,t)))
    old["seconds"] = round(time.perf_counter()-baseline_start,4)
    start = time.perf_counter()
    try:
        candidate = challenger(samples, lib)
    except (ImportError, OSError, RuntimeError, ValueError, TypeError) as error:
        # Distinguish missing/failed measurement from actual detected silence.
        candidate = empty("challenger unavailable: "+type(error).__name__)
    candidate["seconds"] = round(time.perf_counter()-start,4)
    if reference is not None:
        checked_events(reference,duration)
        for record in (old,candidate):
            if record["status"].startswith("challenger unavailable"):
                continue
            record["annotation_score"] = events_against(record["supported"],reference,duration)
    return dict(incumbent=old, challenger=candidate, samples=len(samples), sample_rate=DECODE_SR,
                selected="incumbent unchanged", scope="numeric beat/onset evidence only; not listening quality")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("relative_recording", help="Path within EDITOR_MUSIC_LIBRARY")
    parser.add_argument("--sha256", required=True, help="Exact authorized file SHA256")
    parser.add_argument("--start-sample", type=int, default=0)
    parser.add_argument("--samples", type=int, required=True, help="48 kHz decoded sample count")
    parser.add_argument("--annotations", type=Path, help="Optional JSON array of manually marked beat times relative to excerpt")
    args = parser.parse_args()
    path = authorized_recording(args.relative_recording, args.sha256)
    if args.annotations is not None and (not args.annotations.is_file() or args.annotations.stat().st_size>65536):
        raise ValueError("Invalid annotation file")
    reference = json.loads(args.annotations.read_text()) if args.annotations is not None else None
    samples = decode_excerpt(path,args.start_sample,args.samples)
    authorized_recording(args.relative_recording,args.sha256)
    # Import the existing production tracker only for this explicit evaluation.
    previous_data = os.environ.get("EDITOR_DATA")
    with tempfile.TemporaryDirectory(prefix="editor-audio-evaluation-") as data:
        os.environ["EDITOR_DATA"]=data
        try:
            with contextlib.redirect_stdout(sys.stderr):
                from editor_ai import track_beats
                result = compare(samples,track_beats,reference)
        finally:
            # This command owns disposable state, not the live installation.
            if previous_data is None:
                os.environ.pop("EDITOR_DATA",None)
            else:
                os.environ["EDITOR_DATA"]=previous_data
    result.update(recording_sha256=args.sha256, start_sample=args.start_sample,
                  excerpt_sha256=hashlib.sha256(samples.tobytes()).hexdigest())
    print(json.dumps(result,allow_nan=False))


if __name__ == "__main__":
    main()
