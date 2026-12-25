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


if __name__=='__main__':
    unittest.main()
