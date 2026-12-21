"""Simulate Telegram transport and optionally preserve each rendered alternative."""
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
                      EDITOR_RIFE='off',EDITOR_CANDIDATES='2',EDITOR_ALLOWED_IDS='1')
    import editor_ai as editor
    sys.addaudithook(offline)
    editor.FORMATS['landscape']=(640,360)
    editor.FORMATS['vertical']=(360,640)
    random.seed(421)
    editor.np.random.seed(421)
    bot=editor.Bot('offline')
    bot.hq=None
    dest.mkdir(parents=True,exist_ok=True)
    held=(fixture/'frozen.json').exists()
    transit=not held and (fixture/'Transit.mp4').is_file() and (fixture/'truth.json').is_file()
    if held:
        from blind import assets
        assert assets(fixture)==json.loads((fixture/'frozen.json').read_text())
        source,=list((fixture/'footage').glob('*.mp4'))
        music=fixture/'music.wav'
    elif transit:
        source=fixture/'Transit.mp4'
        music=fixture/'score.wav'
        editor.FORMATS['vertical']=(540,960)
    else:
        source=fixture/'Orbit.mp4'
        music=fixture/'pulse.wav'
    shutil.copyfile(source,editor.INBOX/source.name)
    bot.chat_cfg(1).update(format='landscape',mode='montage',inspire=False,ai=False,
                           captions=False,music=str(music))
    brief=os.environ.get('EDITOR_REPLAY_BRIEF', '/local 1 8s fast from start')
    if transit:
        # Exercise plain text subject lookup against the one generated clip in the inbox.
        brief='Transit 8s hard edit vertical from start'
        if os.getenv('EDITOR_REPLAY_MIXED') == '1':
            brief='Transit dark cinematic aura edit 8s vertical no flashes from start'
    elif not brief.startswith('/local 1 '):
        raise ValueError('Replay must use the generated local input')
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
    if os.getenv('EDITOR_CAPTURE_TRIALS') == '1':
        import studio.competition as comp
        inspect = comp.inspect_render
        def capture(result):
            path = Path(result['path'])
            name = 'revision' if path.name == 'revision.mp4' else path.parent.name
            shutil.copyfile(path, dest / (name + '.mp4'))
            return inspect(result)
        comp.inspect_render = capture
    if os.getenv("EDITOR_PROFILE") == "1":
        from resources import profile
        with profile(editor, dest / 'resources.json'):
            bot.run_job(job)
    else:
        bot.run_job(job)
    assert sent==['sendVideo']
    shutil.copyfile(next(editor.OUT_DIR.glob('*.mp4')),dest/'edit.mp4')
    with sqlite3.connect(editor.CACHE/'trials.sqlite3') as db:
        records=[dict(json.loads(row),selected=bool(selected)) for row,selected in db.execute(
            'select report,chosen from trials order by trial')]
    assert len(records)==2
    if transit and os.getenv('EDITOR_REPLAY_MIXED') == '1':
        for record in records:
            assert record['proposal']['preset'] == 'aura'
            assert record['proposal']['palette'] == 'dark'
            assert all(p['tin'] not in ('flash', 'dip') for p in record['timeline'])
        assert records[0]['excerpt']['sha256'] == records[1]['excerpt']['sha256']
    (dest/'history.json').write_text(json.dumps(dict(brief=brief,records=records),indent=2))
