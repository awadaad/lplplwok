"""Generate and freeze two distinct unseen inputs for subsequent independent editors."""
import json
from pathlib import Path
import subprocess
import sys
import wave
import cv2
import numpy as np
from blind import freeze


def prepare(root, tuning, i):
    (root/'footage').mkdir(parents=True)
    name=['Prism','Tide'][i]
    (root/'brief.txt').write_text(f'{name}. Make an eight-second fast instrumental montage. '
        'Open on a clear shape in motion, build to the strongest accent and end cleanly. '
        'Use the supplied music from the start without changing speed. No added text. '
        'Landscape 640 by 360 at 30 fps. Use only the supplied footage and track.')
    rng=np.random.default_rng(1081+i)
    sr=48000
    beat=[.4,.6][i]
    mix=np.zeros(8*sr)
    for n,start in enumerate(np.arange(.03,7.99,beat/2)):
        a=round(start*sr)
        x=np.arange(min(sr,len(mix)-a))/sr
        freq=[73.42,98,87.31,110][(n//6+i)%4]
        voice=.16*np.sin(2*np.pi*freq*x)*np.exp(-7*x)
        voice+=.1*np.sin(2*np.pi*[2,3,5,4][n%4]*freq*x)*np.exp(-10*x)
        if n%4 in ([0,2,3] if i else [0,2]):
            voice+=.5*np.sin(2*np.pi*(56*x+1.6*(1-np.exp(-65*x))))*np.exp(-17*x)
        if n%4==2:
            voice+=.23*rng.standard_normal(len(x))*np.exp(-30*x)
        mix[a:a+len(x)]+=voice
    with wave.open(str(root/'music.wav'),'wb') as f:
        f.setparams((1,2,sr,0,'NONE',''))
        f.writeframes((np.tanh(mix)*30000).astype('<i2').tobytes())
    proc=subprocess.Popen(['ffmpeg','-v','error','-f','rawvideo','-pix_fmt','bgr24','-s','640x360','-r','30',
        '-i','-','-c:v','libx264','-pix_fmt','yuv420p','-crf','16',str(root/'footage'/(name+'.mp4'))],stdin=subprocess.PIPE)
    for frame in range(720):
        j=frame//90
        t=frame/30
        im=np.full((360,640,3),(32,13,7),np.uint8)
        for k in range(42):
            col=(int(100+145*k/42),int(175+75*np.sin(k/9+t)),int(150+90*np.cos(k/8+j)))
            if i:
                x=np.arange(640)
                y=180+65*np.sin(x/90+t*3+k*.11)+44*np.cos(x/44-t*(2+j%3)+k*.08)+3*(k-21)
                points=np.stack((x,y),axis=1)
            else:
                theta=np.arange(4+j%5)*2*np.pi/(3+j%5)+t*(1+j%3)+k*.075
                points=np.stack((np.cos(theta),np.sin(theta)),axis=1)*(30+4*k)+[320+100*np.sin(t),180+40*np.cos(t*2)]
            cv2.polylines(im,[points.astype('int32')],not i,col,2,cv2.LINE_AA)
        proc.stdin.write(im.tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError('Encoding failed')
    freeze(root,tuning)


if __name__=='__main__':
    for i,name in enumerate(('Prism','Tide')):
        prepare(Path(sys.argv[1])/name,Path(sys.argv[2]),i)
