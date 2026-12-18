"""Reproduce B-frame loss on a procedural fixture, isolated from held-out material."""
import subprocess
import tempfile
from pathlib import Path


def run():
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        def ff(*args):
            subprocess.run(['ffmpeg','-nostdin','-v','error',*args],cwd=root,check=True)
        ff('-f','lavfi','-i','sine=d=8:r=48000','-c:a','aac','tone.m4a')
        for label,flags in [('legacy',['-shortest']),('current',[])]:
            ff('-f','lavfi','-i','testsrc2=d=8:r=30:s=160x90','-i','tone.m4a',
               '-c:v','libx264','-bf','3','-x264-params','b-adapt=0','-c:a','copy',*flags,label+'.mp4')
            frames=int(subprocess.check_output(['ffprobe','-v','error','-select_streams','v','-count_frames',
                '-show_entries','stream=nb_read_frames','-of','csv=p=0',label+'.mp4'],cwd=root))
            print(label,frames)
            if label=='current' and frames!=240:
                raise RuntimeError('Frame loss')
if __name__=='__main__':
    run()
