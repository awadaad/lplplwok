"""Replay fixed two-second Orbit shots through the real portrait renderer.

Run in separate processes for C1, current, and current with EDITOR_REVEAL=0.
No planner, candidate selection or automatic source replacement in this control.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import wave


def decoded(path):
    import cv2
    cap = cv2.VideoCapture(str(path))
    digest = hashlib.sha256()
    try:
        assert cap.get(cv2.CAP_PROP_FPS) == 30
        for _ in range(60):
            ok, frame = cap.read()
            assert ok and frame.shape == (640,360,3)
            digest.update(frame.tobytes())
        assert not cap.read()[0]
    finally:
        cap.release()
    audio = subprocess.check_output(['ffmpeg','-v','error','-i',str(path),'-vn',
                                     '-ac','2','-ar','48000','-f','s16le','-'])
    assert 48000*2*4 <= len(audio) < 48000*2*4 + 4096
    return dict(video=digest.hexdigest(), audio=hashlib.sha256(audio).hexdigest())


def run(checkout, kit, dest):
    sys.path.insert(0,str(checkout))
    from benchmark import offline
    dest.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory() as root:
        os.environ.update(EDITOR_DATA=root,EDITOR_FPS='30',EDITOR_AI='off',
                          EDITOR_VISION='off',EDITOR_RIFE='off')
        import editor_ai as editor
        sys.addaudithook(offline)
        editor.W, editor.H = 360, 640
        editor._ENC = 'libx264'
        src = str(kit/'Orbit.mp4')
        infos = [editor.media_info(src)]
        wd = Path(root)
        with wave.open(str(kit/'pulse.wav'),'rb') as music, wave.open(str(wd/'beat.wav'),'wb') as beat:
            rate = music.getframerate()
            beat.setparams(music.getparams())
            beat.writeframes(music.readframes(2*rate))
        results = {}
        for label, start in [('small',12.25), ('large',3.), ('boundary',1.)]:
            plan = [editor.shot(0,start,2.,t0=0.,zoom='push',beats=[.5,1.,1.5])]
            editor.composition.direct(plan,infos,[(.5,1.)],30,'aura',os.getenv('EDITOR_REVEAL')!='0')
            output = dest/(label+'.mp4')
            style = dict(contrast=1.,grain=0.,loop=True)
            editor.render(plan,[src],infos,wd,'beat.wav',None,output,style,'crop',None,None)
            assert not style['_render_qc']['held']
            shot = plan[0]
            results[label] = dict(start=start, reveal_s=shot.get('reveal_s'),
                                  review=shot.get('reveal_review'), **decoded(output))
        (dest/'framing.json').write_text(json.dumps(results,indent=2))


def compare(clean, reviewed):
    """Verify both the selected camera and the decoded controls on disk."""
    data = [json.loads((root/'framing.json').read_text()) for root in (clean, reviewed)]
    for label, decision in [('small','clean'), ('large','medium'), ('boundary','clean')]:
        a, b = [run[label] for run in data]
        assert a['start'] == b['start'] and a['reveal_s'] is None and a['review'] is None
        assert b['review']['decision'] == decision and b['review']['samples'] == 3
        assert b['reveal_s'] == (None if decision == 'clean' else .5)
        for root, record in zip((clean, reviewed), (a,b)):
            hashes = decoded(root/(label+'.mp4'))
            assert all(record[key] == value for key, value in hashes.items())
        assert a['audio'] == b['audio']
        assert (a['video'] == b['video']) == (decision == 'clean')
        print(label, decision, b['review']['reason'], b['review']['retained'])


if __name__ == '__main__':
    if sys.argv[1:2] == ['--compare']:
        compare(*(Path(p).resolve() for p in sys.argv[2:]))
    else:
        run(*(Path(p).resolve() for p in sys.argv[1:]))
