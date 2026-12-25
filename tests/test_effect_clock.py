"""Visual-only absolute layer timing on the actual encoded frame clock."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

W,H,FPS=320,180,60


def create_source(path):
    frames=[]
    for i in range(144):
        frame=np.full((H,W,3),75,np.uint8)
        # A visible moving source landmark outside the title ROI, with no
        # audio or external media. The editor must retain its source timing.
        x=15+i*2%(W-30)
        cv2.rectangle(frame,(x-8,8),(x+8,26),(110,155,130),-1)
        frames.append(frame)
    subprocess.run(['ffmpeg','-v','error','-nostdin','-f','rawvideo','-pix_fmt','bgr24',
                    '-s',f'{W}x{H}','-r',str(FPS),'-i','pipe:0','-an','-threads','1',
                    '-c:v','libx264','-crf','12','-pix_fmt','yuv420p',str(path)],
                   input=np.stack(frames).tobytes(),check=True,stderr=subprocess.PIPE,timeout=60)


def decoded(path):
    data=subprocess.check_output(['ffmpeg','-v','error','-nostdin','-i',str(path),'-an',
                                  '-f','rawvideo','-pix_fmt','bgr24','pipe:1'],timeout=60)
    return np.frombuffer(data,np.uint8).reshape(-1,H,W,3)


def timestamp_evidence(path):
    data=subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_frames',
                                  '-show_entries','frame=best_effort_timestamp_time','-of','json',str(path)],timeout=60)
    return [float(r['best_effort_timestamp_time']) for r in json.loads(data)['frames']]


def render_visual(editor,root,src,first,end,legacy):
    plan=[editor.shot(0,.1,first,t0=0.,zoom='static',zi=0.,no_track=True),
          editor.shot(0,1.05,1.2-first,t0=first,zoom='static',zi=0.,no_track=True)]
    counts=editor.timing.frame_counts([p['dur'] for p in plan],FPS)
    class TypeLayer(editor.TypeLayer):
        def apply(self,frame,t):
            idx=round(t*FPS)
            if legacy:
                # Reconstruct the precise old boundary calculation. All other
                # processing and the actual typography rasterizer stay real.
                t=idx/FPS if idx<counts[0] else first+(idx-counts[0])/FPS
            layer_times.append(t)
            return super().apply(frame,t)
    layer_times=[]
    layer=TypeLayer([dict(t0=.20,t1=end,lines=[[dict(w='MARK',t=.2)]],
                          color=[235,235,235],font='condensed',cx=.5,cy=.55,size=.19,pop=False,glow=0.)],W,H)
    assert layer.ok, 'Expected a local font for the editor typography path'
    popen=editor.subprocess.Popen
    reader=editor.ShotReader
    traces,muxes=[],[]
    class Reader(reader):
        def get(self,*args,**kwargs):
            frame=super().get(*args,**kwargs)
            traces.append(self.sample_time)
            return frame
    def visual_mux(cmd,*args,**kwargs):
        cmd=list(cmd)
        if '-map' in cmd and '1:a' in cmd:
            index=cmd.index('-i',cmd.index('-i')+1)
            del cmd[index:index+2]
            for flag,value in (('-map','1:a'),('-c:a','copy')):
                index=next(i for i in range(len(cmd)-1) if cmd[i:i+2]==[flag,value])
                del cmd[index:index+2]
            cmd.insert(-1,'-an')
            assert 'unused-no-audio' not in cmd and '1:a' not in cmd
            muxes.append(True)
        return popen(cmd,*args,**kwargs)
    info=editor.media_info(str(src))
    assert not info['has_audio']
    style=dict(contrast=1.,sat=1.,looks=False,grade=False,sharpen=0.,vignette=False,grain=0.,loop=True,
               glow=0.,_typo=layer)
    out=root/('legacy.mp4' if legacy else 'revised.mp4')
    with patch.object(editor,'master_audio',return_value='unused-no-audio'), \
         patch.object(editor,'pick_encoder',return_value='libx264'),patch.object(editor,'ShotReader',Reader), \
         patch.object(editor.subprocess,'Popen',side_effect=visual_mux):
        editor.render(plan,[str(src)],[info],root,None,None,out,style,'crop',None,None)
    assert len(muxes)==1 and len(traces)==len(layer_times)==sum(counts)
    frames=decoded(out)
    timestamps=timestamp_evidence(out)
    assert len(frames)==len(timestamps)==len(traces)
    return frames,traces,layer_times,timestamps,counts


def ink(frames):
    # The source contains no bright shape in this central region.
    return (frames[:,H//3:3*H//4].min(axis=-1)>175).sum(axis=(1,2))


class GlobalEffectClockTests(unittest.TestCase):
    def test_decoded_layer_end_uses_actual_output_clock(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as tmp,patch.multiple(editor,W=W,H=H,FPS=FPS):
            root=Path(tmp);src=root/'visual.mp4';create_source(src)
            # Round up and down at the same actual join, then include a fully
            # frame-aligned control. Exact authored layer intervals are known.
            for first,end in ((.479,.700),(.488,.701),(.500,.700)):
                with self.subTest(first=first,end=end):
                    old,t0,g0,pts0,n0=render_visual(editor,root,src,first,end,True)
                    new,t1,g1,pts1,n1=render_visual(editor,root,src,first,end,False)
                    self.assertEqual(t0,t1)
                    self.assertEqual(n0,n1)
                    self.assertEqual(pts0,pts1)
                    self.assertEqual(len(new),72)
                    np.testing.assert_allclose(pts1,np.arange(72)/FPS,atol=1e-6)
                    np.testing.assert_array_equal(g1,np.arange(72)/FPS)
                    a,b=ink(old),ink(new)
                    # The layer is entirely opaque by this time; no fade-in
                    # threshold ambiguity affects the explicit end boundary.
                    expected=np.arange(72)/FPS<end
                    np.testing.assert_array_equal(b[30:]>100,expected[30:])
                    if first<.48:
                        self.assertGreater(a[42],100);self.assertEqual(b[42],0)
                        self.assertEqual(np.flatnonzero((a[30:]>100)!=(b[30:]>100)).tolist(),[12])
                    elif first<.49:
                        self.assertEqual(a[42],0);self.assertGreater(b[42],100)
                        self.assertEqual(np.flatnonzero((a[30:]>100)!=(b[30:]>100)).tolist(),[12])
                    else:
                        np.testing.assert_array_equal(old,new)
                    print(json.dumps(dict(first_planned=first,actual_join=n1[0]/FPS,end=end,
                                          frames=len(new),frame42_pts=pts1[42],old_layer_time42=g0[42],
                                          new_layer_time42=g1[42],old_ink42=int(a[42]),new_ink42=int(b[42]),
                                          old_last_visible=int(np.flatnonzero(a>100)[-1]),
                                          new_last_visible=int(np.flatnonzero(b>100)[-1]),same_source_times=t0==t1,
                                          bit_identical=bool(np.array_equal(old,new)))))


class DirectedAccentRenderTests(unittest.TestCase):
    """Actual authored source stop and decoded camera markers, no music/model."""
    w,h,fps=640,360,60

    @classmethod
    def source(cls,e,path):
        w,h,fps=cls.w,cls.h,cls.fps
        yy,xx=np.indices((h,w))
        base=(45+((xx//27+yy//23)%2)*23).astype(np.uint8)
        cmd=[e.FFMPEG,'-v','error','-nostdin','-f','rawvideo','-pix_fmt','bgr24',
             '-s',f'{w}x{h}','-r',str(fps),'-i','pipe:0','-an','-c:v','ffv1',
             '-pix_fmt','bgr0','-threads','1',str(path)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE) as proc:
            for i in range(180):
                frame=np.repeat(base[:,:,None],3,axis=2)
                # Independent fixed-spaced green camera rulers outside the
                # moving action marker; their separation measures true zoom.
                cv2.rectangle(frame,(137,42),(163,78),(5,245,8),-1)
                cv2.rectangle(frame,(477,42),(503,78),(5,245,8),-1)
                x=105+max(0,min(i-32,72-32))*5
                cv2.rectangle(frame,(x,190),(x+78,266),(12,18,240),-1)
                cv2.rectangle(frame,(x+8,203),(x+30,253),(18,25,95),-1)
                cv2.circle(frame,(x+55,218),10,(32,35,170),-1)
                cv2.rectangle(frame,(5+i%160,310),(17+i%160,326),(140,85,35),-1)
                proc.stdin.write(frame.tobytes())
            proc.stdin.close();err=proc.stderr.read()
            if proc.wait(timeout=90)!=0:
                raise subprocess.CalledProcessError(proc.returncode,cmd,stderr=err)

    @classmethod
    def measure(cls,e,path):
        import hashlib
        from studio import competition
        raw=subprocess.check_output([e.FFMPEG,'-v','error','-i',str(path),'-an','-f','rawvideo','-pix_fmt','bgr24','-'],timeout=60)
        frames=np.frombuffer(raw,np.uint8).reshape(-1,cls.h,cls.w,3)
        gaps=[];marker=[]
        for frame in frames:
            c=frame.astype(np.int16)
            green=(c[...,1]>c[...,0]+80)&(c[...,1]>c[...,2]+80)
            left=np.where(green[:,:cls.w//2])[1].mean()
            right=np.where(green[:,cls.w//2:])[1].mean()+cls.w//2
            red=(c[...,2]>c[...,1]+80)&(c[...,2]>c[...,0]+80)
            xpos=np.where(red)[1].mean()
            gaps.append(float(right-left));marker.append(float((xpos-left)/(right-left)))
        audio=competition.decode_audio(str(path))
        return dict(gaps=np.asarray(gaps),marker=np.asarray(marker),hash=hashlib.sha256(raw).hexdigest(),
                    audio_hash=hashlib.sha256(audio).hexdigest(),silent=not any(audio),frames=len(frames),
                    pts=timestamp_evidence(path))

    def test_actual_directed_punch_follows_independently_visible_action_not_generic_clock(self):
        import copy
        import os
        import editor_ai as e
        from studio import director
        with tempfile.TemporaryDirectory() as d,patch.multiple(e,W=self.w,H=self.h,FPS=self.fps,_ENC='libx264',_DIS_TRK=None), \
             patch.dict(os.environ,EDITOR_AI='off',EDITOR_RIFE='off'):
            root=Path(d);source=root/'motion-source.mkv';self.source(e,source)
            info=e.media_info(str(source));self.assertFalse(info['has_audio'])
            self.assertEqual(info['fps'],60.)
            # Measure the actual source's local visual impulse; the authored
            # rigid subject visibly stops at 72/60. No music is synthesized:
            # strong-hit metadata is a fixed admitted effect-proposal input.
            events=e.visual_impulses(str(source),.5,1.75,fps_=60.)
            self.assertTrue(events)
            event=min(events,key=lambda v:abs(v[0]-72/60))[0]
            self.assertLess(abs(event-72/60),.04)
            target=.1
            base=e.shot(0,event-target,1.,t0=0.,speed=1.,zoom='push',zi=.65,no_track=True,
                        hit_sync=target,_strong_hit=True)
            selected=copy.deepcopy(base)
            allowed=director.effect_options([selected],[],'hard',{})
            self.assertIn('accent_punch',allowed[0])
            adjustments=director.validate_effects(dict(adjustments=[
                dict(index=0,operation='accent_punch',reason='Accentuate the measured visible stop')]),
                [dict(index=0,options=allowed[0])])
            self.assertIsNotNone(adjustments)
            director.apply_effects([selected],adjustments)
            # Exact original accepted operation: same camera style/intensity,
            # but before the binding fix it only carried generic punch.
            old=copy.deepcopy(selected);old.pop('_directed_punch')
            generic=copy.deepcopy(old);generic.pop('directed_effect')
            moved=copy.deepcopy(selected);moved['s']+=.25
            replacement=copy.deepcopy(base);replacement['s']+=.25;replacement['hit_sync']=None
            subprocess.run([e.FFMPEG,'-v','error','-nostdin','-f','lavfi','-i','anullsrc=r=48000:cl=stereo',
                            '-t','1','-c:a','aac',str(root/'audio_master.m4a')],check=True)
            style=dict(contrast=1.,sat=1.,looks=False,grade=False,sharpen=0.,
                       vignette=False,grain=0.,loop=True,glow=0.)
            results={};traces={};reviews={}
            real=e.ShotReader
            for name,p in (('old',old),('bound',selected),('generic',generic),
                           ('stale',moved),('replacement',replacement)):
                trace=[]
                class Reader(real):
                    def get(self,*a,**k):
                        result=super().get(*a,**k);trace.append(self.sample_time);return result
                out=root/(name+'.mp4')
                with patch.object(e,'master_audio',return_value='audio_master.m4a'),patch.object(e,'ShotReader',Reader):
                    e.render([p],[str(source)],[info],root,'silent.wav',None,out,dict(style),'crop',None,None)
                results[name]=self.measure(e,out);traces[name]=trace;reviews[name]=p.get('effect_review')
            a,b=results['old'],results['bound']
            self.assertEqual(traces['old'],traces['bound'])
            np.testing.assert_allclose(traces['bound'],np.arange(60)/60,atol=1e-8)
            self.assertEqual(a['pts'],b['pts'])
            np.testing.assert_allclose(b['pts'],np.arange(60)/60,atol=1e-6)
            self.assertTrue(all(v['frames']==60 and v['silent'] for v in results.values()))
            self.assertEqual(len({v['audio_hash'] for v in results.values()}),1)
            old_peak=int(np.argmax(a['gaps']));new_peak=int(np.argmax(b['gaps']))
            self.assertGreaterEqual(old_peak-round(target*60),4)
            self.assertLessEqual(abs(new_peak-round(target*60)),1)
            self.assertLess(abs(float(a['gaps'].max())-float(b['gaps'].max())),3.)
            # The stop is present on the real decoded action clock independent
            # of camera enlargement: normalize its red centroid by the two
            # fixed green rulers. Its velocity drops at the known target.
            for measured in (a,b):
                velocity=np.abs(np.diff(measured['marker']))
                self.assertGreater(float(velocity[:6].mean()),.009)
                self.assertLess(float(velocity[7:16].mean()),.007)
            self.assertLess(float(np.max(np.abs(a['marker']-b['marker']))),.015)
            self.assertEqual(reviews['bound']['decision'],'applied')
            self.assertEqual(reviews['bound']['evidence'],'logical source reader time')
            self.assertEqual(reviews['bound']['output_frame'],6)
            self.assertEqual(reviews['bound']['local_peak_s'],.1)
            self.assertLess(reviews['bound']['source_error_s'],1/60+.001)
            self.assertEqual(a['hash'],results['generic']['hash'])  # ordinary punches unchanged
            self.assertEqual(results['stale']['hash'],results['replacement']['hash'])
            self.assertEqual(traces['stale'],traces['replacement'])
            self.assertEqual(reviews['stale']['reason'],'selected action source window changed')
            self.assertNotIn('directed_effect',moved)
            self.assertIsNone(moved['hit_sync'])
            print('DIRECTED ACTUAL PUNCH target',round(event,6), 'output frame',6,'old peak',old_peak,'new peak',new_peak,
                  'max gaps',float(a['gaps'].max()),float(b['gaps'].max()),'source unchanged',traces['old']==traces['bound'],
                  'generic identical',a['hash']==results['generic']['hash'],'stale clean identical',results['stale']['hash']==results['replacement']['hash'])


if __name__=='__main__':
    unittest.main()
