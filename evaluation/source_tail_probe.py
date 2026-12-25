"""Paired actual-source admission check; the caller provides the exact silent excerpt.
The original pregnancy timelapse is Daniel Murillo, CC BY 3.0. The sample at
8.582s in the late excerpt was independently inspected and contains the parents
holding their baby. No semantic classification or preference is claimed here.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def run(path):
    path=path.resolve()
    root=path.parent
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    os.environ.update(EDITOR_DATA=str(root/"source-tail-data"),EDITOR_AI="off",
                      EDITOR_VISION="off",EDITOR_POSE="off",EDITOR_MATTE="off")
    import editor_ai as e
    import numpy as np
    def inspect(p):
        info=e.media_info(p)
        assert info["has_video"] and not info["has_audio"]
        return e.analyze(p,info,None)
    an=inspect(path)
    # The observed old baseline truncated at 7.75s; the first fully near-black
    # sample of this exact excerpt is 9.75s. The visible reveal precedes it.
    assert an["dead_from"]==9.75,an["dead_from"]
    assert "quiet or dark closing picture (outro unverified)" in an["qadvisories"]
    cs=e.collect_cands([an],2.,np.random.default_rng(919),False)
    selected=[]
    for span in (1.478,.817):
        candidates=e.closing_observation_candidates([an],cs,span)
        assert len(candidates)==1,candidates
        c=candidates[0]
        a,b=c["t"]-span/2,c["t"]+span/2
        assert a>7.8 and b<an["dead_from"] and a<=8.582<=b
        assert e.shot_is_clean(an,a,b) and e.window_penalty(an,a,b,False)<1.5
        selected.append(dict(span=span,center=c["t"],start=a,end=b))
    assert not e.closing_observation_candidates([an],cs,1.478,[(0,8.625)])
    with tempfile.TemporaryDirectory(dir=root,prefix="tail-controls-") as temp:
        trimmed=Path(temp)/"visible-only.mp4"
        subprocess.run([e.FFMPEG,"-v","error","-nostdin","-i",str(path),"-t","9", "-an",
                        "-c:v","libx264","-preset","ultrafast",str(trimmed)],check=True)
        control=inspect(trimmed)
        assert control["dead_from"]>control["dur"],control["dead_from"]
        print("SOURCE TAIL CALIBRATION "+json.dumps(dict(old_cutoff=7.75,
                new_cutoff=an["dead_from"],known_visible_sample=8.582,
                retained_cards=selected,visible_only_duration=control["dur"],
                visible_only_cutoff=control["dead_from"])),flush=True)


if __name__=="__main__":
    run(Path(sys.argv[1]))
