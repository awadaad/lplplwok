"""A known white frame and click exercise the actual FFmpeg encode/decode path."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
import numpy as np
from studio.timing import anchor


class TimingProbe(unittest.TestCase):
    def test_encoded_marker(self):
        fps = 60
        sample_rate = 48000
        impact = .55
        accent = .5
        speed = np.ones(fps)
        tau, _ = anchor(np.arange(fps)/fps,speed,fps,impact,accent)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            frames = np.zeros((fps,64,64),np.uint8)
            frames[np.argmin(abs(tau-impact))] = 255
            audio = np.zeros(sample_rate,'<f4')
            audio[round(accent*sample_rate)] = .8
            audio.tofile(root/'audio.raw')
            subprocess.run(['ffmpeg','-v','error','-f','rawvideo','-s','64x64','-pix_fmt','gray',
                            '-r',str(fps),'-i','-','-f','f32le','-ar',str(sample_rate),'-ac','1',
                            '-i','audio.raw','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',
                            'marker.mp4'],input=frames.tobytes(),cwd=root,check=True)
            def decode(*args):
                return subprocess.check_output(['ffmpeg','-v','error','-i','marker.mp4',*args,'-'],cwd=root)
            video = np.frombuffer(decode('-pix_fmt','gray','-f','rawvideo'),np.uint8).reshape(-1,64,64)
            sound = np.frombuffer(decode('-f','f32le'),'<f4')
            frame = int(video.mean((1,2)).argmax())
            sample = int(abs(sound).argmax())
            print(f'Encoded marker at frame {frame}, audio peak at sample {sample}')
            self.assertEqual(frame,30)
            self.assertLessEqual(abs(sample-24000),1)


class SourceClockTests(unittest.TestCase):
    def test_round_absolute_beat_once(self):
        from studio.timing import align
        plan = [dict(dur=.49), dict(s=3,src=0,span=1,dur=1,t0=.49,ramp=True)]
        align(plan,['clip'],[dict(duration=5)],dict(beats=[1.01]),30,
              lambda *args,**kw:[(3.5,1)])
        self.assertEqual(plan[1]['_anchor'], (.5,.5))
        align(plan,[],[],None,30,None)
        self.assertNotIn('_pairs',plan[1])
        self.assertNotIn('_anchor',plan[1])

    def test_alternate_hit_under_speed_limits(self):
        from studio.timing import choose_anchor
        for fps in (24,30,60,120):
            tau = np.arange(fps)/fps
            speed = np.ones(fps)
            impossible = (.95,.5,1.)
            self.assertIsNone(choose_anchor(tau,speed,fps,[impossible]))
            _, pair, (mapped, v) = choose_anchor(tau,speed,fps,[impossible,(.54,.5,.7)])
            self.assertEqual(pair,(.54,.5))
            self.assertAlmostEqual(mapped[fps//2],.54)
            np.testing.assert_array_equal(mapped[[0,-1]],tau[[0,-1]])
            self.assertTrue(np.all((v>=.55)&(v<=1.65)))

    def test_camera_follows_source_during_hold_and_rewind(self):
        from studio.timing import tracked_centers
        path = [(0,.25),(1,.75)]
        times = [0,.5,.5,.25,1]
        np.testing.assert_allclose(tracked_centers(path,times), [.25,.5,.5,.375,.75])

    def test_ease_in_source_time(self):
        speed = np.ones(60)
        speed[20:40] = .15
        tau = np.r_[0,np.cumsum(speed[:-1])/60]
        event = tau[30]+.05
        mapped,v = anchor(tau,speed,60,event,.5)
        self.assertAlmostEqual(mapped[30],event)
        self.assertTrue(np.all((v>=.55*speed)&(v<=1.65*speed)))
