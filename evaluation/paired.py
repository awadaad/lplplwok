"""Generate both automated submissions from frozen cases. Never auto-create human entries."""
from pathlib import Path
import sys
import subprocess
import shutil
import json
from blind import assets, fingerprint

if __name__=='__main__':
    baseline,challenger,case=map(Path,sys.argv[1:])
    manifest=case/'frozen.json'
    if assets(case)!=json.loads(manifest.read_text()):
        raise ValueError('Inputs changed')
    for label,checkout in [('baseline',baseline),('challenger',challenger)]:
        out=case/'runs'/label
        if (case/(label+'.mp4')).exists():
            raise FileExistsError(label)
        subprocess.run([sys.executable,'-u',str(Path(__file__).with_name('replay.py')),
                        str(checkout),str(case),str(out)],check=True)
        if assets(case)!=json.loads(manifest.read_text()):
            raise ValueError('Inputs changed during render')
        shutil.move(out/'edit.mp4',case/(label+'.mp4'))
        (case/(label+'.sha256')).write_text(fingerprint(manifest))
