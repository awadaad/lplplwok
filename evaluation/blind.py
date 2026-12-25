"""Offline blinded comparison. Only distribute one viewer subdirectory per participant."""
import hashlib
import itertools
import json
from pathlib import Path
import random
import secrets
import subprocess
import sys


def fingerprint(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def assets(root):
    files=[root/'brief.txt',root/'music.wav',*sorted((root/'footage').glob('*'))]
    if len(files)<3 or not files[0].read_text(encoding="utf-8").strip():
        raise ValueError('Provide a brief, music and footage')
    return {str(p.relative_to(root)):fingerprint(p) for p in files}


def freeze(root, tuning):
    manifest=assets(root)
    used={fingerprint(p) for p in tuning.rglob('*') if p.is_file()}
    if not used or set(manifest.values()) & used:
        raise ValueError('Missing tuning set or overlapping inputs')
    with (root/'frozen.json').open('x') as out:
        json.dump(manifest,out,sort_keys=True)
    print('Record this input fingerprint before editing:', fingerprint(root/'frozen.json'))


def playback_filters(path):
    """Match the eight-second protocol without changing source masters."""
    streams=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams',
                  '-of','json',str(path)]))['streams']
    video=next(s for s in streams if s['codec_type']=='video')
    audio=next(s for s in streams if s['codec_type']=='audio')
    if (video['width'],video['height'])!=(640,360) or video['r_frame_rate']!='30/1':
        raise ValueError('The study requires 640x360 at 30 fps')
    if any(abs(float(s['duration'])-8)>1/30+.00001 for s in [video,audio]):
        raise ValueError('Submission exceeds the one-frame duration tolerance')
    return ['-vf','fps=30,tpad=stop_mode=clone:stop_duration=0.1,trim=end_frame=240',
            '-af','apad,atrim=duration=8']


def pack(root, output, viewers, held):
    labels=['baseline','challenger']
    if held:
        if assets(root)!=json.loads((root/'frozen.json').read_text()):
            raise ValueError('Held-out inputs changed')
        labels.append('human')
        key=fingerprint(root/'frozen.json')
        for label in labels:
            if (root/(label+'.sha256')).read_text().strip()!=key:
                raise ValueError('Each editor must attest to the same brief and media')
    paths={k:root/(k+'.mp4') for k in labels}
    if len(set(map(fingerprint,paths.values())))!=len(paths):
        raise ValueError('Duplicate submission')
    filters={label:playback_filters(path) for label,path in paths.items()}
    orders=list(itertools.permutations(labels))
    if viewers<=0 or viewers%len(orders):
        raise ValueError(f'Use multiples of {len(orders)} viewers')
    output.mkdir(parents=True,exist_ok=False)
    seed=secrets.randbits(128)
    rng=random.Random(seed)
    schedule=orders*(viewers//len(orders))
    rng.shuffle(schedule)
    mapping={}
    import tempfile
    import shutil
    import html
    with tempfile.TemporaryDirectory() as tmp:
        for label,path in paths.items():
            subprocess.run(['ffmpeg','-v','error','-i',str(path),'-map','0:v:0','-map','0:a:0',
                            '-map_metadata','-1','-map_chapters','-1',*filters[label],'-c:v','libx264','-crf','15',
                            '-pix_fmt','yuv420p','-c:a','aac','-b:a','256k',str(Path(tmp)/path.name)],check=True)
        for order in schedule:
            code=f'{rng.getrandbits(64):016x}'
            public=output/code
            public.mkdir()
            mapping[code]=dict(zip('ABC',order))
            body='<meta charset=utf-8><title>Playback study</title><style>body{background:#121822;color:white;font:18px system-ui;max-width:760px;margin:3rem auto}video{width:100%;max-height:65vh}select,button{padding:.5rem}</style>'
            body+='<h1>Playback study</h1><p>'+html.escape((root/'brief.txt').read_text(encoding='utf-8'))+'</p>'
            body+='<p>Watch each version in order with sound at the same volume. Then choose one version or tie for each question.</p>'
            for letter,label in mapping[code].items():
                shutil.copyfile(Path(tmp)/paths[label].name,public/(letter+'.mp4'))
                body+=f'<h2>{letter}</h2><video controls preload="metadata" src="{letter}.mp4"></video>'
            body+='<form>'
            for field,prompt in [('overall','Which would you replay?'),('hook','Which opening held your attention?'),
                                 ('flow','Which transitions felt cleanest?'),('sync','Which fit the music best?')]:
                body+=f'<p>{prompt} <select required name="{field}"><option value="">Choose</option>'
                body+=''.join(f'<option>{k}</option>' for k in [*mapping[code],'tie'])+'</select></p>'
            body+='''<button>Save anonymous ballot</button></form><script>
document.querySelector('form').onsubmit=e=>{
 e.preventDefault();
 const data=Object.fromEntries(new FormData(e.target));
 const a=document.createElement('a');
 a.href=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:"application/json"}));
 a.download="CODE.json";a.click();
}</script>'''.replace('CODE',code)
            (public/'index.html').write_text(body,encoding='utf-8')
    (output/'private.json').write_text(json.dumps(dict(seed=seed,held_out=held,assignments=mapping,
        submissions={k:fingerprint(p) for k,p in paths.items()}),indent=2))


def tally(key, ballots):
    study=json.loads(key.read_text())
    rows=study['assignments']
    totals={}
    for code,order in rows.items():
        data=json.loads((ballots/(code+'.json')).read_text())
        if set(data)!={'overall','hook','flow','sync'}:
            raise ValueError('Incomplete ballot')
        for field,vote in data.items():
            label='tie' if vote=='tie' else order[vote]
            counts=totals.setdefault(field,dict.fromkeys([*order.values(),'tie'],0))
            counts[label]+=1
    return dict(held_out=study['held_out'],viewers=len(rows),preferences=totals)


if __name__=='__main__':
    mode,source,target,*args=sys.argv[1:]
    if mode=='freeze':
        freeze(Path(source),Path(target))
    elif mode in ('pilot','study'):
        pack(Path(source),Path(target),int(args[0]),mode=='study')
    elif mode=='tally':
        print(json.dumps(tally(Path(source),Path(target)),indent=2))
    else:
        raise SystemExit('Use freeze, pilot, study or tally')
