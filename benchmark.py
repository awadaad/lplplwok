"""Generate a synthetic input and exercise the real planner, mixer, renderer and QC."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def offline(event, args):
    if event == 'socket.connect':
        raise RuntimeError('No network during benchmark')
    if event == 'subprocess.Popen' and Path(args[0]).stem not in ('ffmpeg','ffprobe','nvidia-smi'):
        raise RuntimeError('External program disabled during benchmark')


def run(root):
    os.environ.update(EDITOR_AI='off',EDITOR_FPS='30',EDITOR_VISION='off',EDITOR_RIFE='off',
                      EDITOR_CANDIDATES='2',EDITOR_DATA=str(root))
    import editor_ai as editor
    sys.addaudithook(offline)
    editor.FORMATS['landscape']=(480,270)
    src = str(root/'input.mp4')
    subprocess.run(['ffmpeg','-loglevel','error','-f','lavfi','-i','testsrc2=s=480x270:r=30:d=18',
                    '-f','lavfi','-i',r'aevalsrc=0.25*sin(2*PI*120*t)*exp(-9*mod(t\,0.5)):s=48000:d=18',
                    '-c:v','libx264','-preset','ultrafast','-c:a','aac',src],check=True)
    opts = dict(mode='montage',length=6,format='landscape',captions=False,inspire=False,preview=True)
    automatic='--automatic' in sys.argv
    result = editor.make_edit([src],opts,None,editor.WORK/'test',music_path=None if automatic else src)
    if automatic:
        assert result['sound']['source']=='original synthesis' and not result['degraded']
        assert len(result['sound']['auditions'])>=2
        print('Auditioned',result['sound']['auditions'])
    import sqlite3
    with sqlite3.connect(editor.CACHE/'trials.sqlite3') as db:
        records = db.execute('select report,chosen from trials order by trial').fetchall()
    assert len(records)==2 and sum(r[1] for r in records)==1
    for raw, chosen in records:
        m = json.loads(raw)['metrics']
        print('selected' if chosen else 'alternate', m)
        assert m['frames']==180 and not m['silent'] and m['av_length_gap_s']<.05
        assert m['over_full_scale']==0
    assert Path(result['preview']).stat().st_size>0
    assert (editor.CACHE/'dashboard.html').exists()
    assert Path(result['path']).stat().st_size>0


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))
