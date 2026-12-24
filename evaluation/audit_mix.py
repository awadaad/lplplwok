"""Verify delivered AAC against the exact existing authorized reference recording."""
import json
import hashlib
from pathlib import Path
import subprocess
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from studio import score


def decode(path):
    raw=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-i',str(path),'-vn',
          '-ac','2','-ar','48000','-f','f32le','-'])
    return np.frombuffer(raw,'<f4').reshape(-1,2)


def selected(folder):
    record,=[d for d in json.loads((folder/'history.json').read_text())['records'] if d['selected']]
    return record


def audit(folder, reference):
    shot=selected(folder)
    excerpt=shot['excerpt']
    a=excerpt['start_sample']
    expected=decode(reference)[a:a+excerpt['samples']]
    assert hashlib.sha256(expected.tobytes()).hexdigest()==excerpt['sha256']
    matches=score.verify(expected,decode(folder/'edit.mp4'))
    assert matches['verified'] and not shot['degraded']
    print(folder.name,matches)
    return expected


if __name__=='__main__':
    if len(sys.argv) not in (3,4):
        raise SystemExit("usage: audit_mix.py runs fixture [exact-authorized-auto-recording]")
    root,fixture=map(Path,sys.argv[1:3])
    if len(sys.argv)==4:
        audit(root/'auto',Path(sys.argv[3]))
    else:
        print("Automatic audio audit skipped: exact authorized original recording required.")
    ab=root/'creative'
    expected=audit(ab,fixture/'pulse.wav')
    a,b=json.loads((ab/'history.json').read_text())['records']
    assert a['excerpt']==b['excerpt'] and a['timeline']!=b['timeline']
    effects=decode(root/'degraded'/'edit.mp4')
    assert abs(effects).max()>.01 and selected(root/'degraded')['degraded']
    assert not score.verify(expected,effects)['verified']
    print('Non-silent effects rejected')
