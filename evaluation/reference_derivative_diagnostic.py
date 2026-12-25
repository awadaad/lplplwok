"""Inert diagnostic of two previously authorized exact NASA reference encodes.

No download, model, editor pipeline, music generation or subprocess at import.
Only a separately approved isolated hosted workflow can obtain the pinned
silent/previously reviewed near-silent raw inputs and execute this diagnostic.
All generated derivatives are disposable; compressed identity is never waived.
"""
import argparse
import array
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import time
from fractions import Fraction

CASES = (
    dict(name="supercomputer", raw="nasa-supercomputer.m4v", duration=25,
         raw_sha="c190f68a562c24e02327cb499910f197e521a8e44a99e0eca1c745777133178a",
         expected="45acf69f5d43ffce03ee30055a4c13112b5a28225ae5f946a3e14a0cfe94c106",
         output="technology supercomputer montage.mp4"),
    dict(name="visualization", raw="nasa-hyperwall.m4v", duration=30,
         raw_sha="c6767bae55d5915acded83c05770de352b8c1417bbabb2e4b77d9c7455da0905",
         expected="387339f645172629db0bd5c77e7cc4112d559fd73cb983110d95a47586cf8676",
         output="technology visualization lab montage.mp4"),
)
# No tuning from output hashes or iterative brute force. Same old visual
# recipe, one actual default-auto attempt plus fixed4 and fixed6 encoder
# threads (standard 4 logical CPU runner / possible x264 auto≈1.5× logical
# count), one fixed single-thread CPU-independent diagnostic control.
# All are old fast/CRF recipe (lossy), NOT a new lossless reference fixture.
CONFIGS = (
    ("legacy-auto", ()),
    ("legacy-fixed4", ("-threads:v","4")),
    ("legacy-fixed6", ("-threads:v","6")),
    ("single-thread-cpu-independent", ("-threads:v","1","-x264-params","threads=1:lookahead-threads=1:cpu-independent=1")),
)
HISTORICAL_GATES = dict(prior_visual_job=160037718079, failed_visual_job=160097271805,
                        prior_visual_run=51767783777, failed_visual_run=51785088782)
MAX_SECONDS=600
MAX_RAW_BYTES=10_000_000
MAX_FRAMES=3600
MAX_AUDIO_PEAK=0.001  # only previously reviewed near-silent source, no music
MAX_AUDIO_RMS=0.0001

def sha(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def emit(tag, **row):
    print(tag+" "+json.dumps(row,sort_keys=True,allow_nan=False),flush=True)

def cmd(args, *, timeout=90, stderr=False):
    p=subprocess.run(list(map(str,args)),check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout)
    return p.stderr.decode("utf-8","replace") if stderr else p.stdout

def basic(path,ffprobe):
    return json.loads(cmd((ffprobe,"-v","error","-show_streams","-show_format","-of","json",path)))

def video_meta(path,ffprobe):
    info=basic(path,ffprobe)
    streams=[s for s in info["streams"] if s.get("codec_type")=="video" and not s.get("disposition",{}).get("attached_pic",0)]
    if len(streams)!=1 or len([s for s in info["streams"] if s.get("codec_type")=="video"])!=1:
        raise ValueError("Reference must contain one unambiguous nonattached video stream")
    v=streams[0]
    allowed=("index","codec_name","width","height","pix_fmt","sample_aspect_ratio","display_aspect_ratio",
             "time_base","start_pts","start_time","duration_ts","duration","r_frame_rate","avg_frame_rate",
             "color_range","color_space","color_transfer","color_primaries","chroma_location","side_data_list")
    meta={k:v[k] for k in allowed if k in v}
    if (type(v.get("index")) is not int or type(v.get("width")) is not int or type(v.get("height")) is not int
            or not 1<=v["width"]<=1920 or not 1<=v["height"]<=1080
            or not re.fullmatch(r"[a-z0-9_]{2,24}",str(v.get("pix_fmt")))
            or Fraction(v["time_base"])<=0):
        raise ValueError("Unexpected/unsupported native reference geometry or clock")
    duration=float(info["format"]["duration"])
    if not math.isfinite(duration) or not 0<duration<=120:raise ValueError("Unexpected reference duration bound")
    audio=[s for s in info["streams"] if s.get("codec_type")=="audio"]
    return meta, audio, info["format"].get("start_time"), duration

def audio_preflight(raw,ffmpeg,ffprobe):
    # Raw source is exactly the previously reviewed public silent/near-silent
    # bytes; we do not play, retain, use, or forward its audio. Numeric
    # in-memory audit is conservative and any signal above bounds stops.
    _,streams,_,_=video_meta(raw,ffprobe)
    emit("RAW_REFERENCE_STREAM_INVENTORY",raw=raw.name,audio_streams=[
        {k:s[k] for k in ("index","codec_name","sample_rate","channels","duration","disposition") if k in s}
        for s in streams],audio_not_used_or_played=True)
    if len(streams)>1:raise ValueError("Unexpected raw audio stream count")
    rows=[]
    for s in streams:
        data=cmd((ffmpeg,"-nostdin","-v","error","-xerror","-i",raw,"-map",f'0:{s["index"]}',"-vn","-sn","-dn","-c:a","pcm_f32le","-f","f32le","-"))
        if not data or len(data)%4 or len(data)>100_000_000:raise ValueError("Incomplete/unbounded numeric raw silence preflight")
        vals=array.array("f");vals.frombytes(data)
        if sys.byteorder!="little":vals.byteswap()
        if not all(math.isfinite(x) for x in vals):raise ValueError("Nonfinite raw audio")
        peak=max(map(abs,vals));rms=math.sqrt(sum(float(x)*float(x) for x in vals)/len(vals))
        rows.append(dict(stream=s["index"],samples=len(vals),peak=peak,rms=rms,
                         below_predeclared_silence_bound=(peak<=MAX_AUDIO_PEAK and rms<=MAX_AUDIO_RMS)))
        if not rows[-1]["below_predeclared_silence_bound"]:
            emit("RAW_REFERENCE_SILENCE_UNSUPPORTED",raw=raw.name,rows=rows)
            raise ValueError("Unexpected raw signal; do not process or use reference")
    return dict(audio_streams=len(streams),numeric_preflight=rows,never_used_as_soundtrack=True)

def native_frames(path,ffmpeg,ffprobe):
    meta,audio,format_start,duration=video_meta(path,ffprobe)
    stream=meta["index"]
    frames=json.loads(cmd((ffprobe,"-v","error","-select_streams",str(stream),"-show_frames",
                     "-show_entries","frame=best_effort_timestamp,width,height,pix_fmt",
                     "-of","json",path)))["frames"]
    if not 1<=len(frames)<=MAX_FRAMES:raise ValueError("Native frame count out of scope")
    times=[]
    base=Fraction(meta["time_base"])
    for f in frames:
        if (f.get("width"),f.get("height"),f.get("pix_fmt"))!=(meta["width"],meta["height"],meta["pix_fmt"]):
            raise ValueError("Native frame geometry or format changed")
        times.append(int(f["best_effort_timestamp"])*base)
    if any(b<=a for a,b in zip(times,times[1:])):raise ValueError("Native PTS not strictly increasing")
    origin=times[0]
    # Do not silently assume relative source clock when origin is unresolved.
    stream_start=int(meta["start_pts"])*base
    if origin!=stream_start or format_start is None or abs(Fraction(format_start)-origin)>Fraction(1,1_000_000):
        raise ValueError("Native raw/derived origin mapping not independently bound")
    # Separate direct native full decode. No fps filter, no scale, no frame
    # duplication/guessing. ffprobe actual PTS supplies clock; framehash
    # supplies native plane raster hash in exact decode ordinal order.
    content=cmd((ffmpeg,"-nostdin","-v","error","-xerror","-noautorotate","-i",path,
                 "-map",f"0:{stream}","-an","-sn","-dn","-c:v","rawvideo","-pix_fmt",meta["pix_fmt"],
                 "-threads:v","1","-fps_mode","passthrough","-hash","sha256","-f","framehash","-")).decode("ascii")
    hashes=[]
    for line in content.splitlines():
        if line.startswith("#"):continue
        fields=line.split(",")
        if len(fields)!=6 or not re.fullmatch(r"[0-9a-f]{64}",fields[-1].strip()) or int(fields[-2])<=0:
            raise ValueError("Invalid native frame hash record")
        hashes.append(fields[-1].strip())
    if "#hash: SHA256" not in content or len(hashes)!=len(times):
        raise ValueError("Native decode count differs from independent PTS")
    relative=[t-origin for t in times]
    return dict(meta=meta,audio_streams=len(audio),duration=duration,origin=str(origin),times=relative,hashes=hashes)

def chain(times,hashes):
    return hashlib.sha256(json.dumps([[str(t),h] for t,h in zip(times,hashes)],
                            separators=(",",":")).encode("ascii")).hexdigest()

def summarize(native, *, window=None):
    if window is None:
        chosen=list(range(len(native["times"])))
    else:
        start,end=window
        chosen=[i for i,t in enumerate(native["times"]) if start<=t<end]
    if not chosen:raise ValueError("Requested native reference interval contains no decoded frame")
    times=[native["times"][i] for i in chosen];hashes=[native["hashes"][i] for i in chosen]
    return dict(meta=native["meta"],audio_streams=native["audio_streams"],
        duration_s=native["duration"], decoded_frames=len(chosen),first_ordinal=chosen[0],last_ordinal=chosen[-1],
        origin=native["origin"],first_relative_pts=str(times[0]),last_relative_pts=str(times[-1]),
        first_raster_sha256=hashes[0],last_raster_sha256=hashes[-1],native_pts_raster_sha256=chain(times,hashes))

def env_receipt(ffmpeg,ffprobe):
    # Exact executable/library identity plus actual hardware/thread context.
    libs={}
    for line in cmd(("ldd",ffmpeg)).decode("utf-8","replace").splitlines():
        m=re.search(r"(libx264\S*|libavcodec\S*|libavformat\S*|libavutil\S*)\s+=>\s+(\S+)",line)
        if m and Path(m[2]).is_file():libs[m[1]]=sha(Path(m[2]).resolve())
    if not any(k.startswith("libx264") for k in libs):raise ValueError("Cannot bind actual x264 shared library")
    info=Path("/proc/cpuinfo").read_text()
    model=next((x.split(":",1)[1].strip() for x in info.splitlines() if x.startswith("model name")),None)
    flags=next((x.split(":",1)[1].strip().split() for x in info.splitlines() if x.startswith("flags")),[])
    version=cmd((ffmpeg,"-version")).decode("utf-8","replace")
    fprobe=cmd((ffprobe,"-version")).decode("utf-8","replace")
    if "ffmpeg version 6.1.1-3ubuntu5" not in version.splitlines()[0] or "ffprobe version 6.1.1-3ubuntu5" not in fprobe.splitlines()[0]:
        raise ValueError("Exact reviewed FFmpeg package missing")
    return dict(ffmpeg_version=version,ffprobe_version=fprobe,ffmpeg_sha256=sha(ffmpeg),ffprobe_sha256=sha(ffprobe),
        shared_library_sha256=libs,cpu_model=model,cpu_flags=flags,os_cpu_count=os.cpu_count(),
        affinity_count=len(os.sched_getaffinity(0)),uname=platform.platform(),python=platform.python_version(),
        configs=[dict(name=n,encoder_arguments=list(a)) for n,a in CONFIGS])

def diagnostic(work):
    started=time.monotonic()
    ffmpeg=Path(shutil.which("ffmpeg") or "").resolve();ffprobe=Path(shutil.which("ffprobe") or "").resolve()
    emit("REFERENCE_ENCODER_ENVIRONMENT",**env_receipt(ffmpeg,ffprobe))
    results=[]
    for spec in CASES:
        raw=work/spec["raw"]
        if not raw.is_file() or raw.stat().st_size>MAX_RAW_BYTES or sha(raw)!=spec["raw_sha"]:
            raise ValueError("Approved exact raw reference bytes unavailable")
        silence=audio_preflight(raw,ffmpeg,ffprobe)
        native=native_frames(raw,ffmpeg,ffprobe)
        begin,end=Fraction(2),Fraction(2+spec["duration"])
        interval=summarize(native,window=(begin,end))
        emit("EXACT_RAW_REFERENCE_INTERVAL",case=spec["name"],raw_sha256=spec["raw_sha"],
             preflight=silence,native_interval=interval)
        records=[]
        for variant,flags in CONFIGS:
            if time.monotonic()-started>MAX_SECONDS:raise TimeoutError("Diagnostic wall budget exhausted")
            out=work/variant/spec["output"]
            out.parent.mkdir(exist_ok=True)
            # Old command except informational logging; explicit candidate
            # encoder flags only in predeclared controls. No extra filter/
            # geometry/time/audio modifications. Output basename identical.
            args=(ffmpeg,"-y","-v","info","-i",raw,"-ss","2","-t",str(spec["duration"]),
                  "-an","-c:v","libx264","-preset","fast",*flags,out)
            t=time.monotonic()
            log=cmd(args,timeout=90,stderr=True)
            if re.search(r"Error parsing option|Unknown option",log,re.I):
                raise ValueError("An explicit encoder option was not admitted")
            encoded=sha(out)
            actual=native_frames(out,ffmpeg,ffprobe)
            if actual["audio_streams"]:raise ValueError("Derived reference unexpectedly contains audio")
            summary=summarize(actual)
            exact=encoded==spec["expected"]
            # Lossy old encode need not equal raw pixels. Comparing its
            # native PTS/raster chain is evidence, not a waiver of byte pin.
            rows=[line.strip()[:1600] for line in log.splitlines() if
                  ("libx264" in line and ("using cpu capabilities" in line or "options:" in line or "profile " in line))]
            if not any("options:" in line for line in rows):raise ValueError("Encoder options log unavailable")
            record=dict(case=spec["name"],variant=variant,expected_sha256=spec["expected"],
                        actual_sha256=encoded,exact_old_compressed=exact,bytes=out.stat().st_size,
                        elapsed_seconds=round(time.monotonic()-t,3),native_picture=summary,
                        source_interval_pts_raster_sha256=interval["native_pts_raster_sha256"],
                        x264_configuration_log=rows)
            records.append(record);emit("REFERENCE_DERIVATIVE_DIAGNOSTIC",**record)
            out.unlink()
            if exact:
                break  # predeclared stop: exact old bytes already recovered
        if sha(raw)!=spec["raw_sha"]:raise ValueError("Raw reference changed during diagnostic")
        matches=[row["variant"] for row in records if row["exact_old_compressed"]]
        results.append(dict(case=spec["name"],exact_old_match_variants=matches,records=records))
        raw.unlink()
    recovered=all(row["exact_old_match_variants"] for row in results)
    common=sorted(set.intersection(*(set(r["exact_old_match_variants"]) for r in results)))
    emit("EXACT_REFERENCE_RECOVERY",historical=HISTORICAL_GATES,both_old_compressed_recovered=recovered,
         common_exact_variant=common,results=[dict(case=r["case"],exact_old_match_variants=r["exact_old_match_variants"]) for r in results],
         elapsed_seconds=round(time.monotonic()-started,3),no_model=True,no_editor_render=True,
         historical_decoded_equivalence_claimed_only_for_exact_old_bytes=recovered,
         actual_visual_model_acceptance_not_run=True)
    return recovered

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work",required=True,type=Path)
    args=parser.parse_args()
    if (os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_OS")!="Linux"
            or os.environ.get("EDITORAI_APPROVED_REFERENCE_DIAGNOSTIC")!="c4ecaef49afe8f97091bf7f98eb08398a86f66be"
            or os.environ.get("EDITORAI_APPROVED_RAW_AUDIO_SCOPE")!="official-no-audio-exact-reviewed-editions"):
        raise RuntimeError("Only separately approved exact c4 diagnostic and confirmed raw audio provenance")
    raise SystemExit(0 if diagnostic(args.work.resolve(strict=True)) else 1)

if __name__=="__main__":main()
