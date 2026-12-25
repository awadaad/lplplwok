"""Measure explicitly approved, silent, local references on disk then retain only index evidence.

Usage: python evaluation/curated_corpus.py /path/manifest.json --data /path/editor-data
No media downloads are performed here. The manifest must be reviewed by the
operator and use relative file paths in its own directory. Keep source files
in a disposable folder; this tool does not delete anything.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def progress(message=None, *, stage=False, frac=None):
    """Match the editor's progress callback, including keyword-only updates."""
    if message:
        print(message, flush=True)
    elif frac is not None:
        print(f"Model download: {frac:.0%}", flush=True)


def run(manifest, data, model=None):
    manifest=manifest.resolve()
    data=data.resolve()
    os.environ["EDITOR_DATA"]=str(data)
    if model:
        os.environ.update(EDITOR_AI="auto",EDITOR_AI_MODEL=model)
    else:
        os.environ["EDITOR_AI"]="off"
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    import editor_ai as editor
    from studio import references,curated_references

    rows=json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(rows,list) or not 1<=len(rows)<=100:
        raise ValueError("Expected 1–100 reviewed manifest entries")
    if model:
        assert editor.ai_ready(progress), editor.AI.get("issue")
    processed=[]
    with references.Index(editor.CACHE/"reference_index.sqlite3") as index:
        for row in rows:
            if row.get("approved_visual_only") is not True:
                raise ValueError("Reference not approved")
            path=(manifest.parent/row["file"]).resolve()
            if not path.is_relative_to(manifest.parent) or path.stat().st_size>384*1024*1024:
                raise ValueError("Reference outside manifest directory or size limit")
            raw=subprocess.check_output([editor.FFPROBE,"-v","error","-show_entries",
                "stream=codec_type:format=duration","-of","json",str(path)],timeout=60)
            probe=json.loads(raw)
            streams=[s["codec_type"] for s in probe["streams"]]
            if "video" not in streams or "audio" in streams:
                raise ValueError("Curated pilot requires genuinely video-only files")
            duration=float(probe["format"]["duration"])
            start=time.monotonic()
            style,scope=curated_references.measure(str(path),duration,editor.measure_clip,
                    ask=editor.ai_look_at_edit if model else None,metadata=row)
            if model and (not (style.get("ai") or {}).get("content") or style["ai"]["content"].strip().casefold()=="unknown"):
                raise ValueError("Missing real visual-model description")
            source=dict(row,source_duration=duration,sample_windows=scope)
            if not index.register_curated_visual(path,source,style):
                raise ValueError("Provenance or sample validation failed")
            processed.append(dict(title=row["title"],scope=scope,duration=duration,
                                  shot=style.get("shot"),cuts=style["cuts"],
                                  pace_shots=style["pace_shots"],pace_coverage=style["pace_coverage"],
                                  observed_hold_max=style["observed_hold_max"],cut_density=style["cut_density"],
                                  description=(style.get("ai") or {}).get("content"),
                                  seconds=round(time.monotonic()-start,2)))
            print("CURATED PROFILE "+json.dumps(processed[-1]),flush=True)
        counts=index.stats()
        records=[dict(payload=json.loads(r["payload"]),profile=json.loads(r["profile"]))
                 for r in index.db.execute("SELECT payload,profile FROM refs WHERE mode='curated-visual-only' ORDER BY key")]
    print("CURATED COUNTS "+json.dumps(counts),flush=True)
    print("CURATED EVIDENCE "+json.dumps(records,ensure_ascii=True),flush=True)
    return processed


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest",type=Path)
    p.add_argument("--data",type=Path,required=True)
    p.add_argument("--model")
    a=p.parse_args()
    run(a.manifest,a.data,a.model)
