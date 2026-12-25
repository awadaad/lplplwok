"""Offline geometry/motion control for the actual temporal-review input; no media downloads.

Run from repository root: python -m evaluation.review_geometry_probe
Encoded masters, silent audio lanes and JPEGs are temporary. No model is called.
"""
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from PIL import Image
from studio import competition, critic


def encode(path, w, h, sar, rotation):
    fps=12
    y,x=np.ogrid[:h,:w]
    radius=.145*min(w*sar,h)
    frames=[]
    for k in range(fps):
        # Disk in DISPLAY pixels; the coded anamorphic target is elliptical.
        cx=w*(.25+.5*k/(fps-1))
        cy=h*(.35+.3*k/(fps-1))
        frames.append(np.where(((x-cx)*sar)**2+(y-cy)**2 <= radius**2,230,65).astype(np.uint8))
    raw=path.with_suffix('.source.mp4') if rotation else path
    args=['ffmpeg','-nostdin','-v','error','-filter_threads','1','-f','rawvideo','-pix_fmt','gray',
          '-s',f'{w}x{h}','-r',str(fps),'-i','pipe:0','-f','lavfi','-i','anullsrc=r=48000:cl=stereo',
          '-map','0:v:0','-map','1:a:0','-vf',f'setsar={sar}','-pix_fmt','yuv420p','-t','1','-threads','1',
          '-c:v','libx264','-c:a','aac',str(raw)]
    subprocess.run(args,check=True,input=np.stack(frames).tobytes(),stderr=subprocess.PIPE,timeout=60)
    if rotation:
        # Metadata-only remux. Older FFmpeg uses an output stream tag.
        head=['ffmpeg','-nostdin','-v','error']
        try:
            subprocess.run(head+['-display_rotation',str(rotation),'-i',str(raw),'-map','0','-c','copy',str(path)],
                           check=True,stderr=subprocess.PIPE,timeout=60)
        except subprocess.CalledProcessError as e:
            if b'Unrecognized option' not in e.stderr and b'Option not found' not in e.stderr:
                raise
            subprocess.run(head+['-i',str(raw),'-map','0','-c','copy','-metadata:s:v:0',f'rotate={rotation}',str(path)],
                           check=True,stderr=subprocess.PIPE,timeout=60)


def measure(sheet,rotation):
    # Recover tile extent from its gray field, not from production sizing math.
    with Image.open(sheet) as im:
        arr=np.asarray(im.convert('L'))
    cell=(arr.shape[1]-25)//4
    ratios=[]; errors=[]
    for col,k in enumerate((1,4,7,10)):
        x0=5+(cell+5)*col
        tile=arr[22:-5,x0:x0+cell]
        by,bx=np.where(tile>45)
        y,x=np.where(tile>150)
        bh,bw=np.ptp(by)+1,np.ptp(bx)+1
        radius_y,radius_x=np.ptp(y)+1,np.ptp(x)+1
        ratios.append(float(radius_x/radius_y))
        centre=((x.mean()-bx.min()+.5)/bw,(y.mean()-by.min()+.5)/bh)
        target=(.25+.5*k/11,.35+.3*k/11)
        if rotation==90:
            target=(target[1],1-target[0])
        errors.append(float(max(abs(c-n) for c,n in zip(centre,target))))
    return dict(circle_ratio=round(float(np.median(ratios)),4),
                max_circle_error=round(max(abs(v-1) for v in ratios),4),
                max_motion_coordinate_error=round(max(errors),4))


def run():
    cases=[('portrait',180,320,1,0),('square',180,180,1,0),
           ('landscape',320,180,1,0),('anamorphic',160,180,2,0),('rotated',320,180,1,90)]
    results={}
    with tempfile.TemporaryDirectory(prefix='editor-review-geometry-') as td:
        for name,w,h,sar,rotation in cases:
            path=Path(td)/(name+'.mp4')
            encode(path,w,h,sar,rotation)
            baseline=dict(path=path,fps=12,duration=1.,qc={},intentional_silence=True,timeline=[dict(t0=0.,dur=1.)])
            # Compare the exact same master in the numerical-only and sheet-enabled paths.
            numeric=competition.inspect_render(dict(baseline,ai=False))
            candidate=dict(baseline,ai=True)
            after=competition.inspect_render(candidate)
            decoded=np.frombuffer(competition.decode_video(str(path)),np.uint8).reshape(-1,54,96)
            old_sheet=path.with_suffix('.legacy.jpg')
            # The old contact layout always interpreted this 96x54 tensor as native 16:9.
            critic.temporal_sheet(decoded,12,baseline['timeline'],old_sheet,display_aspect=16/9)
            before=measure(old_sheet,rotation)
            current=measure(candidate['_motion_sheet'],rotation)
            results[name]=dict(legacy=before,corrected=current,frames=after['frames'],
                silent=after['silent'],same_numerical_qc=numeric==after,
                same_sheet_bytes=old_sheet.read_bytes()==Path(candidate['_motion_sheet']).read_bytes())
    return results


if __name__=='__main__':
    print(json.dumps(run(),indent=2))
