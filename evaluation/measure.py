"""Measure selected timelines against the generator's event log, independently of the beat detector."""
import json
from pathlib import Path
import sys
import cv2
import numpy as np


def measure(directory, accents):
    data=json.loads((directory/'history.json').read_text())
    record, = [r for r in data['records'] if r['selected']]
    cap=cv2.VideoCapture(str(directory/'edit.mp4'))
    fps=cap.get(cv2.CAP_PROP_FPS)
    contrast=[]
    brightness=[]
    differences=[]
    previous=None
    while True:
        ok,img=cap.read()
        if not ok:
            break
        gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY)
        contrast.append(gray.std())
        brightness.append(gray.mean())
        if previous is not None:
            differences.append(float(cv2.absdiff(gray,previous).mean()))
        previous=gray
    cap.release()
    shots=record['timeline']
    times=np.rint(np.cumsum([s['dur'] for s in shots])*fps)/fps
    assert round(times[-1]*fps)==len(contrast)
    distances=np.abs(times[:-1,None]-np.asarray(accents)[None,:])
    qc=record['metrics']['faults_s']
    return dict(seed=record['seed'],frames=len(contrast),cut_frames=np.rint(times[:-1]*fps).astype(int).tolist(),
                above_200_luma_frames=int((np.asarray(brightness)>200).sum()),
                dark_opening_frames=int((np.asarray(brightness[:round(.2*fps)])<10).sum()),
                median_cut_change=round(float(np.median(np.asarray(differences)[np.rint(times[:-1]*fps).astype(int)-1])),2),
                aligned=int((distances.min(1)<=1/fps+1e-8).sum()),cuts=len(shots)-1,
                covered=int((distances.min(0)<=1/fps+1e-8).sum()),
                mean_error_ms=round(float(distances.min(1).mean()*1000),2),
                first_source_s=round(shots[0]['s'],3),first_frame_luma_sd=round(float(contrast[0]),2),
                first_200ms_luma_sd=round(float(np.mean(contrast[:round(.2*fps)])),2),
                final_hold_s=round(float(times[-1]-times[-2]),3),
                repeats=len(qc['repeat']),frozen=len(qc['frozen']),
                static_intervals=record['metrics']['near_static_s'])


if __name__=='__main__':
    accents=json.loads(Path(sys.argv[1]).read_text())[1:]
    print(json.dumps({Path(p).name:measure(Path(p),accents) for p in sys.argv[2:]},indent=2))
