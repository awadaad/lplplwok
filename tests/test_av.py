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
