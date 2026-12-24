"""Rendered source-time story-order test on three reviewed silent authored works.

This is a deterministic check of deliberately specified source chronology,
not a semantic classifier or a viewer-preference benchmark. Nothing but
compact numbers and source provenance are retained.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest import mock

CASES=(
    ("pregnancy.webm","Daniel Murillo; CC BY 3.0", "5d4e385fb1f64c3d095cfb29b275b6ae9fd2bdc27b6e7777a3d935b34ebc4384", (5.535,18.452,33.582)),  # pragma: allowlist secret
    ("makeup.webm","Ksenia Pechinina; CC BY 3.0","14189b47e562461f41690d4133a370de8d59551dc66c1731265430d2199b0ea4",(10.801,90.006,163.811)),  # pragma: allowlist secret
    ("sign.webm","Millie Alexandra; CC BY 3.0; reviewed silent edition","82f832a0411896e8bce53183fb5a0e0f0d24cd3c664304a9d378feaa9bf69031",(30.990,61.980,112.803)), # pragma: allowlist secret
)


def run(root):
    root=root.resolve()
    os.environ.update(EDITOR_DATA=str(root/"story-order-data"),EDITOR_AI="off",EDITOR_VISION="off",
                      EDITOR_POSE="off",EDITOR_MATTE="off",EDITOR_RIFE="off",EDITOR_FPS="30")
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    import cv2
    import numpy as np
    import editor_ai as e
    from studio import director,competition
    work=root/"story-order-replay"
    work.mkdir(exist_ok=True)
    subprocess.run([e.FFMPEG,"-v","error","-y","-f","lavfi","-i","anullsrc=r=48000:cl=stereo",
                    "-t","3","-c:a","aac",str(work/"audio_master.m4a")],check=True)
    style=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,
               vignette=False,sharpen=0.)
    def feature(frame):
        h,w=frame.shape[:2]
        cw,ch=min(w,int(h*16/9)),min(h,int(w*9/16))
        x,y=(w-cw)//2,(h-ch)//2
        g=cv2.cvtColor(cv2.resize(frame[y:y+ch,x:x+cw],(48,27),interpolation=cv2.INTER_AREA),
                       cv2.COLOR_BGR2GRAY).astype(np.float32).ravel()
        g-=g.mean()
        return g/max(1e-6,float(np.linalg.norm(g)))
    results=[]
    for filename,credit,digest,times in CASES:
        path=root/"sources"/filename
        with path.open("rb") as f: assert hashlib.file_digest(f,"sha256").hexdigest()==digest
        info=e.media_info(path)
        assert info["has_video"] and not info["has_audio"]
        # These endpoints were previously independently visually inspected.
        # The middle sample is predetermined, not chosen to improve a result.
        anchors={phase:dict(source=0,at=at) for phase,at in zip(director.STORY_PHASES,times)}
        story=dict(status="directed",anchors=anchors)
        plan=[e.shot(0,at-.5,1.,t0=float(i),no_track=True,zi=0.,
                     story_phase=phase,story_target=anchors[phase])
              for i,(phase,at) in enumerate(zip(director.STORY_PHASES,times))]
        expected=[feature(e.grab_frame(path,at)) for at in times]
        def replay(reverse):
            trial=copy.deepcopy(list(reversed(plan)) if reverse else plan)
            for i,p in enumerate(trial):p["t0"]=float(i)
            out=work/(path.stem+("-reverse" if reverse else "-ordered")+".mp4")
            e.render(trial,[str(path)],[info],work,"silent.wav",None,out,
                     dict(style),"crop",None,None)
            actual=director.story_alignment(trial,story,rendered=True)
            qc=e.qc_render(out,trial,[],3.)
            measured=competition.inspect_render(dict(path=str(out),fps=30,duration=3.,timeline=trial,qc=qc,
                        intentional_silence=True,story_alignment=actual))
            # Independent decoded picture evidence: the nearest normalized
            # luminance feature must be the intended source sample, not the
            # other two moments. Never use this as a measure of aesthetics.
            cap=cv2.VideoCapture(str(out))
            rows=[]
            for i,a in enumerate(actual):
                assert a["rendered_evidence"]=="source-time",a
                cap.set(cv2.CAP_PROP_POS_FRAMES,a["output_frame"])
                ok,frame=cap.read()
                assert ok
                f=feature(frame)
                scores=[float(f@q) for q in expected]
                others=[v for j,v in enumerate(scores) if j!=i]
                rows.append(dict(phase=a["phase"],frame=a["output_frame"],source_error=a["source_error_s"],
                                 retained=a["retained"],similarities=[round(v,5) for v in scores],
                                 match=bool(scores[i]>.65 and scores[i]>max(others)+.005)))
            cap.release()
            return dict(reverse=reverse,rows=rows,frames=measured["frames"],silent=measured["silent"],
                        audio_hash=measured["audio_hash"],order=all(a["retained"] for a in actual))
        with mock.patch.multiple(e,W=320,H=180,FPS=30,_ENC="libx264"), \
             mock.patch.object(e,"master_audio",return_value="audio_master.m4a"):
            normal=replay(False)
            reverse=replay(True)
        item=dict(source=filename,credit=credit,source_times=times,normal=normal,reverse=reverse,
                  paired_pass=normal["order"] and not reverse["order"] and all(r["match"] for t in (normal,reverse) for r in t["rows"]))
        assert normal["frames"]==reverse["frames"]==90 and normal["silent"] and reverse["silent"]
        assert normal["audio_hash"]==reverse["audio_hash"]
        assert normal["order"] and not reverse["order"]
        print("SOURCE STORY ORDER "+json.dumps(item,ensure_ascii=True),flush=True)
        results.append(item)
    wins=sum(r["paired_pass"] for r in results)
    print("SOURCE STORY CALIBRATION "+json.dumps(dict(cases=len(results),matched_order_pairs=wins)),flush=True)
    assert wins==len(results),wins

if __name__=="__main__":
    run(Path(sys.argv[1]))
