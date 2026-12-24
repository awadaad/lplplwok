"""Generate a synthetic input and exercise the real planner, mixer, renderer and QC."""
from contextlib import closing
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PureWindowsPath


TOOLS = ('ffmpeg', 'ffprobe', 'nvidia-smi')


def offline(event, args):
    if event == 'socket.connect':
        raise RuntimeError('No network during benchmark')
    if event == 'subprocess.Popen':
        executable = args[0]
        if not isinstance(executable, (str, os.PathLike)) or Path(executable).stem.lower() not in TOOLS:
            raise RuntimeError('External program disabled during benchmark')


def windows_tool(name):
    if not isinstance(name, (str, os.PathLike)):
        return False
    return PureWindowsPath(name).name.lower() in TOOLS + tuple(t + '.exe' for t in TOOLS)


def explicit_windows_popen(base, search=shutil.which):
    """Pin the allowed executable before CPython's Windows audit event.

    With the default executable=None, Windows audits None and a command-line
    string, unlike POSIX. Do not guess the program from that string or bypass
    the existing offline audit. Give CreateProcess the resolved executable.
    """
    class ExplicitPopen(base):
        def __init__(self, args, bufsize=-1, executable=None, *rest, **kwargs):
            if executable is None:
                if not isinstance(args, (list, tuple)) or not args or not windows_tool(args[0]):
                    raise RuntimeError('External program disabled during benchmark')
                executable = search(os.fspath(args[0]))
            if not windows_tool(executable) or PureWindowsPath(executable).suffix.lower() != '.exe':
                raise RuntimeError('External program disabled or unavailable during benchmark')
            super().__init__(args, bufsize, executable, *rest, **kwargs)
    return ExplicitPopen


def synthetic_no_speech(*args, **kwargs):
    return [], [], None


def run(root):
    os.environ.update(EDITOR_AI='off',EDITOR_FPS='30',EDITOR_VISION='off',EDITOR_RIFE='off',
                      EDITOR_CANDIDATES='2',EDITOR_DATA=str(root))
    import editor_ai as editor
    # The fixture contains no speech. Never start ASR or fetch a model in this
    # offline render benchmark; the separate speech smoke tests its runtime.
    editor.transcribe = synthetic_no_speech
    print('Synthetic speechless fixture; ASR not evaluated here.', flush=True)
    if os.name == 'nt':
        subprocess.Popen = explicit_windows_popen(subprocess.Popen)
    sys.addaudithook(offline)
    editor.FORMATS['landscape']=(480,270)
    src = str(root/'input.mp4')
    subprocess.run(['ffmpeg','-loglevel','error','-f','lavfi','-i','testsrc2=s=480x270:r=30:d=18',
                    '-f','lavfi','-i',r'aevalsrc=0.25*sin(2*PI*120*t)*exp(-9*mod(t\,0.5)):s=48000:d=18',
                    '-c:v','libx264','-preset','ultrafast','-c:a','aac',src],check=True)
    opts = dict(mode='montage',length=6,format='landscape',captions=False,inspire=False,preview=True)
    automatic='--automatic' in sys.argv
    exact='--timestamp' in sys.argv
    track=src
    if exact:
        import numpy as np
        import wave
        track=str(root/'fingerprint.wav')
        samples=np.random.default_rng(934).normal(0,2400,48000*18)
        samples += 6500*np.sin(np.arange(len(samples))*2*np.pi*120/48000)*np.exp(-9*(np.arange(len(samples))%24000)/48000)
        with wave.open(track,'wb') as f:
            f.setparams((1,2,48000,0,'NONE','NONE'))
            f.writeframes(samples.astype('<i2').tobytes())
        name, options=editor.person_from_text("Test subject 6s from 0:03.129")
        opts.update(editor.parse_opts(options))
        assert name=='Test subject' and opts['song_at']==3.129
    resume_fixture='--resume-fixture' in sys.argv
    story_fixture='--story-fixture' in sys.argv or resume_fixture
    sources=[src]
    directed=[]
    effect_replies=[]
    if story_fixture:
        # Independent moving patterns, not color variants of one texture:
        # luma-only repeat detection should not confuse this positive control
        # with three copies of the same shot.
        for i, pattern in enumerate(('testsrc=s=480x270:r=30:d=18',
                                     'mandelbrot=s=480x270:r=30')):
            extra=str(root/f'view-{i}.mp4')
            subprocess.run(['ffmpeg','-loglevel','error','-f','lavfi','-i',pattern,
                            '-t','18','-pix_fmt','yuv420p','-c:v','libx264','-preset','ultrafast',extra],check=True)
            sources.append(extra)
        # Controlled local-model answer. No model download, speech, network or
        # creative-quality claim. Exercise actual candidate selection/render.
        def fixture_ai(prompt, **kwargs):
            if prompt.startswith('You are the creative director'):
                data=json.loads(prompt.split('Data: ',1)[1])
                from itertools import product
                groups=[[x for x in data['cards'] if phase in x['fits']] for phase in editor.director.STORY_PHASES]
                candidates=[]
                for chosen in product(*groups):
                    reply=dict(zip(editor.director.STORY_PHASES,[c['n'] for c in chosen]),
                               intent='Controlled diverse visual sequence')
                    if editor.director.story_cards_reply(reply,data['cards']):
                        candidates.append((len({c['source'] for c in chosen}),reply))
                if not candidates:
                    return None
                reply=max(candidates,key=lambda x:x[0])[1]
                directed.append(reply)
                return reply
            if prompt.startswith('Observe the numbered THREE-frame rows'):
                data=json.loads(prompt.split('Data: ',1)[1])
                return dict(observations=[dict(n=c["n"], role="establish", same_subject=True,
                    clear=True, before="Controlled source pattern", after="Same source pattern")
                    for c in data["cards"][:1]])
            if prompt.startswith('Direct the visual effects'):
                data=json.loads(prompt.split('Data: ',1)[1])
                for card in data["cards"]:
                    for op in card["options"]:
                        if op in ("clean_join","gentle_push","restrain_flash","gentle_pull"):
                            reply=dict(adjustments=[dict(index=card["index"],operation=op,
                                reason="Controlled test of an eligible directed effect")])
                            effect_replies.append(reply)
                            return reply
                return dict(adjustments=[])
            return None
        editor.AI_MODE='auto'
        editor.AI.update(ok=True, model='fixture:local', pause_until=0)
        editor.ai_ready=lambda *_: True
        editor.ai_json=fixture_ai
        editor.ai_label_footage=lambda *a,**k: False
        editor.ai_texts=lambda *a,**k: {}
        os.environ['EDITOR_AI']='auto'
        opts.update(ai=True,topic='Synthetic source-window story')
    if automatic:
        # Use the existing diagnostic pulse recording and a retimed copy in an
        # explicitly authorized disposable test library, never generate music.
        library=root/'music-library';library.mkdir()
        pulse=library/'Fast diagnostic.wav'
        subprocess.run(['ffmpeg','-v','error','-i',src,'-vn','-ac','2',str(pulse)],check=True)
        subprocess.run(['ffmpeg','-v','error','-i',str(pulse),'-af','atempo=0.8',
                        str(library/'Ambient diagnostic.wav')],check=True)
        os.environ['EDITOR_MUSIC_LIBRARY']=str(library)
    work=editor.WORK/'test'
    resume=None
    if resume_fixture:
        work.mkdir(parents=True,exist_ok=True)
        cp=editor.checkpoints.Checkpoint(work/'checkpoints','e'*32,'controlled-test-engine')
        resume=(cp,'fixture-request')
        original=editor.render_candidate
        calls=[]
        def interrupted(*a,**kw):
            calls.append(kw["seed"])
            if kw["seed"]==1:raise editor.Cancelled()
            return original(*a,**kw)
        editor.render_candidate=interrupted
        try:
            editor.make_edit(sources,opts,None,work,music_path=track,resume=resume)
        except editor.Cancelled:
            pass
        else:
            raise AssertionError("Expected controlled interruption")
        assert calls==[0,1] and cp.path("candidate_0").is_file(), calls
        calls.clear()
        def resumed(*a,**kw):
            calls.append(kw["seed"])
            return original(*a,**kw)
        editor.render_candidate=resumed
    result = editor.make_edit(sources,opts,None,work,music_path=None if automatic else track,resume=resume)
    if resume_fixture:
        assert calls==[1],calls
        assert result["competition"]["resumed_trials"]==[0],result["competition"]
        print("Restart decoded saved candidate; only missing candidate rendered:",calls,flush=True)
    if story_fixture:
        assert len(directed)==2, directed
        assert result['story']['status']=='directed'
        checks=result['story_alignment']
        assert len(checks)==3 and all(c['retained'] for c in checks), checks
        print('Story anchor retention before and after repair:', result.get('story_before_repair'),checks,flush=True)
    if automatic:
        assert result['sound']['source']=='authorized local library' and not result['degraded']
        assert len(result['sound']['auditions'])>=2
        print('Auditioned',result['sound']['auditions'])
    import sqlite3
    with closing(sqlite3.connect(editor.CACHE/'trials.sqlite3')) as db:
        records = db.execute('select report,chosen from trials where job=? order by trial',
                             (result["competition"]["job"],)).fetchall()
    assert len(records)==2 and sum(r[1] for r in records)==1
    if story_fixture:
        assert len(effect_replies)==1, effect_replies
        baseline=json.loads(records[0][0])
        design=json.loads(records[1][0])
        assert not any(x.get("analysis_reused") for x in baseline["source_review"])
        if not resume_fixture:
            assert all(x.get("analysis_reused") for x in design["source_review"]), design["source_review"]
            print("Verified raw source reuse on alternative:",[x["analysis_reused"] for x in design["source_review"]],flush=True)
        assert design["story"].get("temporal_observations"), design["story"]
        assert design["story"]["temporal_observations"][0]["role"]=="establish"
        print("Temporal observation retained in alternative trial:",design["story"]["temporal_observations"],flush=True)
        assert design["effect_plan"]["status"]=="directed"
        assert design["effect_plan"]["adjustments"]==effect_replies[0]["adjustments"]
        assert any(p.get("directed_effect") for p in design["timeline"])
        print("Grounded effect plan retained in trial:",design["effect_plan"],flush=True)
    for raw, chosen in records:
        m = json.loads(raw)['metrics']
        assert m['watch']['shot_evidence'], "No decoded interior shot observations"
        if exact:
            assert json.loads(raw)['excerpt']['start_sample']==150192
            print('Source sample 150192',m['soundtrack'])
            assert m['soundtrack']['verified'] and max(map(abs,m['soundtrack']['delay_samples']))<=1
        print('selected' if chosen else 'alternate', m)
        assert m['frames']==180 and not m['silent'] and m['av_length_gap_s']<.05
        assert m['over_full_scale']==0
    if exact:
        decoded = editor.load_audio(result['preview'],48000,2)
        ref = editor.load_audio(track,48000,2)[150192:150192+6*48000]
        check = editor.soundtrack.verify(ref,decoded)
        print('Preview verification',check)
        assert check['verified'] and max(map(abs,check['delay_samples']))<=1
    assert Path(result['preview']).stat().st_size>0
    assert (editor.CACHE/'dashboard.html').exists()
    assert Path(result['path']).stat().st_size>0


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))
