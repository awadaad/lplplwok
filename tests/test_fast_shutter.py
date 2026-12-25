"""Visual-only fast-retime shutter controls on actual encoded source cuts."""
import json
from pathlib import Path
import math
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

W,H,FPS=192,108,60


def create_source(path,cut_at=None,frames=240):
    sequence=[]
    for i in range(frames):
        after=cut_at is not None and i>=cut_at
        im=np.full((H,W,3),185 if after else 65,np.uint8)
        # A local moving time-coded landmark distinguishes native samples;
        # the known hard scene change affects the remaining background.
        x=15+(i*2)%(W-30)
        y=40+(i%17)
        ink=20 if after else 235
        cv2.rectangle(im,(x-7,y-7),(x+7,y+7),(ink,ink,ink),-1)
        # Visually encode the native frame index away from the measurement ROI.
        for bit in range(8):
            shade=ink if (i>>bit)&1 else (185 if after else 65)
            cv2.rectangle(im,(4+7*bit,H-12),(8+7*bit,H-5),(shade,shade,shade),-1)
        sequence.append(im)
    subprocess.run(['ffmpeg','-v','error','-nostdin','-f','rawvideo','-pix_fmt','bgr24',
                    '-s',f'{W}x{H}','-r',str(FPS),'-i','pipe:0','-an','-threads','1',
                    '-c:v','libx264','-crf','12','-pix_fmt','yuv420p',str(path)],
                   input=np.stack(sequence).tobytes(),check=True,stderr=subprocess.PIPE,timeout=60)


def decode(path):
    data=subprocess.check_output(['ffmpeg','-v','error','-nostdin','-i',str(path),'-an',
                                  '-f','rawvideo','-pix_fmt','bgr24','pipe:1'],timeout=60)
    return np.frombuffer(data,np.uint8).reshape(-1,H,W,3)


def legacy_fast_get(reader,tau,smooth,blur,original_get):
    """The audited base fast branch; retain the real other reader paths."""
    if blur<1.5 or reader.dense is not None:
        return original_get(reader,tau,smooth,blur)
    reader.sample_time=None
    k0=math.floor(max(0.,tau*reader.fps))
    f0=reader.frame(k0)
    if f0 is None:
        return reader.blank
    reader.sample_time=reader.last_frame_index/reader.fps
    fs=[reader.frame(k0-j) for j in range(int(min(4,blur)))]
    acc=np.zeros(f0.shape,np.float32)
    for f in fs:
        acc+=f
    return (acc/len(fs)).astype(np.uint8)


def render_visual(editor,root,src,plan,legacy):
    """Actual frame writer, reader and encoder; replace only audio mux boundary."""
    popen=editor.subprocess.Popen
    reader=editor.ShotReader
    traces,muxes=[],[]
    class Reader(reader):
        def get(self,tau,smooth,blur=0.):
            f=(legacy_fast_get(self,tau,smooth,blur,reader.get) if legacy
               else super().get(tau,smooth,blur))
            traces.append((float(tau),self.sample_time,float(blur)))
            return f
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
    style=dict(contrast=1.,sat=1.,looks=False,grade=False,sharpen=0.,vignette=False,grain=0.,loop=True,glow=0.)
    info=editor.media_info(str(src))
    assert not info['has_audio']
    out=root/('legacy.mp4' if legacy else 'revised.mp4')
    with patch.object(editor,'master_audio',return_value='unused-no-audio'), \
         patch.object(editor,'pick_encoder',return_value='libx264'),patch.object(editor,'ShotReader',Reader), \
         patch.object(editor.subprocess,'Popen',side_effect=visual_mux), \
         patch.object(editor,'rife_dense',return_value=None):  # approved existing DIS fallback, no model access
        editor.render([dict(plan)],[str(src)],[info],root,None,None,out,style,'crop',None,None)
    assert len(muxes)==1 and all(t[1] is not None for t in traces)
    frames=decode(out)
    assert len(frames)==len(traces)==round(plan['dur']*FPS)
    return frames,traces


def background(frames):
    # The moving target and eight-bit frame counter never enter this ROI.
    return np.median(frames[:,4:22,8:W-8],axis=(1,2,3))


def native_frame_code(frame,after):
    """Decode the constructed source index from its actual rendered pixels."""
    bg=float(background(frame[None])[0])
    result=0
    for bit in range(8):
        shade=float(np.median(frame[H-10:H-6,5+7*bit:8+7*bit]))
        if (bg-shade if after else shade-bg)>70.:
            result|=1<<bit
    return result


class FastShutterTests(unittest.TestCase):
    def test_decoded_fast_ramp_does_not_blend_previous_scene(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as tmp,patch.multiple(editor,W=W,H=H,FPS=FPS):
            root=Path(tmp)
            cases=[('constant',editor.shot(0,0.,1.0,zoom='static',zi=0.,speed=3.2,no_track=True,t0=0.)),
                   ('ramp',editor.shot(0,0.,1.8,zoom='static',zi=0.,ramp=True,ramp_peak=.35,no_track=True,t0=0.))]
            for name,plan in cases:
                with self.subTest(case=name):
                    n=round(plan['dur']*FPS)
                    tau,vel=editor.time_map(plan,n)
                    cut_i=next(i for i in range(n//2,n-3) if vel[i]>=2.05)
                    cut_at=math.floor(tau[cut_i]*FPS)
                    src=root/(name+'.mp4');create_source(src,cut_at=cut_at)
                    original,old_times=render_visual(editor,root,src,plan,True)
                    revised,new_times=render_visual(editor,root,src,plan,False)
                    self.assertEqual(old_times,new_times)
                    old,new=background(original),background(revised)
                    native=decode(src)
                    source_pixels=background(native)
                    self.assertGreater(source_pixels[cut_at]-source_pixels[cut_at-1],100.)
                    self.assertEqual(round(new_times[cut_i][1]*FPS),cut_at)
                    self.assertLess(old[cut_i],source_pixels[cut_at]-35.)
                    self.assertAlmostEqual(new[cut_i],source_pixels[cut_at],delta=3.)
                    self.assertEqual(native_frame_code(native[cut_at],after=True),cut_at)
                    self.assertEqual(native_frame_code(revised[cut_i],after=True),cut_at)
                    # No change in source timing, camera or the dark scene.
                    self.assertTrue(np.all(np.diff(np.asarray(new_times)[:,1])>=-1e-8))
                    self.assertLess(np.max(np.abs(old[:cut_i]-new[:cut_i])),4.)
                    self.assertLess(np.max(np.abs(old[cut_i+2:]-new[cut_i+2:])),4.)
                    print(json.dumps(dict(case=name,frames=n,cut_frame=cut_at,output_frame=cut_i,
                                          source_before=float(source_pixels[cut_at-1]),source_after=float(source_pixels[cut_at]),
                                          old_cut=float(old[cut_i]),new_cut=float(new[cut_i]),
                                          decoded_native_code=native_frame_code(revised[cut_i],after=True),
                                          trace_start=new_times[0],trace_end=new_times[-1],
                                          before_max_luma_change=float(np.max(np.abs(old[:cut_i]-new[:cut_i]))),
                                          after_max_luma_change=float(np.max(np.abs(old[cut_i+2:]-new[cut_i+2:]))))))

    def test_clean_motion_and_deliberate_temporal_effects_unchanged(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as tmp,patch.multiple(editor,W=W,H=H,FPS=FPS):
            root=Path(tmp);src=root/'continuous.mp4';create_source(src)
            for hits in ([],[(.25,'stutter',4,None),(.55,'rewind',5,None)]):
                with self.subTest(hits=hits):
                    plan=editor.shot(0,0.,1.,zoom='static',zi=0.,speed=3.2,t0=0.,hits=hits,no_track=True)
                    old,t0=render_visual(editor,root,src,plan,True)
                    new,t1=render_visual(editor,root,src,plan,False)
                    self.assertEqual(t0,t1)
                    np.testing.assert_array_equal(old,new)
                    if hits:
                        self.assertTrue(np.any(np.diff(np.asarray(t1)[:,1])<0))
                        self.assertTrue(np.any(np.diff(np.asarray(t1)[:,1])==0))

    def test_stops_at_latest_boundary_even_when_earlier_scene_matches(self):
        import editor_ai as editor
        a=np.full((24,32,3),65,np.uint8)
        b=np.full_like(a,185)
        c=np.full_like(a,67)
        with patch.object(editor,'ffmpeg_frames',side_effect=lambda *a_,**k:(f for f in (a,b,c))):
            reader=editor.ShotReader('mock',32,24,0.,.1,30)
            try:
                out=reader.get(2/30,False,4.)
                self.assertEqual(reader.sample_time,2/30)
                np.testing.assert_array_equal(out,c)
            finally:
                reader.close()


if __name__=='__main__':
    unittest.main()
