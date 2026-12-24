"""Replay a private Telegram message against a specified editor checkout. Only transport is intercepted."""
from contextlib import closing
import json
import os
from pathlib import Path
import random
import shutil
import sqlite3
import sys
import tempfile

checkout,fixture,dest=map(lambda p:Path(p).resolve(),sys.argv[1:])
sys.path.insert(0,str(checkout))
from benchmark import offline
with tempfile.TemporaryDirectory() as root:
    os.environ.update(EDITOR_DATA=root,EDITOR_FPS='30',EDITOR_AI='off',EDITOR_VISION='off',
                      EDITOR_RIFE='off',EDITOR_CANDIDATES='1' if os.getenv('SUBJECT') else '2',EDITOR_ALLOWED_IDS='1')
    import editor_ai as editor
    sys.addaudithook(offline)
    editor.FORMATS['landscape']=(640,360)
    random.seed(421)
    editor.np.random.seed(421)
    bot=editor.Bot('offline')
    bot.hq=None
    dest.mkdir(parents=True,exist_ok=True)
    held=(fixture/'frozen.json').exists()
    if held:
        from blind import assets
        assert assets(fixture)==json.loads((fixture/'frozen.json').read_text())
        source,=list((fixture/'footage').glob('*.mp4'))
        music=fixture/'music.wav'
    else:
        source=fixture/'Orbit.mp4'
        music=fixture/'pulse.wav'
    shutil.copyfile(source,editor.INBOX/source.name)
    bot.chat_cfg(1).update(format='landscape',mode='montage',inspire=False,ai=False,
                           captions=False,music=None if os.getenv('SUBJECT') else str(music))
    brief='Orbit 8s fast' if os.getenv('SUBJECT') else '/local 1 8s fast from start'
    sent=[]
    def intercept(method,**kw):
        if method=='sendVideo':
            sent.append(method)
            assert kw['files']['video'][1].read(32)[4:8]==b'ftyp'
        if method=='sendMessage':
            print(kw.get('text',''))
        return {'message_id':1}
    bot.call=intercept
    bot.handle({'from':{'id':1},'chat':{'id':1},'text':brief})
    job=bot.jobs.get_nowait()
    job['seed']=0
    bot.current=job
    print(job)
    import studio.competition as comp
    original=comp.inspect_render
    def capture(result):
        path=Path(result['path'])
        key=path.stem if path.name.startswith('revision-') else path.parent.name
        shutil.copyfile(result['path'],dest/(key+'.mp4'))
        return original(result)
    comp.inspect_render=capture
    bot.run_job(job)
    assert sent==['sendVideo']
    shutil.copyfile(next(editor.OUT_DIR.glob('*.mp4')),dest/'edit.mp4')
    with closing(sqlite3.connect(editor.CACHE/'trials.sqlite3')) as db, db:
        records=[dict(json.loads(row),selected=bool(selected)) for row,selected in db.execute(
            'select report,chosen from trials order by trial')]
    assert len(records)==int(os.environ["EDITOR_CANDIDATES"])
    (dest/'history.json').write_text(json.dumps(dict(brief=brief,records=records),indent=2))
