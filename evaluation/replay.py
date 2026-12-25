"""Simulate Telegram transport and optionally preserve each rendered alternative."""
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
    bot.chat_cfg(1).update(format='auto' if os.getenv('EDITOR_REPLAY_AUTOFORMAT') == '1' else 'landscape',
                           mode='montage',inspire=False,ai=False,captions=False,music=str(music))
    brief=os.environ.get('EDITOR_REPLAY_BRIEF', '/local 1 8s fast from start')
    if transit:
        # Exercise plain text subject lookup against the one generated clip in the inbox.
        brief='Transit 8s hard edit vertical from start'
        if os.getenv('EDITOR_REPLAY_MIXED') == '1':
            brief='Transit dark cinematic aura edit 8s vertical no flashes from start'
        if os.getenv('EDITOR_REPLAY_AUTOFORMAT') == '1':
            brief='Transit 8s hard edit from start'
    elif not brief.startswith('/local 1 '):
        raise ValueError('Replay must use the generated local input')
    calls = []
    title_calls = []
    subject_case = os.getenv('EDITOR_REPLAY_SEARCH_SUBJECT')
    identity_calls = []
    if subject_case:
        if not transit or subject_case not in ('object', 'unknown'):
            raise ValueError('Subject replay requires generated Transit')
        (editor.INBOX / source.name).unlink()
        editor.wikidata_is_human = lambda name: False if subject_case == 'object' else None
        def no_face(*args, **kwargs):
            identity_calls.append(True)
            return None
        editor.reference_identity = no_face
        editor.fetch_facts = lambda *args, **kwargs: []
        editor.gather_broll = lambda *args, **kwargs: []
        def generated_search(name, dest, progress, **kwargs):
            dest.mkdir(parents=True, exist_ok=True)
            copy = dest / 'generated.mp4'
            shutil.copyfile(source, copy)
            return [(str(copy), dict(vid='generated', title='Generated Transit scene'))]
        editor.gather_footage = generated_search
    if os.getenv('EDITOR_REPLAY_DIRECTOR') == '1':
        if not transit or os.getenv('EDITOR_REPLAY_AUTOFORMAT') != '1':
            raise ValueError('Director replay requires generated Transit and autoformat')
        brief = 'Transit 8s from start'
        bot.chat_cfg(1)['ai'] = True
        editor.AI_MODE = 'auto'
        editor.AI.update(ok=True, model='fixture:local', pause_until=0)
        editor.ai_ready = lambda *args, **kwargs: True
        editor.ai_label_footage = lambda *args, **kwargs: False
        if os.getenv('EDITOR_REPLAY_TITLE') != '1':
            editor.ai_texts = lambda *args, **kwargs: {}
        def fake_ai(prompt, **kwargs):
            if prompt.startswith('Choose a coherent treatment'):
                calls.append(prompt)
                return dict(preset='cinematic', pace='slow', palette='dark')
            if prompt.startswith('Write optional on-screen'):
                title_calls.append(prompt)
                return dict(intro_words='Transit', title='Transit is 999999 years old',
                            hashtags=['#Transit', '#999999'])
            return None
        editor.ai_json = fake_ai
        os.environ['EDITOR_AI'] = 'auto'
    sent=[]
    def intercept(method,**kw):
        if method=='sendVideo':
            sent.append(method)
            if subject_case:
                assert 'could not be verified' in kw.get('caption', '')
            if os.getenv('EDITOR_REPLAY_TITLE') == '1':
                assert '999999' not in kw.get('caption', '')
            assert kw['files']['video'][1].read(32)[4:8]==b'ftyp'
            if os.getenv('EDITOR_REPLAY_RETRY') == '1' and len(sent) == 1:
                return None
        if method=='sendMessage':
            print(kw.get('text',''))
        return {'message_id':1}
    bot.call=intercept
    worker_mode = os.getenv('EDITOR_REPLAY_WORKER') == '1'
    if worker_mode:
        from engine_bridge import DrainQueue
        bot.jobs = DrainQueue()
    bot.handle({'from':{'id':1},'chat':{'id':1},'text':brief})
    if worker_mode:
        with bot.jobs.mutex:
            bot.jobs.queue[0]['seed'] = 0
        job = None
    else:
        job=bot.jobs.get_nowait()
        job['seed']=0
        bot.current=job
    if os.getenv('EDITOR_REPLAY_FIRST_FAILURE') == '1':
        render = editor.render_candidate
        attempts = []
        def fail_first(*args, **kwargs):
            attempts.append(1)
            if len(attempts) == 1:
                raise OSError('simulated first candidate failure')
            return render(*args, **kwargs)
        editor.render_candidate = fail_first
    if os.getenv('EDITOR_CAPTURE_TRIALS') == '1':
        import studio.competition as comp
        inspect = comp.inspect_render
        def capture(result):
            path = Path(result['path'])
            name = path.stem if path.name.startswith('revision-') else path.parent.name
            shutil.copyfile(path, dest / (name + '.mp4'))
            return inspect(result)
        comp.inspect_render = capture
    if worker_mode:
        import threading
        worker = threading.Thread(target=bot.worker, daemon=True)
        worker.start()
        bot.jobs.put(None)
        worker.join(timeout=1800)
        assert not worker.is_alive()
        assert bot.journal.pending() == []
    elif os.getenv("EDITOR_PROFILE") == "1":
        from resources import profile
        with profile(editor, dest / 'resources.json'):
            bot.run_job(job)
    else:
        bot.run_job(job)
    if os.getenv('EDITOR_REPLAY_RETRY') == '1':
        assert bot.outbox.count() == 1
        bot.retry_deliveries(now=10**12)
        assert bot.outbox.count() == 0
        assert sent == ['sendVideo', 'sendVideo']
    else:
        assert sent==['sendVideo']
        assert bot.outbox.count() == 0
    shutil.copyfile(next(editor.OUT_DIR.glob('*.mp4')),dest/'edit.mp4')
    with closing(sqlite3.connect(editor.CACHE/'trials.sqlite3')) as db, db:
        records=[dict(json.loads(row),selected=bool(selected)) for row,selected in db.execute(
            'select report,chosen from trials order by trial')]
    if os.getenv('EDITOR_REPLAY_FIRST_FAILURE') == '1':
        assert len(attempts) == 2 and len(records) == 1 and records[0]['selected']
        with closing(sqlite3.connect(editor.CACHE/'trials.sqlite3')) as db, db:
            assert db.execute('select trial,error_type from trial_failures').fetchall() == [(0,'OSError')]
    else:
        assert len(records)==2
    if os.getenv('EDITOR_REPLAY_AUTOFORMAT') == '1':
        # The imported checkout defines its own format policy. Older pinned
        # historical checkouts (without DEFAULT_FORMAT) used portrait Auto.
        expected = editor.FORMATS[getattr(editor, 'DEFAULT_FORMAT', 'vertical')]
        master = editor.media_info(str(dest / 'edit.mp4'))
        assert (master['w'], master['h']) == tuple(expected), "Auto master does not match the checkout's standard"
        assert (editor.W, editor.H) == tuple(expected), "Auto renderer aspect does not match the checkout's standard"
    if subject_case:
        assert bool(identity_calls) == (subject_case == 'unknown')
        assert all(r['proposal']['identity']['verified'] is False for r in records)
    if os.getenv('EDITOR_REPLAY_TITLE') == '1':
        assert len(title_calls) == 1
    if os.getenv('EDITOR_REPLAY_DIRECTOR') == '1':
        assert len(calls) == 1
        assert all(r['proposal']['preset'] == 'cinematic' and
                   r['proposal']['palette'] == 'dark' and
                   r['proposal']['creative_direction']['pace'] == 'slow' for r in records)
    if transit and os.getenv('EDITOR_REPLAY_MIXED') == '1':
        for record in records:
            assert record['proposal']['preset'] == 'aura'
            assert record['proposal']['palette'] == 'dark'
            assert all(p['tin'] not in ('flash', 'dip') for p in record['timeline'])
        assert records[0]['excerpt']['sha256'] == records[1]['excerpt']['sha256']
    (dest/'history.json').write_text(json.dumps(dict(brief=brief,records=records),indent=2))
