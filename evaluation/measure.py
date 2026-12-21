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


def orbit_visibility(path):
    """Fixture-only proxy for an exposed wing near the center of the portrait crop.

    Measure solid bright patches in decoded pixels independently of the tracker.
    A flash or text can fool this probe. Always inspect the image sequence too.
    """
    cap = cv2.VideoCapture(str(path))
    areas = []
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            h, w = gray.shape
            if (w, h) != (360, 640):
                raise ValueError('Expected portrait Orbit replay at 360x640')
            core = gray[h//5:4*h//5, w//5:4*w//5]
            solid = cv2.boxFilter((core > 135).astype(np.float32), -1, (11,11))
            areas.append(int((solid > .9).sum()))
    finally:
        cap.release()
    if not areas:
        raise ValueError('No decoded frames')
    visible = np.asarray(areas) >= 500
    return dict(frames=len(areas), bright_core_frames=int(visible.sum()),
                opening_second=int(visible[:30].sum()))


def reveal_comparison(before, after, accents, fps):
    """Report planned reveal timing separately from decoded visibility."""
    def selected(folder):
        trials = json.loads((folder/'history.json').read_text())['records']
        winner, = (r for r in trials if r['selected'])
        return winner
    a, b = selected(before), selected(after)
    def sources(record):
        return [(s['src'], s['s'], s['dur'], s['span']) for s in record['timeline']]
    first = 0.
    peaks = []
    for shot in b['timeline']:
        if shot.get('reveal_s') is not None:
            frame = round(first*fps) + round(shot['reveal_s']*fps)
            distance = min(abs(frame/fps-t) for t in accents)
            peaks.append(dict(frame=frame, nearest_accent_ms=round(distance*1000, 3)))
        first += shot['dur']
    return dict(same_source_windows=sources(a)==sources(b),
                same_decoded_audio=a['metrics']['audio_hash']==b['metrics']['audio_hash'],
                peaks=peaks)


def register_crop(source, portrait):
    """Locate a full-height unrotated crop in its decoded source, without tracker data."""
    h, w = source.shape[:2]
    oh, ow = portrait.shape[:2]
    scale = oh / h
    width = ow / scale
    if not 16 <= width < w:
        raise ValueError('Invalid portrait geometry')
    gray = cv2.cvtColor(source,cv2.COLOR_BGR2GRAY)
    small = cv2.warpAffine(cv2.cvtColor(portrait,cv2.COLOR_BGR2GRAY),
                           np.float32([[1/scale,0,0],[0,1/scale,0]]),(int(width),h))
    # Search all horizontal positions, even when the subject has been cropped out.
    # Row subsampling bounds cost. A repetitive or blank view cannot establish position.
    scores = cv2.matchTemplate(gray[::3], small[::3], cv2.TM_CCOEFF_NORMED)[0]
    left = int(np.argmax(scores))
    score = float(scores[left])
    alternate = np.abs(np.arange(len(scores))-left) > width*.08
    gap = score - float(np.max(scores[alternate], initial=-1.))
    if not np.isfinite(score+gap) or score < .80 or gap < .01:
        raise ValueError(f'Uncertain registration (match {score:.4f}, margin {gap:.4f})')
    return left + width/2, score, gap


def drift_stats(trace, fps):
    """Separate fully exposed frames from deliberately obstructed portions."""
    error = np.abs([f['offset'] for f in trace])
    clear = np.array([f['cover']=='clear' for f in trace])
    radius = np.array([f['radius'] for f in trace])
    if not clear.any():
        raise ValueError('No unoccluded frames to score')
    recovery = []
    for i in range(1,len(trace)):
        if not clear[i] or clear[i-1]:
            continue
        # The first frame in a stable three-frame run within 10% of output width.
        delay = None
        for j in range(i,len(trace)-2):
            if not clear[j:j+3].all():
                break
            if (error[j:j+3] <= .1).all():
                delay = round((j-i)*1000/fps,1)
                break
        recovery.append(delay)
    return dict(clear=int(clear.sum()), obstructed=int((~clear).sum()),
                mean_pct=round(float(error[clear].mean()*100),2),
                p95_pct=round(float(np.percentile(error[clear],95)*100),2),
                clipped=int(((error+radius > .5) & clear).sum()),
                center_out=int(((error > .5) & clear).sum()),
                fully_out=int(((error-radius > .5) & clear).sum()),
                recovery_ms=recovery)


def measure_tracking(source_path, output_path, cases, fps):
    """Score paired constant-speed frames. Designed for Transit, not arbitrary edits."""
    source = cv2.VideoCapture(str(source_path))
    result = cv2.VideoCapture(str(output_path))
    measured = {}
    try:
        if any(cap.get(cv2.CAP_PROP_FPS)!=fps for cap in (source,result)):
            raise ValueError('Unexpected frame rate')
        for label, annotations in cases.items():
            trace = []
            for i, truth in enumerate(annotations):
                a, src = source.read()
                b, frame = result.read()
                if not a or not b:
                    raise ValueError(f'Short decode at {label} frame {i}')
                width = frame.shape[1]*src.shape[0]/frame.shape[0]
                try:
                    cx, score, gap = register_crop(src,frame)
                except ValueError as exc:
                    raise ValueError(f'{label} frame {i}: {exc}') from exc
                trace.append(dict(cover=truth['cover'],offset=(truth['x']-cx)/width,
                                  radius=truth['half_width']/width,
                                  crop_x=cx, match=score, margin=gap))
            measured[label] = dict(metrics=drift_stats(trace,fps),trace=trace)
        if result.read()[0]:
            raise ValueError('Unexpected extra output frames')
    finally:
        source.release()
        result.release()
    return measured
