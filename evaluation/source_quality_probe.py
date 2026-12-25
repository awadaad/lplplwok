"""Measure ambiguous layout/overlay cues and actual low-resolution controls.

Use the same explicitly silent, authorized NASA source excerpts as cloud_pilot.
Do not download or retain media; the caller owns the temporary test directory.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def run(root):
    root = root.resolve()
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    os.environ.update(EDITOR_DATA=str(root/"source-quality-data"),
                      EDITOR_AI="off",EDITOR_VISION="off",EDITOR_POSE="off",
                      EDITOR_MATTE="off")
    import editor_ai as e
    import numpy as np

    def assess(path):
        info=e.media_info(path)
        assert info["has_video"] and not info["has_audio"]
        v=e.analyze_video(path,info)
        extra=e.clip_extra_quality(path,info)
        bins,score,reasons=e.quality_scores(v,extra,v["box"])
        # These are the exact old layout/edge deductions, reported separately,
        # not a purported ground-truth detector or a preference score.
        layout=e._ramp(v["q_content"],[(.5,.2),(.6,.35),(.85,1.)])
        if v["q_border_ui"]>.03:
            layout=min(layout,.25)
        overlay=e._ramp(v["q_wm"],[(.02,1.),(.035,.4)])
        return dict(score=score,median_window=float(np.median(bins)),
                    size=[info.get("native_w",info["w"]),info.get("native_h",info["h"])],
                    display_size=[info["w"],info["h"]],
                    factors={k:round(float(v[k]),5) for k in ("q_content","q_wm","q_border_ui","q_area")},
                    old_layout_factor=layout,old_overlay_factor=overlay,
                    reasons=reasons,advisories=e.quality_advisories(v))

    files=sorted((root/"sources").glob("0*.mp4"))
    assert len(files)>=3
    ambiguous=0
    controls=0
    with tempfile.TemporaryDirectory(dir=root,prefix="quality-controls-") as tmp:
        for i,path in enumerate(files):
            baseline=assess(path)
            small=Path(tmp)/f"{i}-small.mp4"
            subprocess.run([e.FFMPEG,"-v","error","-nostdin","-i",str(path),
                            "-an","-vf","scale=-2:240","-c:v","libx264",
                            "-preset","fast",str(small)],check=True)
            control=assess(small)
            if baseline["old_layout_factor"]<.6 or baseline["old_overlay_factor"]<.6:
                assert baseline["advisories"], baseline
                ambiguous+=1
            assert not any("watermark" in x or "screen recording" in x for x in baseline["reasons"])
            assert "resolution" in control["reasons"],control
            assert control["score"] < baseline["score"],(path.name,baseline,control)
            controls+=1
            print("SOURCE QUALITY "+json.dumps(dict(source=path.name,original=baseline,
                                                    low_resolution=control)),flush=True)
    assert ambiguous>=3 and controls==len(files),(ambiguous,controls)
    print("SOURCE QUALITY CALIBRATION "+json.dumps(dict(sources=len(files),
          ambiguous_old_deductions=ambiguous,lower_resolution_controls=controls)),flush=True)


if __name__=="__main__":
    run(Path(sys.argv[1]))
