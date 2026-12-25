from contextlib import closing
import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from studio.competition import direction, compare_sheets, rank, decode_video
from studio.runtime import digest, check_manifest
from studio.timing import anchor, frame_counts, align


def synthetic_review(sheet, sequence=None, *, frames=2, fps=1.):
    """Protocol-only mock inputs; real decoded coverage is tested separately."""
    from PIL import Image
    from studio import critic
    sheet=Path(sheet);sequence=Path(sequence or sheet)
    samples,owners=critic.sequence_sample_plan([frames],fps)
    colors=critic.color_sample_plan(samples)
    master=hashlib.sha256(sheet.read_bytes()+sequence.read_bytes()).hexdigest()
    ratio=16/9
    def raster(seed,indices,is_color):
        tile=critic.compact_review_tile(ratio,color=is_color)
        size=critic.compact_review_image_size(tile,len(indices),color=is_color)
        color=tuple(hashlib.sha256(seed.read_bytes()).digest()[:3])
        path=sheet.with_name(sheet.name+f'.{frames}.{fps}.mock-'+('color' if is_color else 'sequence')+'.png')
        Image.new('RGB',size,color).save(path)
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        return path,dict(tile_size=list(tile),image_size=list(size),image_pixels=size[0]*size[1],display_aspect=ratio,
                         master_sha256=master,sample_decode_sha256=sha,image_sha256=sha)
    seq_path,seq_raster=raster(sequence,samples,False)
    color_path,color_raster=raster(sheet,colors,True)
    record=dict(schema=1,frames=frames,fps=fps,duration_s=round(frames/fps,6),shot_count=1,shot_frame_counts=[frames],
                sample_frames=samples,sample_shots=owners,sample_times_s=[round(k/fps,6) for k in samples],
                represented_shots=1,complete_shot_coverage=True,max_gap_frames=max(b-a for a,b in zip(samples,samples[1:])),**seq_raster)
    color_record=dict(schema=1,frames=frames,fps=fps,sample_frames=colors,sample_shots=[0]*len(colors),
                      sample_times_s=[round(k/fps,6) for k in colors],**color_raster)
    return dict(sheet=sheet,_sequence_sheet=seq_path,_sequence_review=record,
                _color_review_sheet=color_path,_color_review=color_record,ai=True)


def synthetic_review_pair(testcase):
    root=Path(testcase.enterContext(tempfile.TemporaryDirectory()))
    a,b=root/'a',root/'b';a.write_bytes(b'A');b.write_bytes(b'B')
    return synthetic_review(a),synthetic_review(b)


class Tests(unittest.TestCase):
    def test_cumulative_rounding(self):
        for fps in (24,30,60,120):
            durations = [.137,.195,.309,.245]*35
            counts = frame_counts(durations,fps)
            self.assertLessEqual(max(abs(np.cumsum(counts)-np.cumsum(durations)*fps)),.500001)
        with self.assertRaises(ValueError):
            frame_counts([.001]*3,30)

    def test_anchor(self):
        for fps in (24,30,60):
            speed = np.linspace(.6,1.4,fps)
            tau = np.r_[0,np.cumsum(speed[:-1])/fps]
            target = tau[fps//2]+.03
            mapped, v = anchor(tau,speed,fps,target,.5)
            self.assertAlmostEqual(mapped[fps//2],target)
            self.assertEqual(mapped[-1],tau[-1])
            self.assertTrue(np.all(v>0))
            self.assertIsNone(anchor(tau,speed,fps,.99,.1))

    def test_detector_integration(self):
        shot = dict(s=3,src=0,span=1,dur=1,t0=2,ramp=True)
        args = ([shot],['test'],[dict(duration=5,fps=30)],dict(beats=[2.5],strength=[1.]),30,
                lambda *args,**kw:[(3.5,1)])
        align(*args)
        self.assertEqual(shot['_anchor'],(.5,.5))
        shot['hits']=[(.5,'rewind')]
        align(*args)
        self.assertNotIn('_anchor',shot)

    def test_reject_tool_injection(self):
        first = dict(pace=.4,qc={'notes':[]})
        for invalid in [None, [], {'pace':'fast','intent':'ok','cmd':'x'}, {'pace':{},'intent':'x'}]:
            self.assertEqual(direction(first,'',lambda _:invalid)['source'],'timing heuristic')
        self.assertEqual(direction(first,'',lambda _:dict(pace='fast',intent='rise'))['pace'],'fast')

    def test_judge_schema(self):
        first,second=synthetic_review_pair(self)
        for answer in (True,0,'2',3):
            self.assertIsNone(compare_sheets(first,second,'',lambda *a,**k:dict(winner=answer,reason='test')))
        self.assertEqual(compare_sheets(first,second,'',lambda *a,**k:dict(winner=2,reason='test'))['winner'],2)

    def test_silence(self):
        m = dict(silent=False,av_length_gap_s=.01,video_error_s=0,over_full_scale=0,
                 faults_s=dict(black=[],frozen=[],flashcut=[],repeat=[],soft=[]),near_static_s=[])
        self.assertLess(rank(m),rank(dict(m,silent=True)))
        self.assertEqual(rank(m),rank(dict(m,silent=True,intentional_silence=True)))
        self.assertGreater(rank(dict(m,intentional_silence=True)),rank(m))
        self.assertGreater(rank(dict(m,story_lost=1)),rank(m))
        self.assertGreater(rank(dict(m,freeze_duration=1.3)),rank(dict(m,freeze_duration=.5)))

    def test_blob_tamper(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            blob = root/'blobs'/'data'
            blob.parent.mkdir()
            blob.write_bytes(b'abc')
            key = digest(blob)
            blob = blob.rename(blob.parent/('sha256-'+key))
            layer = dict(size=3,digest='sha256:'+key,mediaType='application/vnd.ollama.image.model')
            path = root/'manifests/registry.ollama.ai/library/test/1'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(dict(config=layer,layers=[layer])))
            check_manifest('test:1',root,digest(path))
            blob.write_bytes(b'abd')
            with self.assertRaises(ValueError):
                check_manifest('test:1',root,digest(path))

    def test_reference_inventory(self):
        from reference_benchmark import reference_records
        records = reference_records()
        expected = (57,2224) if Path('refdb.json').exists() else (6,240)
        self.assertEqual((len(records),sum(len(r['cuts']) for r in records.values())),expected)
        for r in records.values():
            times = [c['t'] for c in r['cuts']]
            self.assertEqual(times,sorted(times))
            self.assertTrue(all(0 <= t <= r['dur'] for t in times))


class LocalModels(unittest.TestCase):
    def setUp(self):
        import editor_ai as e
        from unittest.mock import patch
        self.e=e
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.model='qwen3-vl:8b'
        self.enterContext(patch.object(e,'AI_MODE','auto'))
        self.enterContext(patch.object(e,'CACHE',self.root))
        self.enterContext(patch.object(e,'AI',dict(ok=None,tried=0,disabled=False,model=self.model)))
        self.enterContext(patch.dict(e.os.environ,OLLAMA_MODELS=str(self.root),EDITOR_MODEL_SHA256='',EDITOR_AI_MODEL=''))
        self.get=self.enterContext(patch('requests.get'))
        self.post=self.enterContext(patch('requests.post'))
        self.blob=self.root/'blobs'/'weights'
        self.blob.parent.mkdir()
        self.blob.write_bytes(b'abc')
        key=digest(self.blob)
        self.blob=self.blob.rename(self.blob.parent/('sha256-'+key))
        layer=dict(size=3,digest='sha256:'+key,mediaType='application/vnd.ollama.image.model')
        path=self.root/'manifests/registry.ollama.ai/library/qwen3-vl/8b'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(dict(config=layer,layers=[layer])))
        self.tag=dict(models=[dict(name=self.model,digest=digest(path))])
        self.get.return_value.json.return_value=self.tag
        self.get.return_value.status_code=200

    def test_auto_uses_installed_8b_when_gpu_query_unavailable_without_pull(self):
        from unittest.mock import patch
        self.e.AI['model']=None
        self.post.return_value.__enter__.return_value.iter_lines.return_value=[b'{"status":"success"}']
        with patch.object(self.e,'gpu_vram_mb',return_value=0),patch.dict(self.e.os.environ,EDITOR_AI_MODEL=''):
            self.assertTrue(self.e.ai_ready())
        self.assertEqual(self.e.AI['model'],'qwen3-vl:8b')
        self.post.assert_not_called()

    def test_missing_model_and_corrupt_local_weights_never_pull(self):
        self.get.return_value.json.return_value=dict(models=[])
        messages=[]
        def progress(msg,**kw):
            messages.append(msg)
        self.assertFalse(self.e.ai_ready(progress))
        self.assertIn('not installed',self.e.AI['issue'])
        self.post.assert_not_called();self.assertFalse(list(self.root.glob('verified-*')))
        self.e.AI['tried']=0
        self.get.return_value.json.return_value=self.tag
        self.blob.write_bytes(b'xyz')
        self.assertFalse(self.e.ai_ready(progress))
        self.assertIn('SHA-256',self.e.AI['issue'])
        self.assertTrue(any('Verifying installed' in x for x in messages))
        self.assertFalse(any('Downloading' in x for x in messages))
        self.post.assert_not_called();self.assertFalse(list(self.root.glob('verified-*')))
        self.assertIsNone(self.e.ai_json('must not run'))

    def test_auto_uses_compatible_installed_smaller_tag_but_not_oversized(self):
        from unittest.mock import patch
        self.e.AI['model']=None
        with patch.object(self.e,'gpu_vram_mb',return_value=24000):
            self.assertTrue(self.e.ai_ready()) # 30B not installed; use verified local 8B
        self.assertEqual(self.e.AI['model'],'qwen3-vl:8b');self.post.assert_not_called()
        self.e.AI.update(ok=False,model=None,tried=0,issue=None)
        with patch.object(self.e,'gpu_vram_mb',return_value=6000):
            self.assertFalse(self.e.ai_ready())
        self.assertIn('No compatible installed',self.e.AI['issue']);self.post.assert_not_called()

    def test_explicit_tag_and_digest_never_silently_substitute(self):
        from unittest.mock import patch
        self.e.AI['model']=None
        with patch.dict(self.e.os.environ,EDITOR_AI_MODEL='qwen3-vl:30b'):
            self.assertFalse(self.e.ai_ready())
        self.assertIn('qwen3-vl:30b is not installed',self.e.AI['issue']);self.post.assert_not_called()
        self.e.AI.update(tried=0,issue=None)
        # A digest-only pin cannot be silently applied to a different tag.
        with patch.dict(self.e.os.environ,EDITOR_MODEL_SHA256=self.tag['models'][0]['digest']), \
             patch.object(self.e,'gpu_vram_mb',return_value=24000):
            self.assertFalse(self.e.ai_ready())
        self.assertIn('No compatible installed',self.e.AI['issue']);self.post.assert_not_called()
        self.e.AI.update(tried=0,issue=None)
        with patch.dict(self.e.os.environ,EDITOR_AI_MODEL='qwen3-vl:8b',EDITOR_MODEL_SHA256=self.tag['models'][0]['digest']):
            self.assertTrue(self.e.ai_ready())
        self.post.assert_not_called()

    def test_cached_ready_tag_does_not_override_new_explicit_selection(self):
        from unittest.mock import patch
        self.assertTrue(self.e.ai_ready())
        with patch.dict(self.e.os.environ,EDITOR_AI_MODEL='qwen3-vl:30b'):
            report=self.e.ai_status_report(check_service=False)
            self.assertIn('selected tag has not been verified',report)
            self.assertFalse(self.e.ai_ready())
        self.assertIn('qwen3-vl:30b is not installed',self.e.AI['issue']);self.post.assert_not_called()

    def test_missing_ollama_does_not_auto_install_program(self):
        from unittest.mock import patch
        with patch.object(self.e,'_ollama_up',return_value=False), \
             patch.object(self.e,'_ollama_exe',return_value=None), \
             patch.object(self.e.subprocess,'run') as install,patch.object(self.e.subprocess,'Popen') as start:
            self.assertFalse(self.e.ai_ready())
        install.assert_not_called();start.assert_not_called();self.post.assert_not_called()
        self.assertIn('No automatic download attempted',self.e.AI['issue'])

    def test_diagnostics_distinguishes_service_files_and_inference_without_model_call(self):
        from unittest.mock import Mock
        bot=self.e.Bot.__new__(self.e.Bot);bot.send=Mock()
        bot.command(1,{'ai':True},'/diagnostics')
        report=bot.send.call_args.args[1]
        self.assertIn('service: reachable',report);self.assertIn('not verified in this process',report)
        self.assertIn('inference: not yet observed',report);self.assertIn('not proof of creative quality',report)
        self.post.assert_not_called()
        self.assertTrue(self.e.ai_ready())
        bot.command(1,{'ai':True},'/diagnostics')
        report=bot.send.call_args.args[1]
        self.assertIn('verified against local digest and pin',report)
        self.assertIn('inference: not yet observed',report);self.post.assert_not_called()
        self.post.return_value.status_code=200
        self.post.return_value.json.return_value={'message':{'content':'{"fixture":1}'}}
        self.assertEqual(self.e.ai_json('fixture'),{'fixture':1})
        self.assertEqual(self.e.ai_json('fixture',images=['fixture']),{'fixture':1})
        calls=self.post.call_count
        bot.command(1,{'ai':False},'/diagnostics')
        report=bot.send.call_args.args[1]
        self.assertIn('Local text inference: parseable response',report)
        self.assertIn('Local visual inference: parseable response',report)
        self.assertIn('Saved AI default: off',report)
        self.assertIn('not proof of creative quality',report)
        self.assertEqual(self.post.call_count,calls) # diagnostics starts no inference
        self.post.return_value.status_code=503
        self.post.return_value.text='fixture failure'
        self.assertIsNone(self.e.ai_json('fixture',images=['fixture']))
        bot.command(1,{'ai':True},'/diagnostics')
        self.assertIn('Local visual inference: request failed',bot.send.call_args.args[1])
        self.assertNotIn('fixture failure',bot.send.call_args.args[1])

    def test_redirect_or_invalid_local_tags_is_not_service_ready(self):
        self.get.return_value.status_code=302
        self.assertFalse(self.e._ollama_up())
        self.assertIs(self.get.call_args.kwargs['allow_redirects'],False)
        self.get.return_value.status_code=200
        self.get.return_value.json.return_value={'not_models':[]}
        self.assertFalse(self.e._ollama_up())
        self.post.assert_not_called()

    def test_verified_pin_survives_change(self):
        self.assertTrue(self.e.ai_ready())
        pin=next(self.root.glob('verified-*'))
        original=pin.read_text()
        self.assertEqual(self.e.AI['verified_model'],self.model)
        self.assertEqual(self.e.AI['verified_digest'],original)
        self.e.AI['ok']=False
        self.tag['models'][0]['digest']='a'*64
        self.assertFalse(self.e.ai_ready())
        self.assertIn('changed',self.e.AI['issue'])
        self.assertEqual(original,pin.read_text())

    def test_model_value_error_is_private(self):
        from unittest.mock import patch
        with patch('studio.runtime.verify_model',side_effect=ValueError('private body')):
            self.assertFalse(self.e.ai_ready())
        self.assertIn('ValueError',self.e.AI['issue'])
        self.assertNotIn('private body',self.e.AI['issue'])

    def test_v2_wins_over_downgrade_anchor(self):
        old=self.root/'manifests/registry.ollama.ai/library/qwen3-vl/8b'
        new=self.root/'manifests-v2/ollama.com/library/qwen3-vl/8b'
        new.parent.mkdir(parents=True)
        new.write_bytes(old.read_bytes())
        anchor=json.loads(old.read_bytes())
        anchor['layers'].append(dict(mediaType='application/vnd.docker.distribution.manifest.v2+json',
                                    size=new.stat().st_size,digest='sha256:'+digest(new)))
        old.write_text(json.dumps(anchor))
        self.assertNotEqual(digest(old),digest(new))
        self.assertTrue(self.e.ai_ready())
        check_manifest(self.model,self.root,digest(new))
        with self.assertRaisesRegex(ValueError,'manifest digest mismatch'):
            check_manifest(self.model,self.root,digest(old))
        self.blob.write_bytes(b'xyz')
        with self.assertRaisesRegex(ValueError,'SHA-256'):
            check_manifest(self.model,self.root,digest(new))

    def test_v2_manifest_list(self):
        old=self.root/'manifests/registry.ollama.ai/library/qwen3-vl/8b'
        key=digest(old)
        child=self.root/'blobs'/('sha256-'+key)
        old.rename(child)
        new=self.root/'manifests-v2/ollama.com/library/qwen3-vl/8b'
        new.parent.mkdir(parents=True)
        new.write_text(json.dumps(dict(mediaType='application/vnd.ollama.manifest.list.v2+json',
                              manifests=[dict(digest='sha256:'+key)])))
        check_manifest(self.model,self.root,digest(new))
        child.write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError,'Child manifest'):
            check_manifest(self.model,self.root,digest(new))
        child.unlink()
        with self.assertRaisesRegex(ValueError,'No local child'):
            check_manifest(self.model,self.root,digest(new))


class Decode(unittest.TestCase):
    def fail(self, text):
        return subprocess.CalledProcessError(1,['ffmpeg'],stderr=text.encode())

    def test_real_decode_keeps_every_frame(self):
        with tempfile.TemporaryDirectory() as folder:
            clip = str(Path(folder)/'clip.mp4')
            subprocess.run(['ffmpeg','-nostdin','-v','error','-f','lavfi','-i','testsrc=duration=1:size=64x64:rate=25',
                            '-c:v','libx264','-pix_fmt','yuv420p',clip],check=True)
            data = decode_video(clip)
        self.assertEqual(len(data),25*96*54)

    def test_falls_back_between_option_names(self):
        for rejected, first, second in (('fps_mode','-fps_mode','-vsync'),('vsync','-vsync','-fps_mode')):
            seen = []
            def run(cmd,**kw):
                seen.append(cmd)
                if '-'+rejected in cmd:
                    raise self.fail(f"Unrecognized option '{rejected}'.")
                return subprocess.CompletedProcess(cmd,0,stdout=b'ok')
            with mock.patch('studio.competition.subprocess.run',run):
                self.assertEqual(decode_video('x.mp4'),b'ok')
            if rejected == 'fps_mode':
                self.assertEqual(len(seen),2)
                self.assertIn('-vsync',seen[1])
            else:
                self.assertEqual(len(seen),1)

    def test_decode_errors_are_not_retried(self):
        calls = []
        def run(cmd,**kw):
            calls.append(cmd)
            raise self.fail('Invalid data found when processing input')
        with mock.patch('studio.competition.subprocess.run',run):
            with self.assertRaises(subprocess.CalledProcessError):
                decode_video('x.mp4')
        self.assertEqual(len(calls),1)

    def test_both_options_rejected_raises(self):
        def run(cmd,**kw):
            raise self.fail("Unrecognized option 'anything'.")
        with mock.patch('studio.competition.subprocess.run',run):
            with self.assertRaises(subprocess.CalledProcessError):
                decode_video('x.mp4')


class CreativeTests(unittest.TestCase):
    def test_brief_roundtrip(self):
        import editor_ai as editor
        for intent in ('aura', 'hard', 'smooth', 'sad', 'emotional'):
            subject, rest = editor.person_from_text(
                f'Make edit of Lucia Caminos {intent} edit, 15s song: A - B from 45s')
            self.assertEqual(subject, 'Lucia Caminos')
            parsed = editor.parse_opts(rest)
            self.assertEqual((parsed['intent'],parsed['length'],parsed['song'],parsed['song_at']),
                             (intent,15,'A - B',45))
            self.assertNotIn('aura_on', parsed)
        self.assertTrue(editor.parse_opts('glow')['aura_on'])
        self.assertNotIn('intent', editor.parse_opts('Alice song: Artist - Sad Edit'))
        name, rest = editor.person_from_text('Lucia Caminos dark aura edit, insane velocity')
        self.assertEqual(name,'Lucia Caminos')
        self.assertEqual(editor.parse_opts(rest)['pace'],'insane')

    def test_moment_preferences(self):
        from studio.momentum import moment_bias
        calm = dict(mot=.1,face=.95,detail=.9,peak=0)
        action = dict(mot=.9,face=.1,detail=.7,peak=1)
        for intent in ('sad','aura'):
            self.assertGreater(moment_bias(calm,intent,'payoff'),moment_bias(action,intent,'payoff'))
        self.assertLess(moment_bias(calm,'hard','payoff'),moment_bias(action,'hard','payoff'))
        self.assertEqual(moment_bias(action,'','payoff'),0)

    def test_visual_comparison(self):
        from studio.competition import review_pair, prefers_challenger
        shot,other=synthetic_review_pair(self)
        ask = mock.Mock()
        for winner in (1,2):
            ask.side_effect = [dict(winner=i,reason='test') for i in (winner,3-winner)]
            result,_ = review_pair(shot,other,(0,.12),(0,.11),'subject',ask,True)
            self.assertEqual(prefers_challenger((0,.11),(0,.12),result),winner==2)
        ask.reset_mock(side_effect=True)
        for other_rank, enabled in [((1,.12),True),((0,.24),True),((0,.12),False)]:
            self.assertIsNone(review_pair(shot,other,(0,.12),other_rank,'',ask,enabled)[0])
        ask.assert_not_called()
        ask.return_value = None
        result,_ = review_pair(shot,other,(0,.12),(0,.11),'',ask,True)
        self.assertTrue(prefers_challenger((0,.11),(0,.12),result))

    def test_preview_only_for_final_winner(self):
        import os
        from studio import competition
        metrics = dict(soundtrack=dict(verified=True),watch=dict(joins=[],weak=None,mean_cost=.1),
                       faults_s={k:[] for k in ('black','frozen','flashcut','soft','repeat')},
                       frames=90,silent=False,av_length_gap_s=0,video_error_s=0,
                       over_full_scale=0,near_static_s=[])
        preview = mock.Mock(return_value="preview.mp4")
        def render(srcs,settings,progress,work,**kw):
            self.assertFalse(settings["preview"])
            work.mkdir()
            path=kw["out_path"]
            path.write_bytes(b"test")
            return dict(path=path,mode="montage",timeline=[],excerpt={},music=True,
                        pace=.5,_preview=preview)
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ,EDITOR_CANDIDATES='2'), \
             mock.patch.object(competition,'inspect_render',return_value=metrics), \
             mock.patch.object(competition,'verify_preview') as validate, \
             mock.patch.object(competition,'refresh'):
            root=Path(d)
            result=competition.compete(render,None,root,root,[],dict(ai=False,pace='fast'),None,root)
            self.assertEqual(result["preview"],"preview.mp4")
            preview.assert_called_once_with(root/'trial_0'/'candidate.mp4')
            validate.assert_called_once_with(Path(result['path']),"preview.mp4",
                                             dict(metrics,soundtrack_required=True,soundtrack_quality_issue=None))


class BlindReviewTests(unittest.TestCase):
    def test_swaps_images_and_evidence(self):
        from studio.competition import review_pair
        with tempfile.TemporaryDirectory() as folder:
            a, b = [Path(folder)/f'{x}.jpg' for x in ('a','b')]
            a.write_bytes(b'A')
            b.write_bytes(b'B')
            seen, audit = [], []
            def ask(prompt, images):
                seen.append((json.loads(prompt.split('Brief data: ')[1])['measurements'], images))
                return dict(winner=len(seen), reason='portrait more legible')
            context = dict(measurements=['left','right'])
            decision, status = review_pair(synthetic_review(a),synthetic_review(b),
                                           (0,.1),(0,.12),context,ask,True,audit)
            self.assertEqual(status, 'visual comparison')
            self.assertEqual(decision['winner'], 1)
            self.assertEqual(seen[1], (seen[0][0][::-1], seen[0][1][2:]+seen[0][1][:2]))
            self.assertEqual(context['measurements'], ['left','right'])
            self.assertEqual([x['order'] for x in audit], [[1,2],[2,1]])

    def test_abstention_and_order_bias(self):
        from studio.competition import review_pair, prefers_challenger
        shot,second=synthetic_review_pair(self)
        for response, expected in [(dict(winner=1,reason='same slot'), 'order disagreement'),
                                   (dict(winner=2,reason='  '), 'missing sheets or invalid response'),
                                   (dict(refusal=True), 'missing sheets or invalid response'),
                                   (None, 'missing sheets or invalid response')]:
            decision, status = review_pair(shot,second,(0,.02),(0,.03),{},mock.Mock(return_value=response),True)
            self.assertIsNone(decision)
            self.assertEqual(status, expected)
            self.assertFalse(prefers_challenger((0,.03),(0,.02),decision))
        ask = mock.Mock(side_effect=TimeoutError)
        for other in (dict(ai=False), second):
            self.assertEqual(review_pair(shot,other,(0,.1),(0,.1),{},ask,True), (None,'model unavailable'))
        ask.assert_called_once()

    def _mock_tournament(self, order, costs, choose, faults=None):
        """Exercise actual competition, comparator, image mapping and journal.

        Visual marker PNGs and mocked decoded metrics establish control logic,
        not subjective editing performance. No audio, media, model or network.
        """
        import base64, os, sqlite3
        from PIL import Image
        from studio import competition
        colors=dict(A=(190,20,20),B=(20,190,20),C=(20,20,190),D=(160,160,20))
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); by_image={}; calls=[]; fixtures={}
            for key in order:
                path=root/(key+".png")
                Image.new("RGB",(16,16),colors[key]).save(path)
                fixtures[key]=synthetic_review(path,frames=90,fps=30.)
                for field in ('_color_review_sheet','_sequence_sheet'):
                    by_image[fixtures[key][field].read_bytes()]=key
            def render(srcs,settings,progress,work,**kw):
                key=order[kw["seed"]]; work.mkdir(); kw["out_path"].write_bytes(key.encode())
                return dict(fixtures[key],path=kw["out_path"],mode="montage",timeline=[],
                            excerpt={},music=False,pace=ord(key)-64,qc={})
            def inspect(result):
                key=Path(result["path"]).read_text()
                metric=dict(soundtrack=dict(verified=True),watch=dict(joins=[],weak=None,mean_cost=costs[key]),
                            faults_s={k:[] for k in ("black","frozen","flashcut","repeat","soft")},
                            frames=90,silent=True,intentional_silence=True,av_length_gap_s=0,video_error_s=0,
                            over_full_scale=0,near_static_s=[],story_lost=0)
                metric.update((faults or {}).get(key,{}))
                return metric
            def ask(prompt,images=None):
                pair=[by_image[base64.b64decode(image)] for image in images[::2]]
                self.assertEqual(pair,[by_image[base64.b64decode(image)] for image in images[1::2]])
                measurements=json.loads(prompt.split("Brief data: ")[1])["measurements"]
                self.assertEqual([int(x["median_shot_s"]) for x in measurements],[ord(k)-64 for k in pair])
                winner=choose(pair)
                calls.append((tuple(pair),winner))
                return dict(winner=pair.index(winner)+1 if winner is not None else None,reason="mocked judge control")
            with mock.patch.dict(os.environ,EDITOR_CANDIDATES=str(len(order)),EDITOR_AI="auto",EDITOR_REPAIR="0"), \
                 mock.patch.object(competition,"inspect_render",side_effect=inspect),mock.patch.object(competition,"refresh"):
                result=competition.compete(render,ask,root,root,[],dict(ai=True,pace="fast",preview=False,
                                            automusic=False,original=True),None,root)
            with closing(sqlite3.connect(root/"trials.sqlite3")) as db:
                records={order[i]:json.loads(data) for i,data in db.execute("SELECT trial,report FROM trials")}
                chosen=db.execute("SELECT trial FROM trials WHERE chosen=1").fetchall()
            winner=Path(result["path"]).read_text()
            self.assertEqual(chosen,[(order.index(winner),)])
            return winner,calls,records,result["competition"]

    def test_global_window_prevents_confirmed_pair_cost_ratchet(self):
        costs=dict(A=.10,B=.14,C=.18)
        winner,calls,records,selection=self._mock_tournament("ABC",costs,lambda pair:max(pair,key=costs.get))
        self.assertEqual(winner,"B")
        self.assertEqual(calls,[(('A','B'),'B'),(('B','A'),'B')])
        self.assertEqual(records["C"]["review_status"],"outside global comparison window")
        self.assertEqual(selection["visual_selection"],"visual champion confirmed")
        self.assertTrue(records["B"]["final_visual_validation"]["checks"][0]["cached"])
        self.assertLessEqual(costs[winner]-min(costs.values()),.05)

    def test_confirmed_cyclic_preferences_fall_back_to_technical_leader(self):
        import itertools
        cyclic={frozenset(('A','B')):'A',frozenset(('B','C')):'B',frozenset(('C','A')):'C'}
        for order in itertools.permutations("ABC"):
            with self.subTest(order=order):
                winner,calls,records,selection=self._mock_tournament(order,dict(A=.10,B=.11,C=.12),
                                                                    lambda pair:cyclic[frozenset(pair)])
                self.assertEqual(winner,"A")
                self.assertLessEqual(len(calls),6)
                # No rechecking any existing pair, even under reversed positions.
                self.assertTrue(all(calls[i][0]==calls[i+1][0][::-1] and calls[i][1]==calls[i+1][1]
                                    for i in range(0,len(calls),2)))
                self.assertEqual(len({frozenset(pair) for pair,_ in calls})*2,len(calls))
                if order==tuple("ABC"):
                    audit=records["C"]["final_visual_validation"]
                    self.assertEqual(audit["status"],"visual champion not confirmed; technical fallback")
                    self.assertEqual(audit["checks"][1]["trial_order"],[1,2])
                    self.assertEqual(audit["checks"][1]["winner_trial"],1)
                    self.assertEqual(selection["visual_selection"],audit["status"])

    def test_transitive_visual_champion_and_bounded_confirmation_cost(self):
        costs=dict(A=.10,B=.11,C=.12,D=.13)
        winner,calls,records,selection=self._mock_tournament("ABCD",costs,lambda pair:max(pair))
        self.assertEqual(winner,"D")
        self.assertEqual(len(calls),10)  # three provisional pairs + two missing confirmations
        checks=records["D"]["final_visual_validation"]["checks"]
        self.assertEqual([x["against"] for x in checks],[0,1,2])
        self.assertEqual([x["cached"] for x in checks],[False,False,True])
        self.assertEqual([x["winner_trial"] for x in checks],[3,3,3])
        self.assertEqual(selection["visual_selection"],"visual champion confirmed")
        winner,calls,_,selection=self._mock_tournament("AB",costs,lambda pair:max(pair))
        self.assertEqual(winner,"B")
        self.assertEqual(len(calls),2)  # default two candidates unchanged cost
        winner,calls,_,selection=self._mock_tournament("ABCD",costs,lambda pair:min(pair))
        self.assertEqual(winner,"A")
        self.assertEqual(len(calls),6)  # technical leader needs no extra review
        self.assertNotIn("visual_selection",selection)

    def test_critic_cannot_override_hard_story_or_qc_gate(self):
        from studio.competition import prefers_challenger
        costs=dict(A=.14,B=.10,C=.11)
        critical_faults=dict(black=[0.],frozen=[],flashcut=[],repeat=[],soft=[])
        winner,calls,records,_=self._mock_tournament("ABC",costs,lambda pair:max(pair),
                                                   faults=dict(B=dict(story_lost=1),C=dict(faults_s=critical_faults)))
        self.assertEqual(winner,"A")
        self.assertEqual(calls,[])
        self.assertEqual(records["B"]["review_status"],"outside global comparison window")
        self.assertFalse(prefers_challenger((1,.10),(0,.14),dict(winner=2,reason="bad override")))
        self.assertFalse(prefers_challenger((0,.20),(0,.10),dict(winner=2,reason="bad override")))

    def test_explicit_abstention_invalid_evidence_and_optional_failure(self):
        from studio.competition import review_pair
        from studio.speech import Cancelled
        shot,second=synthetic_review_pair(self);audit=[]
        ask=mock.Mock(return_value=dict(winner=None,reason="indistinguishable from stills"))
        self.assertEqual(review_pair(shot,second,(0,.1),(0,.11),{},ask,True,audit),(None,"model abstained"))
        ask.assert_called_once()
        self.assertEqual(audit,[dict(order=[1,2],winner=None,reason="indistinguishable from stills")])
        ask=mock.Mock(side_effect=RuntimeError("optional reviewer failed"))
        self.assertEqual(review_pair(shot,second,(0,.1),(0,.11),{},ask,True),(None,"model unavailable"))
        self.assertEqual(review_pair(shot,second,(0,.1),(0,.11),dict(measurements=[1]),ask,True),
                         (None,"invalid comparison evidence"))
        ask.assert_called_once()
        with self.assertRaises(Cancelled):
            review_pair(shot,second,(0,.1),(0,.11),{},mock.Mock(side_effect=Cancelled),True)
        self.assertEqual(review_pair(shot,second,(0,float("nan")),(0,.11),{},ask,True),
                         (None,"outside comparison window"))

    def test_final_confirmation_abstention_keeps_technical_render(self):
        costs=dict(A=.10,B=.11,C=.12)
        # B beats A, C beats B, but the missing C/A review abstains.
        winner,calls,records,selection=self._mock_tournament("ABC",costs,
                            lambda pair:None if set(pair)==set("AC") else max(pair))
        self.assertEqual(winner,"A")
        self.assertEqual(len(calls),5)  # no reverse query after explicit abstention
        self.assertEqual(records["C"]["final_visual_validation"]["checks"][0]["review_status"],"model abstained")
        self.assertEqual(selection["visual_selection"],"visual champion not confirmed; technical fallback")

    def test_gpu_probe(self):
        from evaluation.resources import gpu_snapshot
        with mock.patch('shutil.which', return_value=None):
            self.assertEqual(gpu_snapshot(), ([], 'nvidia-smi unavailable'))
        with mock.patch('shutil.which', return_value='nvidia-smi'), mock.patch(
                'subprocess.check_output', return_value='0, Test GPU, 124, 12000, 53\n'):
            rows, warning = gpu_snapshot()
            self.assertIsNone(warning)
            self.assertEqual((rows[0]['used_mib'], rows[0]['busy_percent']), (124, 53))


class CandidateFailureTests(unittest.TestCase):
    def test_failed_alternative_preserves_first_and_cancel_propagates(self):
        import os
        from studio import competition
        from studio.speech import Cancelled
        metrics = dict(soundtrack=dict(verified=True),watch=dict(joins=[],weak=None,mean_cost=.1),
                       faults_s={k:[] for k in ('black','frozen','flashcut','soft','repeat')},
                       frames=90,silent=False,av_length_gap_s=0,video_error_s=0,
                       over_full_scale=0,near_static_s=[])
        def exercise(error):
            with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ,EDITOR_CANDIDATES='2'), \
                 mock.patch.object(competition,'inspect_render',return_value=metrics), \
                 mock.patch.object(competition,'verify_preview') as validate, \
                 mock.patch.object(competition,'refresh'):
                root = Path(d)
                def render(srcs,settings,progress,work,**kw):
                    if kw['seed']:
                        raise error
                    work.mkdir()
                    kw['out_path'].write_bytes(b'first candidate')
                    return dict(path=kw['out_path'],mode='montage',timeline=[],excerpt={},music=True,
                                pace=.5,_preview=lambda path:path)
                if isinstance(error, Cancelled):
                    with self.assertRaises(Cancelled):
                        competition.compete(render,None,root,root,[],dict(ai=False,pace='fast'),None,root)
                    validate.assert_not_called()
                    return
                result = competition.compete(render,None,root,root,[],dict(ai=False,pace='fast'),None,root)
                validate.assert_called_once()
                self.assertEqual(Path(result['path']).read_bytes(),b'first candidate')
                self.assertEqual(result['competition']['failed_trial'],dict(trial=2,error_type='OSError'))
                import sqlite3
                with closing(sqlite3.connect(root/'trials.sqlite3')) as db, db:
                    self.assertEqual(db.execute('select trial,error_type from trial_failures').fetchall(),[(1,'OSError')])
        exercise(OSError('source unavailable'))
        exercise(Cancelled())


class SoundtrackAudibilityGate(unittest.TestCase):
    """The real candidate-selection path with numeric measurement reports only."""

    @staticmethod
    def metrics(lufs,cost=.1,silent=False,verified=True,intentional=False,weak=None):
        return dict(soundtrack=dict(verified=verified,matches=[.99]*7 if verified else [],delay_samples=[0]*7 if verified else []),
                    lufs=lufs,watch=dict(joins=[weak] if weak else [],weak=weak,mean_cost=cost),
                    faults_s={k:[] for k in ('black','frozen','flashcut','soft','repeat')},
                    frames=90,silent=silent,intentional_silence=intentional,av_length_gap_s=0,video_error_s=0,
                    over_full_scale=0,near_static_s=[],audio_hash='same')

    def run_candidates(self,states,opts,music=True,mode='montage',revise=None,count=None):
        from studio import competition
        import os,sqlite3
        results=[]
        progress=lambda message,**kw:results.append(message)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def render(srcs,settings,progress,work,**kw):
                work.mkdir(); p=kw['out_path']; p.write_bytes(f'candidate {kw["seed"]}'.encode())
                return dict(path=p,mode=mode,timeline=[dict(t0=0.,dur=1.,tin=None),dict(t0=1.,dur=2.,tin='zoom')],
                            excerpt=dict(start_sample=0,sha256='fixture') if music else {},music=music,pace=.5,
                            _preview=lambda p:p,_revise=revise,transitions={'zoom':1})
            with mock.patch.dict(os.environ,EDITOR_CANDIDATES=str(count or len(states)),EDITOR_REPAIR='1'), \
                 mock.patch.object(competition,'inspect_render',side_effect=states), \
                 mock.patch.object(competition,'refresh'):
                final=competition.compete(render,None,root,root,[],dict(ai=False,pace='normal',preview=False,**opts),progress,root)
            with closing(sqlite3.connect(root/'trials.sqlite3')) as db:
                records=[(json.loads(raw),chosen) for raw,chosen in db.execute('select report,chosen from trials order by trial')]
            return final,records,results,Path(final['path']).read_bytes()

    def test_explicit_verified_but_very_quiet_mix_loses_even_if_picture_cost_is_lower(self):
        quiet=self.metrics(-52,.1)
        audible=self.metrics(-12,.3)
        final,records,_,payload=self.run_candidates([quiet,audible],{'song':'Authorized fixture recording'})
        self.assertEqual(final['competition']['winner'],1)
        self.assertEqual(payload,b'candidate 1')
        self.assertFalse(final['degraded'])
        self.assertTrue(records[0][0]['degraded'])
        self.assertTrue(records[0][0]['metrics']['soundtrack']['verified'])  # provenance stays distinct
        self.assertEqual(records[0][0]['metrics']['soundtrack_quality_issue'],'selected soundtrack is too quiet (-52.0 LUFS)')
        self.assertEqual(records[0][0]['rank'][0],1)
        self.assertEqual(records[1][0]['rank'][0],0)
        self.assertEqual([chosen for _,chosen in records],[0,1])

    def test_only_degraded_candidate_reports_exact_failure_and_skips_visual_only_repair(self):
        weak=dict(index=1,time_s=1.,kind='zoom',cost=.8)
        for state,reason in ((self.metrics(-52,weak=weak),'too quiet'),
                             (self.metrics(-30,silent=True,weak=weak),'effectively silent'),
                             (self.metrics(-12,verified=False,weak=weak),'missing or unverified')):
            with self.subTest(reason=reason):
                revise=mock.Mock(side_effect=AssertionError('visual repair cannot fix failed mix'))
                final,records,messages,_=self.run_candidates([state],{'song':'Authorized fixture recording'},revise=revise)
                self.assertTrue(final['degraded'])
                self.assertTrue(records[0][0]['metrics']['soundtrack_required'])
                self.assertIn(reason,final['competition']['metrics']['soundtrack_quality_issue'])
                self.assertTrue(any(reason in m and 'Degraded result' in m for m in messages))
                revise.assert_not_called()

    def test_source_only_short_dialogue_or_intentional_silence_has_no_song_floor(self):
        for state in (self.metrics(-52,verified=False),self.metrics(-70,silent=True,verified=False,intentional=True)):
            final,records,_,_=self.run_candidates([state],{'original':True,'automusic':False},music=False)
            self.assertFalse(final['degraded'])
            self.assertFalse(records[0][0]['metrics']['soundtrack_required'])
            self.assertIsNone(final['competition']['metrics']['soundtrack_quality_issue'])
        # Explicit requested soundtrack still requires verification if a candidate
        # reports no music; a generic non-silent source bed is not a substitute.
        final,_,_,_=self.run_candidates([self.metrics(-12,verified=False)],{'song':'Authorized fixture recording'},music=False)
        self.assertTrue(final['degraded'])

    def test_existing_loudness_floor_and_unknown_measurement_are_not_invented(self):
        from studio.competition import required_soundtrack_issue
        for lufs in (-30.,-12.,None):
            self.assertIsNone(required_soundtrack_issue(self.metrics(lufs)))
        self.assertIn('too quiet',required_soundtrack_issue(self.metrics(-30.1)))

    def test_revision_cannot_reintroduce_known_soundtrack_quality_fault(self):
        weak=dict(index=1,time_s=1.,kind='zoom',cost=.8)
        state=self.metrics(-12,weak=weak)
        degraded=self.metrics(-52,.1,weak=None)
        revise=mock.Mock(return_value=('not-kept.mp4',{}))
        final,records,_,payload=self.run_candidates([state,degraded],{'song':'Authorized fixture recording'},revise=revise,count=1)
        self.assertFalse(final['degraded'])
        self.assertEqual(payload,b'candidate 0')
        self.assertEqual(final['competition']['metrics']['lufs'],-12)
        self.assertFalse(final['competition']['revision']['accepted'])
        self.assertIn('too quiet',records[0][0]['repairs'][0]['after']['soundtrack_quality_issue'])
        revise.assert_called_once_with(1)
