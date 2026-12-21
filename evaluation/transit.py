"""Generate original side-on street scenes and replay a fixed portrait edit offline."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

import cv2 as cv
import numpy as np


W, H, FPS, SECONDS = 960, 540, 30, 3
COUNT = FPS * SECONDS
CASES = ('night', 'day', 'overpass', 'viaduct')
AA = cv.LINE_AA


def color(code):
    return tuple(bytes.fromhex(code)[::-1])


def city(rng, day):
    """Two depth planes, a fixed overhead sign and a reflective road."""
    stops = [0, 130, 280, 310, 335, H]
    palette = (['7facbf','ffbe92','fff4d3','efc29c','d59673','795968'] if day else
               ['0c0b27','292061','eb5180','3c2353','382039','101127'])
    gradient = np.array([np.interp(np.arange(H),stops,c) for c in zip(*map(color,palette))])
    scene = np.tile(gradient.T[:,None,:], (1,W+160,1)).astype('uint8')
    cv.circle(scene,(732 if day else 390,157),53,color('ffefd1' if day else 'ff7688'),-1,AA)
    for layer, ink in enumerate(('c38b86','895c6d','61425a') if day else ('46265a','2b1f49','151530')):
        x = 0
        while x < scene.shape[1]:
            width = int(rng.integers(16,54))
            y = int(rng.integers(75+layer*46,248+layer*10))
            cv.rectangle(scene,(x,y),(x+width,282),color(ink),-1)
            if rng.random() < .35:
                cv.line(scene,(x+7,y),(x+7,y-28),color(ink),2)
                cv.circle(scene,(x+7,y-28),1,color('ffd494'),-1)
            for py in range(y+5,275,9):
                for px in range(x+4,x+width-4,9):
                    if rng.random() < .25:
                        cv.line(scene,(px,py),(px+3,py),color('ffdeaf' if day else '5084bd'),1,AA)
            x += width
    for y,thickness in [(277,3),(291,8),(302,2)]:
        cv.line(scene,(0,y),(scene.shape[1],y),color('625365' if day else '13152a'),thickness)
    for _ in range(400):
        x,y = int(rng.integers(0,W+160)),int(rng.integers(340,H))
        cv.line(scene,(x,y),(x+int(rng.integers(6,70)),y),
                color('af806d' if day else '452948'),1,AA)
    scene = cv.GaussianBlur(scene,(5,5),1)
    for x in (238,758):
        cv.line(scene,(x,125),(x,278), color('2e2842'),6)
        cv.rectangle(scene,(x-55,124),(x+55,190),color('29233b'),-1)
        cv.rectangle(scene,(x-52,127),(x+52,187),color('eb9262' if day else '1fa5ca'),2)
        for dx in (-30,0,30):
            cv.polylines(scene,[np.int32([[x+dx-8,139],[x+dx+8,157],[x+dx-8,175]])],
                         False,color('ffbe6a' if day else '7eeaf5'),7,AA)
    return scene


def coupe(im, x, direction, day, angle):
    """Side profile, wheel contact at y=338. Extents are x +/- 80, excluding lights."""
    def point(a,b):
        return x + direction*a, 338+b
    def poly(ink,*vertices):
        cv.fillPoly(im,[np.int32([point(*p) for p in vertices])],color(ink),AA)
    cv.ellipse(im,(x,338),(87,5),0,0,360,color('2c2333' if day else '0e0b20'),-1,AA)
    paint = '142336' if day else 'e6f4ff'
    shadow = '091325' if day else '8785c1'
    poly(paint,(-80,-13),(-77,-34),(-47,-38),(-22,-55),(15,-55),(45,-36),
         (72,-31),(80,-22),(80,-10),(76,-7),(-75,-7))
    poly(shadow,(-80,-14),(-79,-24),(-22,-20),(53,-29),(80,-21),(80,-9),(-76,-7))
    poly('242640' if not day else '3a435a',(-45,-37),(-20,-53),(14,-53),(38,-37))
    poly('ffbc87' if day else '5874b4',(-18,-51),(11,-51),(30,-40),(-18,-45))
    poly(paint,(-21,-37),(-19,-54),(-15,-54),(-16,-37))
    poly('0e1229',(-38,-10),(-13,-16),(30,-16),(40,-10))
    poly('eb4864',(-80,-24),(-80,-32),(-63,-32),(-55,-27))
    poly('fdfffa',(51,-30),(74,-29),(79,-23),(63,-24))
    poly('fa8758' if day else '64edff',(-29,-25),(26,-31),(15,-26),(-27,-22))
    for dx in (-51,52):
        hub = point(dx,-15)
        for r, ink in ((18,'0d0e1e'),(13,'777c99'),(10,'24243b'),(3,'ff7956')):
            cv.circle(im,hub,r,color(ink),-1,AA)
        for a in range(5):
            theta = float(angle)+a*2*math.pi/5
            cv.line(im,hub,(hub[0]+round(11*math.cos(theta)),hub[1]+round(11*math.sin(theta))),
                    color('cfccd7'),1,AA)
    cv.line(im,point(-80,-37),point(-63,-37),color('17172c'),3)
    cv.line(im,point(-71,-37),point(-70,-31),color('17172c'),3)
    cv.line(im,point(80,-26),point(114,-25),color('ffe89e' if day else '89daff'),1,AA)
    cv.line(im,point(-80,-29),point(-115,-29),color('dc4754'),1,AA)


def scene(index, seed):
    rng = np.random.default_rng(seed+index)
    day, blocked = bool(index%2), index >= 2
    direction = -1 if day else 1
    base = city(rng,day)
    phase = rng.uniform(-1,1)
    cross = rng.uniform(.44,.56)
    speed = rng.uniform(340,460)
    half = int(rng.integers(113,131))
    for k in range(COUNT):
        u = k/(COUNT-1)
        scroll = round(80 + direction*(u-.5)*140) if blocked else 80
        im = base[:,scroll:scroll+W].copy()
        progress = u + .07*(math.sin(2*math.pi*u+phase)-math.sin(phase))
        x = round(W*(.5+direction*.60*(progress-.5)))
        for dx in range(-200,W+240,196):
            start = dx - direction*(round(u*410)%196)
            cv.line(im,(start,412),(start+100,412),color('fff0be' if day else 'bd6683'),6,AA)
        coupe(im,x,direction,day,(x+scroll)/15)
        reflection = cv.GaussianBlur(im[268:338][::-1],(11,31),6)
        im[338:408] = cv.addWeighted(im[338:408],.78,reflection,.22,0)
        cover = 'clear'
        if blocked:
            post = round(W/2-direction*(u-cross)*SECONDS*speed)
            left,right = post-half,post+half
            if left <= x+80 and right >= x-80:
                cover = 'hidden' if left <= x-80 and right >= x+80 else 'partial'
            cv.rectangle(im,(left,0),(right,H),color('482f43' if day else '0a0c1d'),-1)
            for edge in (left+7,right-9):
                cv.line(im,(edge,0),(edge,H),color('bc796a' if day else '3c385d'),4)
            for y in range(0,H,85):
                cv.line(im,(left+14,y),(right-14,y),color('57384c' if day else '15192c'),2)
        glow = cv.GaussianBlur(cv.resize(im,(240,135)),(9,9),2.5)
        yield cv.addWeighted(im,.93,cv.resize(glow,(W,H)),.12,0), dict(x=x,half_width=80,cover=cover)


def music(path, seed):
    """Original stereo 160 BPM pulse track."""
    rng = np.random.default_rng(seed)
    rate = 48000
    beat = 18000
    score = np.zeros(SECONDS*len(CASES)*rate)
    for i in range(len(score)//(beat//2)):
        start = i*beat//2
        t = np.arange(min(beat,len(score)-start))/rate
        root = [55,43.654,49,41.203][i//16]
        note = root * 2**([12,19,24,27,19,31,24,19][i%8]/12)
        signal = .13*np.sin(2*np.pi*note*t + 1.4*np.sin(2*np.pi*note*2*t))*np.exp(-15*t)
        if i%2==0:
            signal += .20*np.tanh(2*np.sin(2*np.pi*root*t))*np.exp(-5*t)
            signal += .55*np.sin(2*np.pi*(48*t+2.35*(1-np.exp(-66*t))))*np.exp(-20*t)
        noise = rng.normal(0,1,len(t))
        if i%4==2:
            signal += (.21*noise+.23*np.sin(2*np.pi*178*t))*np.exp(-21*t)
        signal += .045*np.diff(noise,prepend=0)*np.exp(-72*t)
        score[start:start+len(t)] += signal
    stereo = np.repeat(score[:,None],2,axis=1)
    stereo[6750:,1] += .15*score[:-6750]
    with wave.open(str(path),'wb') as f:
        f.setparams((2,2,rate,0,'NONE',''))
        f.writeframes((np.tanh(stereo*1.6)*31000).astype('<i2').tobytes())


def generate(kit, seed):
    kit.mkdir(parents=True,exist_ok=False)
    music(kit/'score.wav',seed)
    data = {}
    cmd = ['ffmpeg','-v','error','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}',
           '-r',str(FPS),'-i','-','-c:v','libx264','-crf','15','-pix_fmt','yuv420p',str(kit/'Transit.mp4')]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as pipe:
        for i,label in enumerate(CASES):
            data[label] = []
            for frame,truth in scene(i,seed):
                pipe.stdin.write(frame.tobytes())
                data[label].append(truth)
        # Keep the end guard in the renderer from retiming the last shot.
        pipe.stdin.write(frame.tobytes()*3)
    if pipe.returncode:
        raise RuntimeError('Fixture encoding failed')
    (kit/'truth.json').write_text(json.dumps(dict(seed=seed,cases=data),indent=2))


def replay(checkout,kit,dest):
    sys.path.insert(0,str(checkout))
    from benchmark import offline
    dest.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as root:
        os.environ.update(EDITOR_DATA=root,EDITOR_FPS=str(FPS),EDITOR_AI='off',EDITOR_RIFE='off',
                          EDITOR_VISION='off')
        import editor_ai as editor
        sys.addaudithook(offline)
        editor.W, editor.H = 540,960
        editor._ENC = 'libx264'
        src = str(kit/'Transit.mp4')
        info = editor.media_info(src)
        plan = [editor.shot(0,i*SECONDS,SECONDS,t0=i*SECONDS,zi=0.) for i in range(len(CASES))]
        style = dict(contrast=1.,grain=0.,glow=0.,loop=True,vignette=False,sharpen=0.)
        editor.render(plan,[src],[info],Path(root),str(kit/'score.wav'),None,dest/'edit.mp4',
                      style,'crop',None,None)
        if style['_render_qc']['held']:
            raise RuntimeError('Unexpected repeated source frame')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='operation',required=True)
    make = commands.add_parser('generate')
    make.add_argument('kit',type=Path)
    make.add_argument('--seed',type=int,default=73)
    render = commands.add_parser('render')
    render.add_argument('checkout',type=Path)
    render.add_argument('kit',type=Path)
    render.add_argument('dest',type=Path)
    args = parser.parse_args()
    if args.operation == 'generate':
        generate(args.kit.resolve(),args.seed)
    else:
        replay(args.checkout.resolve(),args.kit.resolve(),args.dest.resolve())
        from measure import measure_tracking
        truth = json.loads((args.kit/'truth.json').read_text())
        results = measure_tracking(args.kit/'Transit.mp4',args.dest/'edit.mp4',truth['cases'],FPS)
        (args.dest/'trace.json').write_text(json.dumps(results,indent=2))
        for label, record in results.items():
            print(label,record['metrics'])
