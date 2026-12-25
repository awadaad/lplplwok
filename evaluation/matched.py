"""Private, preregistered AI-versus-independent-human playback study.

All media must be supplied locally and authorized. No acquisition, generation,
upload, recruitment or fabricated ratings. Hashes detect exact-byte changes;
the organizer must verify rights, expertise, independence and source compliance.
"""
import argparse
from fractions import Fraction
import hashlib
import html
import json
import math
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
import time

LABELS = ("ai", "human")
FIELDS = {
    "overall": "Which edit would you choose to replay or share?",
    "hook": "Which opening captured your attention?",
    "story": "Which communicated the clearer, more compelling story?",
    "clips": "Which chose and ordered shots better?",
    "flow": "Which felt smoother and more intentional?",
    "sync": "Which used the supplied audio better?",
    "effects": "Which effects served the footage better?",
    "impact": "Which was more emotionally or visually striking?",
}
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
ESSENCE_SCHEMA = "decoded_av_v1"
SOURCE_SCHEMA = "decoded_visual_source_v1"
BALLOT_SCHEMA = "anonymous_packet_code_v1"
PAGE_SCHEMA = "anonymous_packet_page_sha256_v1"
# Only self-contained local demuxers. No playlists, concat or external URLs.
SOURCE_FORMATS = ("mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts,mpeg,ogg,flv,asf,gif,"
                  "png_pipe,jpeg_pipe,bmp_pipe,webp_pipe,tiff_pipe,wav,mp3,flac,aac,aiff,ac3,eac3,opus")
SOURCE_TEXT = {"", ".txt", ".md", ".json", ".csv", ".yaml", ".yml", ".xml", ".srt", ".vtt"}
SOURCE_MAX_FILES = 2048
SOURCE_MAX_FILE_BYTES = 2*1024**3
SOURCE_MAX_FRAME_PIXELS = 4096*4096
SOURCE_MAX_FRAMES = 18000
SOURCE_MAX_ITEM_PIXELS = 12_000_000_000
SOURCE_MAX_TOTAL_PIXELS = 120_000_000_000
SOURCE_MAX_SECONDS = 900
SOURCE_MAX_ITEM_SECONDS = 150


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False).encode("utf-8")).hexdigest()


def filehash(path):
    require(path.is_file() and not path.is_symlink(), f"Not a regular local file: {path.name}")
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    require(path.is_file() and not path.is_symlink(), f"Missing or invalid file: {path.name}")
    return json.loads(path.read_text(encoding="utf-8"))


def write_new(path, value):
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, sort_keys=True, indent=2, ensure_ascii=False)
        f.write("\n")


def valid_id(value):
    return isinstance(value, str) and ID.fullmatch(value) is not None


PANEL = "human_panel_v1"
REHEARSAL = "rehearsal_v1"
LEGACY = "legacy_case_mix"


def panel_design(cases):
    """Preregister who is compared within each genre; IDs and counts only."""
    coverage, editors = {}, {}
    for c in cases:
        genre = coverage.setdefault(c["genre"], {})
        editor = c["human_editor"]
        genre[editor] = genre.get(editor, 0) + 1
        editors[editor] = editors.get(editor, 0) + 1
    n = len(cases)
    errors = []
    if n < 12 or len(coverage) < 3 or len(editors) < 3:
        errors.append("Need at least 12 cases, 3 genres and 3 independent human editors.")
    if any(len(c["reviewers"]) < 6 for c in cases):
        errors.append("Need at least six independent assigned reviewers for every case.")
    for genre, cells in sorted(coverage.items()):
        total = sum(cells.values())
        if len(cells) < 2 or min(cells.values()) < 2:
            errors.append(f"{genre}: use at least two editors and two cases per represented editor.")
        if 2*max(cells.values()) > total:
            errors.append(f"{genre}: one editor supplies more than half of the cases.")
        if 2*total > n:
            errors.append(f"{genre}: one genre supplies more than half of the full panel.")
    for editor, count in sorted(editors.items()):
        if count < 3:
            errors.append(f"{editor}: use at least three independent source groups.")
    return {"eligible": not errors, "issues": errors, "genre_editor_cases": coverage}


def enforce_panel(plan):
    if plan.get("study_mode") == PANEL:
        require((design := panel_design(plan["cases"]))["eligible"],
                "Unbalanced preregistered human panel: " + "; ".join(design["issues"]))


def agreement(counts):
    """Descriptive agreement only; reviewer pairs are not independent trials."""
    n = sum(counts.values())
    pairs = n*(n-1)//2
    agree = sum(k*(k-1)//2 for k in counts.values())
    return {"agreeing_pairs": agree, "pairs": pairs, "fraction": agree/pairs if pairs else None}


def validate(plan):
    require(isinstance(plan, dict) and set(plan) in ({"build", "cases"}, {"build", "cases", "study_mode"}),
            "Invalid protocol fields")
    if "study_mode" in plan:
        require(plan["study_mode"] in (PANEL, REHEARSAL), "Unknown study mode")
    require(isinstance(plan["build"], str) and COMMIT.fullmatch(plan["build"]),
            "Freeze an exact AI build commit")
    require(plan["build"] != "0"*40, "Null Git object cannot identify an AI build")
    require(isinstance(plan["cases"], list) and plan["cases"], "At least one case required")
    seen, groups, reviewers, editors = set(), set(), set(), set()
    for c in plan["cases"]:
        require(isinstance(c, dict) and set(c) == {"id", "genre", "source_group", "width", "height",
                "fps", "frames", "human_editor", "reviewers", "audio"}, "Invalid case fields")
        for field in ("id", "genre", "source_group", "human_editor"):
            require(valid_id(c[field]), f"Invalid case {field}")
        require(c["id"] not in seen and c["source_group"] not in groups,
                "Cases and source groups must be distinct")
        require(all(type(c[k]) is int for k in ("width", "height", "fps", "frames")),
                "Use integer format/length values")
        require(64 <= c["width"] <= 4096 and 64 <= c["height"] <= 4096 and
                c["width"] % 2 == c["height"] % 2 == 0 and c["fps"] in (24, 25, 30, 50, 60)
                and c["fps"] <= c["frames"] <= 180 * c["fps"], "Unsupported playback format")
        require(c["audio"] in ("sound", "silent"), "Specify sound or silent playback")
        r = c["reviewers"]
        require(isinstance(r, list) and len(r) >= 2 and len(r) % 2 == 0 and
                all(valid_id(x) for x in r) and len(set(r)) == len(r),
                "Each case needs an even number of distinct reviewer IDs")
        require(not reviewers.intersection(r), "Use fresh independent reviewers for each case")
        reviewers.update(r)
        seen.add(c["id"])
        groups.add(c["source_group"])
        editors.add(c["human_editor"])
    require(not editors.intersection(reviewers), "Editors cannot be reviewers")
    require(plan["build"] not in editors and plan["build"] not in reviewers,
            "AI build identifier cannot also identify a human editor or reviewer")
    return plan


def local_dir(path):
    require(path.is_dir() and not path.is_symlink(), f"Missing or symlinked directory: {path.name}")
    return path


def inputs(root, case):
    folder = local_dir(local_dir(root / "cases") / case["id"])
    brief = folder / "brief.txt"
    require(brief.is_file() and not brief.is_symlink() and brief.read_text(encoding="utf-8").strip(),
            "Provide a nonempty brief")
    media = local_dir(folder / "assets")
    files = sorted(media.iterdir())
    require(files, "Supply authorized source media")
    hashes = {p.name: filehash(p) for p in files}
    require(len(set(hashes.values())) == len(hashes), "Duplicate source bytes in case")
    return {"brief": filehash(brief), "assets": hashes}


def tuning_files(tuning):
    paths = sorted(local_dir(tuning).rglob("*"))
    require(not any(p.is_symlink() for p in paths), "Tuning corpus must contain regular local files")
    return [p for p in paths if p.is_file()]


def exact_framehash(head, tail, timeout):
    """Keep every decoded picture on modern and older FFmpeg respectively.

    FFmpeg 9 removed -vsync. Retry with its equivalent older option only
    when the modern flag itself is explicitly unrecognized, never for a
    damaged stream, another unsupported option, a timeout or decode failure.
    Keep the total deadline across attempts and stderr private.
    """
    deadline = time.monotonic()+timeout
    for flag in (["-fps_mode", "passthrough"], ["-vsync", "0"]):
        remaining = deadline-time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(head+flag+tail,timeout)
        try:
            return subprocess.run(head+flag+tail,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                  encoding="utf-8",errors="replace",timeout=remaining).stdout
        except subprocess.CalledProcessError as error:
            if flag[0] != "-fps_mode" or not re.search(r"(?im)^\s*Unrecognized option ['\"]fps_mode['\"]\.?\s*$",
                                                       error.stderr or ""):
                raise


def visual_source_identity(path, budget):
    """Hash the complete native decoded visual sequence, ignoring container tags.

    This is exact-source evidence, not a perceptual match. No external media,
    audio decoding or partial-frame guesses. Full sequence only, with bounded
    file count, encoded size, decoded pixels/frames and elapsed time.
    """
    def uncertain(reason):
        return {"status": "unverified", "reason": reason}
    if budget["files"] >= SOURCE_MAX_FILES or time.monotonic() >= budget["deadline"]:
        return uncertain("overall source audit budget exhausted")
    budget["files"] += 1
    if path.stat().st_size > SOURCE_MAX_FILE_BYTES:
        return uncertain("source exceeds encoded size budget")
    options = ["-protocol_whitelist", "file,pipe", "-format_whitelist", SOURCE_FORMATS]
    try:
        streams = json.loads(subprocess.check_output(["ffprobe", "-v", "error", *options, "-show_streams",
                            "-of", "json", "-i", str(path)], stderr=subprocess.DEVNULL,
                            timeout=min(30, max(.1, budget["deadline"]-time.monotonic()))))["streams"]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        # Ordinary supplied corpus notes are not visual media. Do not follow
        # playlists or referenced paths; unknown binary files abstain.
        if path.suffix.casefold() in SOURCE_TEXT and path.stat().st_size <= 1024**2:
            try:
                text = path.read_text(encoding="utf-8")
                if "\0" not in text:
                    return {"status": "nonvisual"}
            except (OSError, UnicodeError):
                pass
        return uncertain("unsupported or unverified local media")
    videos = [x for x in streams if x.get("codec_type") == "video" and
              not (x.get("disposition") or {}).get("attached_pic")]
    if not videos and any(x.get("codec_type") == "audio" for x in streams):
        return {"status": "nonvisual"}  # shared music/silence isn't shared footage
    if len(videos) != 1:
        return uncertain("expected one unambiguous visual stream")
    v = videos[0]
    width, height, pix = v.get("width"), v.get("height"), v.get("pix_fmt")
    if (type(width) is not int or type(height) is not int or not 1 <= width <= 4096 or
            not 1 <= height <= 4096 or width*height > SOURCE_MAX_FRAME_PIXELS or
            not isinstance(pix, str) or not re.fullmatch(r"[a-zA-Z0-9_]+", pix)):
        return uncertain("unsupported native visual geometry or pixel format")
    pixels = width*height
    limit = min(SOURCE_MAX_FRAMES, SOURCE_MAX_ITEM_PIXELS//pixels, budget["pixels"]//pixels)
    if limit < 1 or time.monotonic() >= budget["deadline"]:
        return uncertain("decoded source audit budget exhausted")
    try:
        # An extra frame proves that the budget was exceeded rather than
        # silently hashing only a prefix. +pix_fmt forbids lossy conversion.
        raw = exact_framehash(["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-copyts", *options, "-noautorotate",
                 "-i", str(path), "-map", f"0:{v['index']}", "-an", "-sn", "-dn"], ["-noautoscale",
                 "-frames:v", str(limit+1), "-c:v", "rawvideo", "-pix_fmt", "+"+pix, "-threads:v", "1",
                 "-f", "framehash", "-hash", "sha256", "-"],
                 timeout=min(SOURCE_MAX_ITEM_SECONDS, max(.1, budget["deadline"]-time.monotonic())))
        lines = raw.splitlines()
        require("#hash: SHA256" in lines and f"#dimensions 0: {width}x{height}" in lines,
                "Unverified native decoded format")
        frames = []
        for line in lines:
            if line.startswith("#"):
                continue
            fields = [x.strip() for x in line.split(",")]
            require(len(fields) == 6 and fields[0] == "0" and SHA256.fullmatch(fields[-1]) and int(fields[4]) > 0,
                    "Invalid native frame hash")
            frames.append((int(fields[4]), fields[-1]))
        budget["pixels"] -= min(budget["pixels"], len(frames)*pixels)
        if not frames or len(frames)>limit or len({size for size, _ in frames})!=1:
            return uncertain("incomplete or over-budget native visual sequence")
        return {"status": "visual", "visual": digest({"schema": SOURCE_SCHEMA, "size": [width,height],
                        "pixel_format": pix, "frames": frames})}
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        budget["pixels"] = max(0, budget["pixels"]-limit*pixels)
        return uncertain("bounded native visual decode failed")


def recorded_source_identity(frozen):
    """Validate complete sealed source inventories; legacy/partial records abstain."""
    entry = frozen.get("source_identity")
    if entry is None and "source_identity" not in frozen:
        return False
    require(isinstance(entry, dict) and set(entry)=={"schema", "tuning", "cases"} and entry["schema"]==SOURCE_SCHEMA and
            isinstance(entry["tuning"], dict) and entry["tuning"] and isinstance(entry["cases"], dict) and
            set(entry["cases"])==set(frozen["inputs"]), "Invalid sealed source identity inventory")
    def inspect(record, expected):
        require(isinstance(record, dict) and isinstance(expected,str) and SHA256.fullmatch(expected) and
                record.get("sha256")==expected, "Source identity does not match frozen file")
        status = record.get("status")
        if status=="visual":
            require(set(record)=={"sha256", "status", "visual"} and isinstance(record["visual"],str) and
                    SHA256.fullmatch(record["visual"]), "Invalid sealed native visual identity")
            return record["visual"], True
        if status=="nonvisual":
            require(set(record)=={"sha256", "status"}, "Invalid nonvisual source record")
            return None, True
        require(status=="unverified" and set(record)=={"sha256", "status", "reason"} and
                isinstance(record["reason"],str) and 0<len(record["reason"])<=160, "Invalid source coverage record")
        return None, False
    tuning = [inspect(r,h) for h,r in entry["tuning"].items()]
    seen = {h for h,_ in tuning if h is not None}
    used = set(entry["tuning"])
    complete = bool(seen) and all(ok for _,ok in tuning)
    for case, records in entry["cases"].items():
        assets = frozen["inputs"][case]["assets"]
        require(isinstance(records,dict) and set(records)==set(assets), "Source coverage differs from frozen assets")
        found = [inspect(records[name], sha) for name,sha in assets.items()]
        current = {h for h,_ in found if h is not None}
        require(not used.intersection(assets.values()), "Source overlaps sealed tuning or another held-out case")
        require(not seen.intersection(current), "Decoded visual source overlaps tuning or another held-out case")
        used.update(assets.values()); seen.update(current)
        complete &= bool(current) and all(ok for _,ok in found)
    return complete


def source_inventory(root, tuning, tune_hashes, frozen):
    budget = {"files": 0, "pixels": SOURCE_MAX_TOTAL_PIXELS, "deadline": time.monotonic()+SOURCE_MAX_SECONDS}
    cache = {}
    def observe(path, sha):
        if sha not in cache:
            cache[sha] = dict(sha256=sha, **visual_source_identity(path,budget))
        require(filehash(path)==sha, "Source bytes changed during visual identity audit")
        return cache[sha]
    inventory = {"schema": SOURCE_SCHEMA, "tuning": {sha: observe(p,sha) for p,sha in tune_hashes.items()}, "cases": {}}
    for case in frozen["protocol"]["cases"]:
        files = frozen["inputs"][case["id"]]["assets"]
        folder = root/"cases"/case["id"]/"assets"
        inventory["cases"][case["id"]] = {name: observe(folder/name,sha) for name,sha in files.items()}
        require(inputs(root,case)==frozen["inputs"][case["id"]], "Held-out inputs changed during source identity audit")
    require(tuning_files(tuning)==list(tune_hashes) and all(filehash(p)==h for p,h in tune_hashes.items()),
            "Tuning corpus changed during source identity audit")
    return inventory


def freeze(root, tuning):
    plan = validate(read(root / "protocol.json"))
    # New studies must explicitly declare real human-panel intent before edits;
    # previously frozen, externally recorded keys retain their original policy.
    plan = dict(plan, study_mode=plan.get("study_mode", REHEARSAL))
    enforce_panel(plan)
    tune_hashes = {p: filehash(p) for p in tuning_files(tuning)}
    used = set(tune_hashes.values())
    require(used, "Supply the actual tuning corpus for exact duplicate checks")
    manifests = {}
    for case in plan["cases"]:
        folder = root / "cases" / case["id"]
        require(not any((folder / f"{label}{suffix}").exists()
                        for label in LABELS for suffix in (".mp4", ".json")),
                "Freeze before submitting edits")
        manifest = inputs(root, case)
        hashes = set(manifest["assets"].values())
        require(not hashes.intersection(used), "Source overlaps tuning or another held-out case")
        used.update(hashes)
        manifests[case["id"]] = manifest
    frozen = {"protocol": plan, "inputs": manifests}
    frozen["source_identity"] = source_inventory(root,tuning,tune_hashes,frozen)
    source_recorded = recorded_source_identity(frozen)
    require(plan["study_mode"]!=PANEL or source_recorded,
            "Human panel requires complete bounded visual source identity in supplied tuning and held-out media")
    # The source audit can be lengthy; do not seal an early case that changed
    # while later cases were being decoded or already has a submitted cut.
    for case in plan["cases"]:
        folder = root/"cases"/case["id"]
        require(inputs(root,case)==manifests[case["id"]], "Held-out inputs changed during source identity audit")
        require(not any((folder/f"{label}{suffix}").exists() for label in LABELS for suffix in (".mp4", ".json")),
                "Freeze before submitting edits")
    write_new(root / "frozen-study.json", frozen)
    return digest(frozen)


def case_token(frozen, case):
    return digest({"protocol": digest(frozen), "case": case,
                   "inputs": frozen["inputs"][case["id"]]})


def media_check(path, case):
    from subprocess import check_output
    streams = json.loads(check_output(["ffprobe", "-v", "error", "-count_frames",
                    "-show_streams", "-of", "json", str(path)]))["streams"]
    video = [s for s in streams if s["codec_type"] == "video"]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    require(len(video) == 1 and len(audio) == 1, "Use exactly one video and one audio stream")
    v, a = video[0], audio[0]
    duration = case["frames"] / case["fps"]
    require((v["width"], v["height"]) == (case["width"], case["height"]) and
            Fraction(v["avg_frame_rate"]) == case["fps"] and
            Fraction(v["r_frame_rate"]) == case["fps"] and
            int(v.get("nb_read_frames", 0)) == case["frames"], "Incorrect dimensions, cadence or frame count")
    require(abs(float(v["duration"]) - duration) <= 1 / case["fps"] and
            abs(float(a["duration"]) - duration) <= 1 / case["fps"], "Incorrect stream duration")
    require(abs(float(v.get("start_time", 0))) <= 1 / case["fps"] and
            abs(float(a.get("start_time", 0))) <= 1 / case["fps"], "Unexpected stream offset")
    # Aggregate frame-rate fields alone cannot detect variable-rate gaps.
    frames = json.loads(check_output(["ffprobe", "-v", "error", "-select_streams", "v:0",
                       "-show_frames", "-show_entries", "frame=best_effort_timestamp_time",
                       "-of", "json", str(path)]))["frames"]
    timestamps = [float(f["best_effort_timestamp_time"]) for f in frames]
    require(len(timestamps) == case["frames"] and
            all(abs(t - timestamps[0] - i / case["fps"]) <= .001
                for i, t in enumerate(timestamps)), "Nonuniform decoded frame cadence")
    # Probe the decoded stream, not just the presence of an AAC track.
    # This is only digital signal presence, never music provenance or quality.
    from subprocess import PIPE, Popen
    with Popen(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0",
                "-f", "s16le", "-acodec", "pcm_s16le", "-"], stdout=PIPE) as decoder:
        signal = False
        for block in iter(lambda: decoder.stdout.read(65536), b""):
            signal = signal or any(block)
        require(decoder.wait() == 0, "Audio decode failed")
    if case["audio"] == "silent":
        require(not signal, "Silent protocol requires silent audio")
    else:
        require(signal, "Sound protocol requires non-silent decoded audio")


def attestations(folder, frozen, case):
    token = case_token(frozen, case)
    hashes = {}
    for label in LABELS:
        path = folder / (label + ".mp4")
        expected = {"input_digest": token, "media_sha256": filehash(path),
                    "author": frozen["protocol"]["build"] if label == "ai" else case["human_editor"],
                    "same_inputs": True, "authorized": True}
        attestation = read(folder / (label + ".json"))
        require(attestation == expected, f"{label} attestation does not match frozen inputs or master")
        hashes[label] = expected["media_sha256"]
        media_check(path, case)
    require(hashes["ai"] != hashes["human"], "Duplicate masters")
    return hashes


def packet_page(brief, code, audio):
    body = ('<!doctype html><meta charset="utf-8"><title>Playback study</title>'
            '<style>body{background:#121822;color:white;font:18px system-ui;max-width:760px;'
            'margin:2rem auto}video{width:100%;max-height:70vh}select,button{padding:.5rem}</style>'
            '<h1>Playback study</h1><p>' + html.escape(brief) + '</p>'
            '<p>Watch both in order on the same display and volume. Choose A, B or tie. '
            'Do not consult others or view labelled versions.</p>')
    for letter in "AB":
        body += f'<h2>{letter}</h2><video controls preload="metadata" src="{letter}.mp4"></video>'
    body += '<form>'
    for field, question in FIELDS.items():
        if field == "sync" and audio == "silent":
            continue
        body += (f'<p>{question} <select required name="{field}"><option value="">Choose</option>'
                 '<option>A</option><option>B</option><option>tie</option></select></p>')
    body += ('<p><label><input type="checkbox" required name="independent" value="yes">'
             'I am the assigned independent reviewer and have not seen labelled versions or made either edit.'
             '</label></p><button>Save ballot</button></form><script>'
             'document.querySelector("form").onsubmit=e=>{e.preventDefault();'
             'const data=Object.fromEntries(new FormData(e.target));'
             f'data.packet_code="{code}";'
             'const a=document.createElement("a");'
             'a.href=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:"application/json"}));'
             f'a.download="{code}.json";a.click();}};</script>')
    return body


def neutralize(path, dest, case):
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0", "-map", "0:a:0",
                    "-map_metadata", "-1", "-map_chapters", "-1", "-c:v", "libx264",
                    "-crf", "15", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k",
                    str(dest)], check=True)
    media_check(dest, case)


def playback_essence(path, case):
    """Strict identity of the actual normalized pictures and PCM, including clocks.

    FFmpeg hashes the decoded yuv420p frames and float PCM blocks, not the
    compressed packets or the container metadata. Keep the two streams in
    their own temporal orders, ignoring mux interleaving and encoder tags.
    No image/audio bytes are retained. This is exact equality, not perceptual
    similarity; do not reject legitimate close alternatives.
    """
    probe = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams",
                       "-of", "json", str(path)], timeout=30))["streams"]
    videos = [x for x in probe if x.get("codec_type") == "video"]
    audios = [x for x in probe if x.get("codec_type") == "audio"]
    require(len(videos) == len(audios) == 1 and videos[0].get("pix_fmt") == "yuv420p",
            "Cannot establish normalized decoded playback identity")
    video, audio = videos[0], audios[0]
    # The normalized frame and PCM bytes alone cannot distinguish different
    # color interpretation, sample geometry, or speaker arrangement.
    interpretation = [video.get(k) for k in ("color_range", "color_space", "color_transfer",
                    "color_primaries", "chroma_location")]
    interpretation += [audio.get(k) for k in ("sample_rate", "channels", "channel_layout")]
    raw = exact_framehash(["ffmpeg", "-v", "error", "-nostdin", "-copyts", "-i", str(path),
              "-map", "0:v:0", "-map", "0:a:0"], ["-c:v", "rawvideo", "-pix_fmt", "yuv420p",
              "-threads:v", "1", "-c:a", "pcm_f32le", "-f", "framehash", "-hash", "sha256", "-"], timeout=900)
    headers, rows = {0: {}, 1: {}}, {0: [], 1: []}
    require("#hash: SHA256" in raw.splitlines(), "Decoded playback hash format not supported")
    for line in raw.splitlines():
        if line.startswith("#"):
            h = re.fullmatch(r"#(tb|media_type|codec_id|dimensions|sar|sample_rate|channel_layout_name|channel_layout) ([01]): (.+)", line)
            if h:
                name, stream, value = h.groups()
                require(name not in headers[int(stream)], "Duplicate decoded playback header")
                headers[int(stream)][name] = value
            continue
        fields = [x.strip() for x in line.split(",")]
        require(len(fields) == 6 and fields[0] in ("0", "1") and SHA256.fullmatch(fields[-1]),
                "Invalid decoded playback frame hash")
        stream = int(fields[0])
        try:
            dts, pts, duration, size = map(int, fields[1:5])
            clock = Fraction(headers[stream]["tb"])
            require(clock > 0 and duration > 0 and size > 0, "Invalid decoded playback timestamp or size")
        except (ValueError, KeyError, ZeroDivisionError) as error:
            raise ValueError("Invalid decoded playback timestamp or size") from error
        rows[stream].append([str(dts*clock), str(pts*clock), str(duration*clock), size, fields[-1]])
    expected_size = case["width"]*case["height"]*3//2
    require(headers[0].get("media_type") == "video" and headers[0].get("codec_id") == "rawvideo" and
            headers[0].get("dimensions") == f"{case['width']}x{case['height']}" and "sar" in headers[0] and
            headers[1].get("media_type") == "audio" and headers[1].get("codec_id") == "pcm_f32le" and
            "sample_rate" in headers[1] and any(k in headers[1] for k in ("channel_layout_name", "channel_layout")) and
            len(rows[0]) == case["frames"] and all(r[3] == expected_size for r in rows[0]) and rows[1],
            "Incomplete decoded playback identity")
    # The time bases above are normalized to rational seconds. Retain the
    # exact per-frame timing and PCM block boundaries conservatively.
    fmt = [{k: v for k, v in headers[i].items() if k != "tb"} for i in (0, 1)]
    return digest({"schema": ESSENCE_SCHEMA, "format": fmt, "interpretation": interpretation,
                   "video": rows[0], "audio": rows[1]})


def recorded_essence(key, cases):
    """Validate the sealed decoded-identity inventory; old keys only abstain."""
    entry = key.get("playback_essence")
    if entry is None and "playback_essence" not in key:
        return False
    require(isinstance(entry, dict) and set(entry) == {"schema", "cases"} and entry["schema"] == ESSENCE_SCHEMA and
            isinstance(entry["cases"], dict) and set(entry["cases"]) == set(cases),
            "Invalid sealed playback identity inventory")
    hashes = []
    for pair in entry["cases"].values():
        require(isinstance(pair, dict) and set(pair) == set(LABELS) and
                all(isinstance(h, str) and SHA256.fullmatch(h) for h in pair.values()),
                "Invalid sealed playback identity pair")
        hashes.extend(pair.values())
    require(len(hashes) == len(set(hashes)), "Repeated decoded playback identity in sealed key")
    return True


def pack(root, output, preregistered):
    frozen = read(root / "frozen-study.json")
    require(digest(frozen) == preregistered, "Frozen protocol differs from externally recorded digest")
    plan = validate(frozen["protocol"])
    enforce_panel(plan)
    source_recorded = recorded_source_identity(frozen)
    require(plan.get("study_mode")!=PANEL or source_recorded, "Human panel requires preregistered complete visual source identity")
    require(not output.exists(), "Use a fresh output directory")
    # Validate all inputs and submissions before any viewer files are created.
    masters = {}
    for c in plan["cases"]:
        require(inputs(root, c) == frozen["inputs"][c["id"]], "Held-out inputs changed")
        masters[c["id"]] = attestations(root / "cases" / c["id"], frozen, c)
    all_hashes = [h for pair in masters.values() for h in pair.values()]
    require(len(set(all_hashes)) == len(all_hashes), "Repeated masters across cases")
    rng = secrets.SystemRandom()
    assignments, playback, essence, pages = {}, {}, {}, {}
    seen_essence = set()
    output.parent.mkdir(parents=True, exist_ok=True)
    # Stage entire packet atomically; failures leave no half-built study.
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "packets"
        stage.mkdir()
        for c in plan["cases"]:
            folder = root / "cases" / c["id"]
            renders = {}
            for label in LABELS:
                dst = Path(tmp) / (c["id"] + "-" + label + ".mp4")
                neutralize(folder / (label + ".mp4"), dst, c)
                renders[label] = dst
            # Recheck source master hashes after transcoding.
            require(all(filehash(folder / (l + ".mp4")) == masters[c["id"]][l]
                        for l in LABELS), "Masters changed while packaging")
            playback[c["id"]] = {l: filehash(p) for l, p in renders.items()}
            # Different source container bytes are not two independent cuts.
            # Compare exactly what reviewers will see/hear after neutralization.
            identity = {l: playback_essence(p, c) for l, p in renders.items()}
            require(len(set(identity.values())) == len(LABELS) and not seen_essence.intersection(identity.values()),
                    "Duplicate decoded playback within or across cases")
            seen_essence.update(identity.values())
            essence[c["id"]] = identity
            orders = [LABELS, tuple(reversed(LABELS))] * (len(c["reviewers"]) // 2)
            rng.shuffle(orders)
            for reviewer, order in zip(c["reviewers"], orders):
                code = secrets.token_hex(16)
                require(code not in assignments, "Duplicate packet code")
                public = stage / code
                public.mkdir()
                mapping = dict(zip("AB", order))
                assignments[code] = {"case": c["id"], "reviewer": reviewer, "order": mapping}
                for letter, label in mapping.items():
                    shutil.copyfile(renders[label], public / (letter + ".mp4"))
                page = public / "index.html"
                page.write_text(
                    packet_page((folder / "brief.txt").read_text(encoding="utf-8"), code, c["audio"]),
                    encoding="utf-8")
                pages[code] = filehash(page)
            require(inputs(root, c) == frozen["inputs"][c["id"]], "Inputs changed while packaging")
        key = {"frozen": frozen, "preregistered": preregistered, "masters": masters,
               "playback": playback, "playback_essence": {"schema": ESSENCE_SCHEMA, "cases": essence},
               "ballot_schema": BALLOT_SCHEMA,
               "packet_pages": {"schema": PAGE_SCHEMA, "hashes": pages},
               "assignments": assignments}
        write_new(stage / "private.json", key)
        stage.rename(output)
    return digest(key)


def binomial_tail(wins, count):
    return sum(math.comb(count, k) for k in range(wins, count + 1)) / (2 ** count)


def retained_packet_hashes(root, key, cases):
    """Check the organizer's retained A/B copies against the sealed assignment.

    This is exact local byte identity, not proof of what any viewer actually
    watched. Missing, unreadable, swapped or altered files abstain on a human
    claim while preserving separately reported numerical ballot arithmetic.
    """
    assignments = key["assignments"]
    report = {"verified": False, "expected_files": 2*len(assignments),
              "checked_files": 0, "matching_files": 0,
              "missing_or_unreadable": 0, "mismatched_files": 0}
    playback = key.get("playback")
    if (not isinstance(playback,dict) or set(playback)!=set(cases) or
            any(not isinstance(pair,dict) or set(pair)!=set(LABELS) or
                any(not isinstance(h,str) or not SHA256.fullmatch(h) for h in pair.values())
                for pair in playback.values())):
        return dict(report,status="sealed playback hash inventory missing or invalid")
    hashes=[h for pair in playback.values() for h in pair.values()]
    if len(set(hashes))!=len(hashes):
        return dict(report,status="sealed playback hash inventory repeats a file")
    for code, assignment in assignments.items():
        folder=root/code
        if not root.is_dir() or root.is_symlink() or not folder.is_dir() or folder.is_symlink():
            report["missing_or_unreadable"] += 2
            continue
        for side in "AB":
            expected=playback[assignment["case"]][assignment["order"][side]]
            try:
                actual=filehash(folder/(side+".mp4"))
            except (OSError,ValueError):
                report["missing_or_unreadable"] += 1
                continue
            report["checked_files"] += 1
            if actual==expected:
                report["matching_files"] += 1
            else:
                report["mismatched_files"] += 1
    report["verified"]=(report["matching_files"]==report["expected_files"])
    report["status"]=("exact retained playback copies verified" if report["verified"] else
                      "retained playback copies missing, unreadable or mismatched")
    return report


def retained_packet_page_hashes(root, key):
    """Seal the actual brief, neutral presentation and ballot-export page.

    Retaining an exact page is not proof of what any viewer saw. Missing or
    changed pages with otherwise valid media and votes cannot authorize a
    blinded claim. Historical keys without this inventory reproduce numbers only.
    """
    codes = set(key["assignments"])
    report = {"verified": False, "expected_pages": len(codes), "checked_pages": 0,
              "matching_pages": 0, "missing_or_unreadable": 0, "mismatched_pages": 0}
    entry = key.get("packet_pages")
    if (not isinstance(entry,dict) or set(entry)!={"schema","hashes"} or entry["schema"]!=PAGE_SCHEMA
            or not isinstance(entry["hashes"],dict) or set(entry["hashes"])!=codes
            or any(not isinstance(h,str) or not SHA256.fullmatch(h) for h in entry["hashes"].values())):
        return dict(report,status="sealed presentation page inventory missing or invalid")
    hashes=entry["hashes"]
    if len(set(hashes.values()))!=len(hashes):
        return dict(report,status="sealed presentation page inventory repeats a page")
    for code, expected in hashes.items():
        folder=root/code
        if not root.is_dir() or root.is_symlink() or not folder.is_dir() or folder.is_symlink():
            report["missing_or_unreadable"] += 1
            continue
        try:
            actual=filehash(folder/"index.html")
        except (OSError,ValueError):
            report["missing_or_unreadable"] += 1
            continue
        report["checked_pages"] += 1
        if actual==expected:
            report["matching_pages"] += 1
        else:
            report["mismatched_pages"] += 1
    report["verified"]=(report["matching_pages"]==report["expected_pages"])
    report["status"]=("exact retained presentation pages verified" if report["verified"] else
                      "retained presentation pages missing, unreadable or mismatched")
    return report


def tally(keypath, ballots, recorded_key):
    key = read(keypath)
    require(digest(key) == recorded_key, "Private assignment key differs from recorded digest")
    frozen = key["frozen"]
    require(digest(frozen) == key["preregistered"], "Frozen protocol digest mismatch")
    plan = validate(frozen["protocol"])
    enforce_panel(plan)
    cases = {c["id"]: c for c in plan["cases"]}
    essence_recorded = recorded_essence(key, cases)
    source_recorded = recorded_source_identity(frozen)
    # A filename can be renamed, copied or confused with another assignment.
    # New keys seal a schema that binds the anonymous packet code inside the
    # ballot to the original filename. It does not authenticate a person.
    ballot_bound = "ballot_schema" in key
    require(not ballot_bound or key["ballot_schema"] == BALLOT_SCHEMA,
            "Unknown sealed ballot binding schema")
    assignments = key["assignments"]
    require(all(re.fullmatch(r"[a-f0-9]{32}", code) for code in assignments),
            "Invalid packet code")
    supplied = {p.stem: p for p in local_dir(ballots).glob("*.json")}
    require(set(supplied) <= set(assignments), "Unassigned ballot")
    per_case = {}
    for c in cases.values():
        roster = [a for a in assignments.values() if a["case"] == c["id"]]
        orders = [a["order"] for a in roster]
        require(sorted(a["reviewer"] for a in roster) == sorted(c["reviewers"]) and
                orders.count(dict(zip("AB", LABELS))) == len(roster) // 2 and
                orders.count(dict(zip("BA", LABELS))) == len(roster) // 2,
                "Roster or counterbalancing changed")
        counts = {f: {"ai": 0, "human": 0, "tie": 0}
                  for f in FIELDS if f != "sync" or c["audio"] == "sound"}
        per_case[c["id"]] = {"genre": c["genre"], "assigned": len(roster),
                             "received": 0, "preferences": counts}
    display_choices = {"A": 0, "B": 0, "tie": 0}
    for code, a in assignments.items():
        require(a["case"] in cases, "Unknown case assignment")
        if code not in supplied:
            continue
        row = per_case[a["case"]]
        vote = read(supplied[code])
        fields = set(row["preferences"]) | {"independent"}
        if ballot_bound:
            require(isinstance(vote, dict) and vote.get("packet_code") == code,
                    "Missing or mismatched anonymous ballot packet code")
            fields.add("packet_code")
        require(isinstance(vote, dict) and set(vote) == fields and
                vote["independent"] == "yes", "Incomplete ballot or missing independence declaration")
        for f, counts in row["preferences"].items():
            require(vote[f] in ("A", "B", "tie"), "Invalid ballot choice")
            counts["tie" if vote[f] == "tie" else a["order"][vote[f]]] += 1
        display_choices[vote["overall"]] += 1
        row["received"] += 1
    retained = retained_packet_hashes(keypath.parent,key,cases)
    pages = retained_packet_page_hashes(keypath.parent,key)
    wins = 0
    genre_wins, editor_wins, audio_wins = {}, {}, {}
    complete = True
    for case_id, row in per_case.items():
        votes = row["preferences"]["overall"]
        closed = row["received"] == row["assigned"]
        complete &= closed
        # Treat tied or abstaining preference conservatively: strict AI majority of all.
        won = closed and votes["ai"] > row["assigned"] / 2
        row["ai_strict_majority"] = won
        wins += int(won)
        # Compare *decoded author votes* within each case, not A/B letters:
        # order is intentionally balanced so the same preference appears both ways.
        row["overall_agreement"] = agreement(votes)
        editor = cases[case_id]["human_editor"]
        for table, tag in ((editor_wins, editor), (genre_wins, row["genre"]),
                           (audio_wins, cases[case_id]["audio"])):
            subgroup = table.setdefault(tag, [0, 0])
            subgroup[0] += int(won)
            subgroup[1] += 1
    n = len(cases)
    p = binomial_tail(wins, n)
    sufficient = (n >= 12 and len(genre_wins) >= 3 and
                  all(count >= 3 for _, count in genre_wins.values()) and
                  len({c["human_editor"] for c in cases.values()}) >= 3 and
                  all(len(c["reviewers"]) >= 6 for c in cases.values()))
    gate = (complete and sufficient and p <= .05 and
            all(w > total / 2 for w, total in genre_wins.values()))
    design = panel_design(plan["cases"])
    mode = plan.get("study_mode", LEGACY)
    panel_numeric = bool(gate and design["eligible"] and
                         all(w > total/2 for w, total in editor_wins.values()))
    panel_passed = (mode == PANEL and panel_numeric and essence_recorded and source_recorded
                    and ballot_bound and retained["verified"] and pages["verified"])
    # Keep historical frozen keys reproducible, but never upgrade them to panel
    # evidence. Rehearsals disclose the arithmetic and cannot pass a human gate.
    return {"build": plan["build"], "study_mode": mode, "cases": per_case, "case_wins": wins,
            "human_editor_case_wins": editor_wins, "audio_condition_case_wins": audio_wins,
            "panel_design": design,
            "decoded_playback_identity_recorded": essence_recorded,
            "decoded_source_identity_recorded": source_recorded,
            "anonymous_ballot_binding_recorded": ballot_bound,
            "retained_packet_hashes_verified": retained["verified"],
            "retained_packet_hashes": retained,
            "retained_packet_pages_verified": pages["verified"],
            "retained_packet_page_hashes": pages,
            "presentation_choice_counts": display_choices,
            "case_mix_numerical_threshold": bool(gate),
            "panel_numerical_threshold": panel_numeric,
            "human_panel_preference_threshold_passed": panel_passed,
            "case_count": n, "genre_wins": genre_wins, "complete": complete,
            "study_size_gate": sufficient, "one_sided_case_sign_test_p": p if complete else None,
            "preference_threshold_passed": bool(gate and ballot_bound and retained["verified"] and pages["verified"]) if mode == LEGACY else panel_passed,
            "limitation": "Anonymous packet codes detect misassigned files, not a person's identity. "
                          "Distinct declared role IDs and a non-null build SHA do not authenticate participants, "
                          "prove commit existence, or prove that engine was executed. "
                          "Retained-file and presentation-page hashes do not establish what a viewer saw or watched. "
                          "Conditional on organizer-verified independence, expertise, authorization, "
                          "representativeness and matched source use. Not universal human superiority."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="mode", required=True)
    for mode, fields in (("audit-plan", ("root",)), ("freeze", ("root", "tuning")), ("token", ("root", "case")),
                         ("pack", ("root", "output", "digest")),
                         ("tally", ("key", "ballots", "digest"))):
        sub = subs.add_parser(mode)
        for f in fields:
            sub.add_argument(f, type=Path if f in ("root", "tuning", "output", "key", "ballots") else str)
    a = parser.parse_args()
    if a.mode == "audit-plan":
        plan = validate(read(a.root / "protocol.json"))
        print(json.dumps({"study_mode": plan.get("study_mode", REHEARSAL),
                          "panel_design": panel_design(plan["cases"])}, indent=2))
    elif a.mode == "freeze":
        print(freeze(a.root, a.tuning))
    elif a.mode == "token":
        frozen = read(a.root / "frozen-study.json")
        case = next(c for c in frozen["protocol"]["cases"] if c["id"] == a.case)
        print(case_token(frozen, case))
    elif a.mode == "pack":
        print(pack(a.root, a.output, a.digest))
    else:
        print(json.dumps(tally(a.key, a.ballots, a.digest), indent=2))


if __name__ == "__main__":
    main()
