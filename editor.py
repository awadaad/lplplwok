"""Plan and render a frame-accurate vertical edit from local media."""
from __future__ import annotations

import argparse
from dataclasses import dataclass, asdict
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile

FPS = 30


@dataclass(frozen=True)
class Cut:
    clip: int
    source_frame: int
    output_frame: int
    frames: int


def plan(capacities, total_frames, bpm, offset, beats_per_cut):
    """Use a beat grid anchored at offset (the first desired cut or drop)."""
    if not math.isfinite(bpm) or not 30 <= bpm <= 300:
        raise ValueError("BPM must be between 30 and 300.")
    if not math.isfinite(offset) or not 0 <= offset < total_frames / FPS:
        raise ValueError("Beat offset must be inside the edit.")
    if not 1 <= beats_per_cut <= 16:
        raise ValueError("Beats per cut must be between 1 and 16.")
    step = 60 * beats_per_cut / bpm
    # Extend the grid back from the anchor so an interior drop stays on a cut.
    k = math.ceil(-offset / step)
    boundaries = [0]
    while (frame := round((offset + k * step) * FPS)) < total_frames:
        # Don't leave a tiny tail when duration rounds just past a beat.
        if frame > boundaries[-1] and total_frames - frame >= 2:
            boundaries.append(frame)
        k += 1
    boundaries.append(total_frames)
    used = [0] * len(capacities)
    cursor = 0
    cuts = []
    for a, b in zip(boundaries, boundaries[1:]):
        size = b - a
        for i in range(len(capacities)):
            clip = (cursor + i) % len(capacities)
            if capacities[clip] - used[clip] >= size:
                cuts.append(Cut(clip, used[clip], a, size))
                used[clip] += size
                cursor = (clip + 1) % len(capacities)
                break
        else:
            raise ValueError(f"No unused footage can fill the cut at {a/FPS:.2f}s. Add longer clips or shorten the edit.")
    return cuts


def run(cmd, *, capture=False):
    result = subprocess.run(cmd, check=False, stdout=subprocess.PIPE if capture else None,
                            stderr=subprocess.PIPE, text=capture)
    if result.returncode:
        detail = result.stderr if capture else result.stderr.decode(errors="replace")
        raise ValueError(f"{cmd[0]} failed: {detail.strip()[-1800:]}")
    return result.stdout


def probe(path, kind):
    data = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                           "-of", "json", str(path)], capture=True))
    for stream in data["streams"]:
        if stream["codec_type"] == kind and not stream.get("disposition", {}).get("attached_pic"):
            for value in (stream.get("duration"), data.get("format", {}).get("duration")):
                try:
                    duration = float(value)
                except (ValueError, TypeError):
                    continue
                if math.isfinite(duration) and duration > 0:
                    return stream["index"], duration
    raise ValueError(f"No timed {kind} stream in {path.name}.")


def render(clips, audio, cuts, video_streams, audio_stream, dest, width, height, total_frames):
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-filter_complex_threads", "1"]
    for input_ in [*clips, audio]:
        cmd += ["-i", str(input_)]
    graph = []
    for i, index in enumerate(video_streams):
        uses = [j for j, cut in enumerate(cuts) if cut.clip == i]
        if not uses:
            continue
        chain = (f"[{i}:{index}]fps={FPS},scale={width}:{height}:"
                 "force_original_aspect_ratio=increase:force_divisible_by=2,"
                 f"crop={width}:{height},setsar=1,format=yuv420p")
        if len(uses) > 1:
            chain += f",split={len(uses)}"
        graph.append(chain + "".join(f"[src{j}]" for j in uses))
    for j, cut in enumerate(cuts):
        end = cut.source_frame + cut.frames
        graph.append(f"[src{j}]trim=start_frame={cut.source_frame}:end_frame={end},"
                     f"setpts=PTS-STARTPTS[v{j}]")
    graph.append("".join(f"[v{j}]" for j in range(len(cuts))) +
                 f"concat=n={len(cuts)}:v=1:a=0[v]")
    seconds = f"{total_frames/FPS:.6f}"
    graph.append(f"[{len(clips)}:{audio_stream}]atrim=end={seconds},asetpts=PTS-STARTPTS[a]")
    cmd += ["-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "fast", "-crf", "19", "-threads", "2",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(dest)]
    run(cmd)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--clips", nargs="+", required=True, type=Path, help="Local video files")
    cli.add_argument("--music", required=True, type=Path, help="Local audio file")
    cli.add_argument("--bpm", required=True, type=float, help="Tempo of the soundtrack")
    cli.add_argument("--beat-offset", type=float, default=0, help="Seconds to a known beat or drop")
    cli.add_argument("--beats-per-cut", type=int, default=2)
    cli.add_argument("--duration", type=float, default=12, help="Seconds, 1–60")
    cli.add_argument("--width", type=int, default=1080)
    cli.add_argument("--height", type=int, default=1920)
    cli.add_argument("--output", required=True, type=Path, help="New .mp4 path; parent must exist")
    args = cli.parse_args(argv)
    try:
        if not 1 <= args.duration <= 60:
            raise ValueError("Duration must be between 1 and 60 seconds.")
        if any(not 144 <= x <= 3840 or x % 2 for x in (args.width, args.height)):
            raise ValueError("Use even dimensions between 144 and 3840.")
        if args.width * 16 != args.height * 9:
            raise ValueError("Use a vertical 9:16 resolution.")
        if not all(shutil.which(x) for x in ("ffmpeg", "ffprobe")):
            raise ValueError("Install FFmpeg and ffprobe and add both to PATH.")
        dest = args.output.resolve()
        report = dest.with_suffix(".timeline.json")
        if dest.suffix.lower() != ".mp4" or not dest.parent.is_dir():
            raise ValueError("Output must be an .mp4 path in an existing folder.")
        if dest.exists() or report.exists():
            raise ValueError("Output video or timeline already exists. Choose a new output name.")
        clips = [p.resolve(strict=True) for p in args.clips]
        if len(set(clips)) != len(clips):
            raise ValueError("List each clip only once.")
        audio = args.music.resolve(strict=True)
        if not all(p.is_file() for p in [*clips, audio]):
            raise ValueError("Clips and music must be local files.")
        frames = round(args.duration * FPS)
        footage = [probe(p, "video") for p in clips]
        audio_idx, audio_seconds = probe(audio, "audio")
        if audio_seconds < frames / FPS:
            raise ValueError("Music is shorter than the requested edit.")
        cuts = plan([math.floor(length * FPS + 1e-6) for _, length in footage],
                    frames, args.bpm, args.beat_offset, args.beats_per_cut)
        timeline = dict(fps=FPS, duration_frames=frames, bpm=args.bpm,
                        beat_offset_seconds=args.beat_offset, beats_per_cut=args.beats_per_cut,
                        clips=[p.name for p in clips], music=audio.name,
                        cuts=[asdict(c) for c in cuts])
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            rendered = Path(tmp) / "render.mp4"
            render(clips, audio, cuts, [index for index, _ in footage], audio_idx,
                   rendered, args.width, args.height, frames)
            with report.open("x", encoding="utf-8") as handle:
                json.dump(timeline, handle, indent=2)
                handle.write("\n")
            # Exclusive create also protects a user file created during rendering.
            created = False
            try:
                with dest.open("xb") as target:
                    created = True
                    with rendered.open("rb") as source:
                        shutil.copyfileobj(source, target)
            except OSError:
                if created:
                    dest.unlink(missing_ok=True)
                report.unlink(missing_ok=True)
                raise
        print(f"Rendered {len(cuts)} cuts to {dest.name}; timings: {report.name}")
    except (OSError, ValueError) as exc:
        cli.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
