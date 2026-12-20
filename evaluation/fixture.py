"""Original 3D gate flight and stereo synth score. No third-party footage."""
import json
from pathlib import Path
import subprocess
import wave
import cv2 as cv
import numpy as np


def generate(folder):
    folder.mkdir(exist_ok=True,parents=True)
    rng=np.random.default_rng(413)
    rate=48000
    t=np.arange(8*rate)/rate
    track=np.zeros((len(t),2))
    hits=[]
    for i in range(32):
        start=i*.25+(.065 if i in (6,14,22,30) else 0)
        x=t[:min(rate,len(t)-round(start*rate))]
        pitch=[55,55,65.406,49][i//8]
        bass=2*np.pi*x*pitch
        tone=.12*(np.sin(bass)+.36*np.sin(2*bass))*np.exp(-5*x)
        lead=bass*[4,6,8,12,8,6,4,3][i%8]
        tone+=.08*np.tanh(2*np.sin(lead))*np.exp(-10*x)
        noise=rng.normal(size=len(x))
        tone+=.055*np.diff(noise,prepend=0)*np.exp(-55*x)
        if i%2==0:
            hits.append(start)
            if i%4==0:
                tone+=.64*np.sin(2*np.pi*(52*x+2.6*(1-np.exp(-58*x))))*np.exp(-14*x)
            else:
                tone+=(.23*noise+.28*np.sin(181*2*np.pi*x))*np.exp(-23*x)
        a=round(start*rate)
        track[a:a+len(x)]+=tone[:,None]
    track[8000:,1]+=track[:-8000,0]*.15
    with wave.open(str(folder/'pulse.wav'),'wb') as f:
        f.setparams((2,2,rate,0,'NONE',''))
        f.writeframes((np.tanh(track*1.35)*30000).astype('<i2').tobytes())
    (folder/'accents.json').write_text(json.dumps(hits))
    w,h=640,360
    pipe=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','bgr24','-s','640x360','-r','30','-i','-','-vcodec','libx264','-crf','15','-pix_fmt','yuv420p',str(folder/'Orbit.mp4')],stdin=subprocess.PIPE)
    stars=rng.uniform([-6,-5,0],[6,5,21],(240,3))
    for k in range(720):
        section=k//90
        u=k%90/30
        speed=[4,9,6,13,5,11,7,10][section]
        angle=section+u*.44
        center=np.array([320+80*np.sin(angle*2),180+40*np.cos(angle)])
        im=np.full((h,w,3),(23,8,6),np.uint8)
        colors=[(255,215,38),(77,45,255),(255,60,205),(50,180,255)]
        for x,y,z in stars:
            depth=(z-u*speed)%21+.1
            if depth>1:
                a=np.array([x,y])*245/depth
                cv.line(im,tuple((center+a).astype(int)),tuple((center+a*(1+.02*speed/depth)).astype(int)),(123,94,83),1,cv.LINE_AA)
        for j in reversed(range(12)):
            z=(j+1)*2-u*speed%2
            theta=np.arange(9)*np.pi/4+angle+j*.055
            points=center+np.stack([np.cos(theta),np.sin(theta)],1)*640/(z+.1)
            col=colors[(section+(j+int(u*speed/2))%2)%4]
            cv.polylines(im,[points.astype('int32')],True,tuple(int(c*min(1,6/z)) for c in col),max(1,int(10/z)),cv.LINE_AA)
        # Banked, faceted racing craft
        roll=np.sin(u*2+section)*.45
        anchor=np.array([320+132*np.sin(u*1.55+section),190+56*np.cos(2.6*u+section)])
        rot=np.array([[np.cos(roll),np.sin(roll)],[-np.sin(roll),np.cos(roll)]])
        scale=(1+.38*np.sin(u*2+section))*(.9+.3*(section%2))
        def poly(vertices,c):
            pts=anchor+np.array(vertices)@rot*scale
            cv.fillConvexPoly(im,pts.astype('int32'),c,cv.LINE_AA)
        for sign in (-1,1):
            b=sign
            poly([(0,-49),(b*97,31),(b*15,23),(0,31)],(114,73,76))
            poly([(0,-49),(b*16,17),(b*89,28)],(240,225,199) if b==1 else (187,133,109))
            poly([(b*15,22),(b*86,28),(b*35,34)],(19,15,29))
            poly([(b*16,24),(b*63,28),(b*26,30)],(60,77,255))
        poly([(0,-41),(16,19),(0,26),(-16,19)],(47,23,20))
        poly([(-11,25),(11,25),(0,58+7*np.sin(k))],(255,208,38))
        poly([(-7,24),(7,24),(0,41)],(255,255,255))
        glow=cv.resize(cv.GaussianBlur(cv.resize(im,(160,90)),(9,9),2),(w,h))
        pipe.stdin.write(cv.addWeighted(im,.94,glow,.65,0).tobytes())
    pipe.stdin.close()
    assert pipe.wait()==0


if __name__=='__main__':
    import sys
    generate(Path(sys.argv[1]))
