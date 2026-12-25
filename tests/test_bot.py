"""No Telegram calls. Exercise actual pairing and dispatch with isolated state."""
import os
import tempfile
import unittest
from unittest.mock import patch, Mock


class BotTests(unittest.TestCase):
    def test_pair_and_reject_updates(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,dict(
                EDITOR_DATA=folder,EDITOR_ALLOWED_IDS='')):
            import editor_ai as editor
            with patch.object(editor,'load_cfg',return_value={}),patch.object(editor,'save_cfg'):
                bot = editor.Bot('test')
                key = '/start '+bot.pair_code
                self.assertFalse(bot.is_allowed(1,-10,key))
                self.assertTrue(bot.is_allowed(1,1,key))
                self.assertFalse(bot.is_allowed(2,2,key))
                bot.send = Mock()
                bot.download = Mock(side_effect=AssertionError('unexpected download'))
                for name in ('editor_ai.py','start_editor_bot.bat'):
                    bot.handle({'chat':{'id':1},'from':{'id':1},'document':{'file_name':name}})
                self.assertEqual(bot.send.call_count,2)
                bot.download.assert_not_called()
                bot.rq.close()

    def test_windows_worker_and_status(self):
        import io,contextlib,threading,queue
        from pathlib import Path
        import editor_ai as e
        with tempfile.TemporaryDirectory() as d, contextlib.ExitStack() as stack:
            for field in ('WORK','INBOX','LIBRARY_DIR'):
                stack.enter_context(patch.object(e,field,Path(d)))
            stack.enter_context(patch.object(e,'RUNNING_JOB',Path(d)/'running.json'))
            stack.enter_context(patch.object(e,'save_cfg'))
            b=e.Bot.__new__(e.Bot)
            b.cfg={'chats':{'1':{'ai':False}}}
            b.current=None
            b.pending_opts={}
            b.jobs=queue.Queue()
            b.journal=e.JobJournal(Path(d)/'jobs.sqlite3')
            b.cancel_flag=threading.Event()
            b.is_allowed=lambda *a:True
            b.send=Mock(return_value={'message_id':7})
            updated=threading.Event()
            def update(chat,mid,text):
                updated.set()
                return True
            b.edit=Mock(side_effect=update)
            def search(name,dest,progress,**kw):
                progress("🔎 Checking channels…")
                updated.wait(3)
                raise e.UserError('controlled stop')
            stream=io.TextIOWrapper(io.BytesIO(),encoding='cp1252')
            stack.enter_context(contextlib.redirect_stdout(stream))
            search_mock=stack.enter_context(patch.object(e,'gather_footage',side_effect=search))
            def send(t):
                b.handle(dict(chat=dict(id=1),text=t))
            send('Lucia Caminos')
            b.current=b.jobs.get_nowait()
            b.run_job(b.current)
            search_mock.assert_called_once()
            self.assertTrue(updated.is_set())
            self.assertIn('controlled stop',b.send.call_args.args[1])
            send('/status')
            self.assertIn('Checking channels',b.send.call_args.args[1])
            b.current=None
            send('/song Artist - Song from 0:09.125')
            render=stack.enter_context(patch.object(e,'make_edit',side_effect=e.UserError('controlled stop')))
            (Path(d)/'Driver.mp4').touch()
            for request,at in [('Driver',9.125),('Driver from 1.005s',1.005),('Driver best part',None)]:
                send(request)
                b.run_job(b.jobs.get_nowait())
                opts=render.call_args.args[1]
                self.assertEqual(opts.get('song_at'),at)
                self.assertEqual(opts.get('song_from'),'time' if at is not None else 'best')


class CommandAuditTests(unittest.TestCase):
    def setUp(self):
        import queue
        import threading
        from pathlib import Path
        import editor_ai as e
        self.e=e
        self.folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(e,'CACHE',self.folder))
        self.save=self.enterContext(patch.object(e,'save_cfg'))
        self.b=e.Bot.__new__(e.Bot)
        self.b.cfg={'owner':1,'owner_chat':1,'chats':{}}
        self.b.allowed=set()
        self.b.pair_code=None
        self.b._incoming_event=None
        self.b.pending_opts={}
        self.b.albums={}
        self.b.ref_groups=set()
        self.b.jobs=queue.Queue()
        self.b.current=None
        self.b.lock=threading.Lock()
        self.b.journal=e.JobJournal(self.folder/'jobs.sqlite3')
        self.b.send=Mock(return_value={'message_id':7})
        self.b.call=Mock()
        self.c=self.b.chat_cfg(1)

    def message(self,text=None,**extra):
        msg={'chat':{'id':1,'type':'private'},'from':{'id':1,'is_bot':False},**extra}
        if text is not None:
            msg['text']=text
        self.b.handle(msg)

    def test_numeric_subject_and_video_caption_do_not_consume_rating(self):
        self.c['rate_edit']='fixture'
        with patch.object(self.e,'feedback_record') as record,patch.object(self.e,'feedback_rows',return_value=[]):
            for name in ('2Pac','2-Pac'):
                self.message(name)
                job=self.b.jobs.get_nowait()
                self.assertEqual(job['items'][0]['name'],name)
            self.message(caption='5',video={'file_id':'fixture'})
            self.assertEqual(self.b.jobs.get_nowait()['items'][0]['file_id'],'fixture')
            record.assert_not_called()
            self.assertEqual(self.c['rate_edit'],'fixture')
            self.message('3/5 too slow')
            row=record.call_args.args[0]
            self.assertEqual((row['rating'],row['notes']),(3,'too slow'))
            self.assertNotIn('rate_edit',self.c)

    def test_edit_style_caption_not_reference_or_template(self):
        for caption in ('cinematic car style 10s','exact beat timing 20s','copy that camera motion'):
            with patch('threading.Thread') as thread:
                self.message(caption=caption,video={'file_id':'fixture'})
                thread.assert_not_called()
            self.assertEqual(self.b.jobs.get_nowait()['text'],caption)
        for caption,target in [('ref','learn_reference'),('ref: car','learn_reference'),('template car','learn_template')]:
            with patch('threading.Thread') as thread:
                self.message(caption=caption,video={'file_id':'fixture'})
                self.assertEqual(thread.call_args.kwargs['target'].__name__,target)
            self.assertTrue(self.b.jobs.empty())

    def test_person_command_aliases_keep_original_brief(self):
        brief='Make an atmospheric, emotional edit of a sunrise over a mountain 15s'
        self.message(brief)
        plain=self.b.jobs.get_nowait()
        for alias in ('/person','/edit','/make'):
            self.message(alias+' '+brief)
            command=self.b.jobs.get_nowait()
            self.assertEqual(command['items'],plain['items'])
            self.assertEqual(command['text'],plain['text'])

    def test_length_must_be_whole_and_in_range(self):
        self.c['length']=27
        for arg in ('-12','30.5','abc40xyz','4','181','20 40',''):
            self.message('/length '+arg)
            self.assertEqual(self.c['length'],27)
            self.assertIn('whole number',self.b.send.call_args.args[1])
        for arg,expected in [('5',5),('70 seconds',70),('180s',180)]:
            self.message('/length '+arg)
            self.assertEqual(self.c['length'],expected)

    def test_failed_or_invalid_audio_replacement_keeps_previous(self):
        # Mock bytes and metadata only, no music creation or playback.
        old=self.folder/'music_1.wav'
        old.write_bytes(b'old fixture')
        self.c.update(music=str(old),music_name='old',song_at=4.125)
        self.b.pending_opts[1]=('from 4.125s',123)
        before=dict(self.c)
        audio={'file_id':'mocked','file_name':'new.wav'}
        def fail(fid,dest):
            dest.write_bytes(b'partial fixture')
            raise self.e.UserError('controlled failure')
        def receive(fid,dest):
            dest.write_bytes(b'new fixture')
        self.b.download=Mock(side_effect=fail)
        self.message(audio=audio)
        self.assertEqual(self.c,before)
        self.assertEqual(old.read_bytes(),b'old fixture')
        self.assertEqual(list(self.folder.glob('music_1_*')),[])
        self.b.download.side_effect=receive
        with patch.object(self.e,'media_info',return_value={'has_audio':False,'duration':0}):
            self.message(audio=audio)
        self.assertEqual(self.c,before)
        self.assertEqual(list(self.folder.glob('music_1_*')),[])
        with patch.object(self.e,'media_info',return_value={'has_audio':True,'duration':8.}):
            self.save.side_effect=OSError('controlled write error')
            self.message(audio=audio)
            self.assertEqual(self.c,before)
            self.assertEqual(list(self.folder.glob('music_1_*')),[])
            self.assertEqual(self.b.pending_opts[1][0],'from 4.125s')
            self.save.side_effect=None
            self.message(caption='from 1.125s',audio=audio)
        self.assertNotEqual(self.c['music'],str(old))
        self.assertEqual(self.c['music_name'],'new.wav')
        self.assertEqual(self.b.pending_opts[1][0],'from 1.125s')
        self.assertTrue(old.is_file())

    def test_stale_button_never_remakes_the_wrong_edit_or_other_chat(self):
        latest=self.folder/'latest.mp4'
        latest.touch()
        self.b.cfg.update(last={'1':dict(paths=[str(latest)],text='10s fast',output_id='new')},
                          outputs={key:dict(chat=chat,path=str(latest)) for key,chat in
                                   [('old',1),('new',1),('other',2)]})
        def tap(action,oid):
            self.b.on_button({'id':'cb','data':f'{action}:{oid}','from':{'id':1},'message':{'chat':{'id':1}}})
        for oid in ('old','other','missing'):
            tap('again',oid)
            self.assertTrue(self.b.jobs.empty())
        tap('del','other')
        self.assertTrue(latest.is_file())
        tap('again','new')
        job=self.b.jobs.get_nowait()
        self.assertEqual(job['paths'],[str(latest)])
        self.assertEqual(job['text'],'10s fast')

    def test_delivery_binds_only_current_saved_sources(self):
        import threading
        work=self.folder/'work';work.mkdir()
        out=self.folder/'edits';out.mkdir()
        inbox=self.folder/'input';inbox.mkdir()
        last=self.folder/'last';last.mkdir()
        source=inbox/'source.mp4';source.touch()
        self.b.cancel_flag=threading.Event()
        self.b.mark_running=Mock()
        self.b.outbox=Mock()
        self.b.outbox.contains_master.return_value=False
        self.b.send_preview=Mock(return_value=True)
        self.b.send=Mock(return_value=None)
        self.b.hq=None
        job=self.b.journal.add(dict(chat=1,text='10s',items=[dict(kind='local',path=str(source))],seed=8))
        def render(paths,opts,progress,wd,**kw):
            master=out/'master.mp4';master.write_bytes(b'fake master')
            preview=wd/'preview.mp4';preview.write_bytes(b'fake preview')
            return dict(path=str(master),preview=str(preview),title='test',hashtags=[],mode='montage',
                        duration=10,shots=4,music=False,sound=None,
                        competition=dict(winner=0,trials=1,metrics=dict(silent=True),job='trial'),degraded=True)
        with patch.multiple(self.e,WORK=work,OUT_DIR=out,INBOX=inbox,LAST=last,LIBRARY_DIR=self.folder/'library',AI_MODE='off'), \
                patch.object(self.e,'make_edit',side_effect=render),patch.object(self.e,'feedback_record'):
            self.b.run_job(job)
        self.b.send_preview.assert_called_once()
        record=self.b.cfg['last']['1']
        self.assertIn(record['output_id'],self.b.cfg['outputs'])
        self.assertEqual(record['job_id'],job['_queue_id'])
        oid=record['output_id']
        self.b.on_button({'id':'cb','data':f'again:{oid}','from':{'id':1},'message':{'chat':{'id':1}}})
        paths=self.b.jobs.get_nowait()['paths']
        self.assertEqual(len(paths),1)
        self.assertTrue(os.path.samefile(paths[0],source))

    def test_unsupported_upload_and_help(self):
        self.message(caption='Tupac',document={'file_name':'archive.zip'})
        self.assertTrue(self.b.jobs.empty())
        self.assertIn('Unsupported file type',self.b.send.call_args.args[1])
        self.message('/help')
        self.assertLessEqual(len(self.b.send.call_args.args[1]),4000)
        self.assertIn('no new song is downloaded or generated',self.b.send.call_args.args[1])
        self.assertIn('/versions',self.b.send.call_args.args[1])

    def test_explicit_original_request_bypasses_saved_upload_only_for_that_edit(self):
        import threading
        e = self.e
        work = self.folder/'work'; work.mkdir()
        inbox = self.folder/'input'; inbox.mkdir()
        source = inbox/'source.mp4'; source.write_bytes(b'placeholder video metadata')
        saved = self.folder/'saved.wav'; saved.write_bytes(b'placeholder recording metadata')
        self.c.update(music=str(saved), music_name='Saved track', ai=False)
        self.b.cancel_flag = threading.Event()
        self.b.mark_running = Mock()
        with patch.multiple(e, WORK=work, INBOX=inbox, OUT_DIR=self.folder/'out',
                            LAST=self.folder/'last', LIBRARY_DIR=self.folder/'library', AI_MODE='off'), \
             patch.object(e, 'make_edit', side_effect=e.UserError('controlled stop')) as render:
            for request in ('original 8s', 'nomusic 8s', 'ownsound 8s', 'no music 8s', 'without music 8s'):
                with self.subTest(request=request):
                    job = self.b.journal.add(dict(chat=1,text=request,
                        items=[dict(kind='local',path=str(source))],seed=8))
                    self.b.run_job(job)
                    self.assertTrue(render.call_args.args[1].get('original'))
                    self.assertIsNone(render.call_args.kwargs['music_path'])
                    self.assertNotIn('song', render.call_args.args[1])
                    self.assertTrue(os.path.samefile(self.c['music'], saved))
            job = self.b.journal.add(dict(chat=1,text='8s',
                items=[dict(kind='local',path=str(source))],seed=9))
            self.b.run_job(job)
            self.assertTrue(os.path.samefile(render.call_args.kwargs['music_path'], saved))
            job = self.b.journal.add(dict(chat=1,text='8s song: Artist - Explicit',
                items=[dict(kind='local',path=str(source))],seed=10))
            self.b.run_job(job)
            self.assertEqual(render.call_args.args[1]['song'], 'Artist - Explicit')
            self.assertIsNone(render.call_args.kwargs['music_path'])
        self.assertTrue(os.path.samefile(self.c['music'], saved))

    def test_original_brief_does_not_consume_pending_song_timestamp(self):
        import time
        pending = ('from 4.125s', time.time())
        self.b.pending_opts[1] = pending
        items = [dict(kind='local',path='fixture.mp4')]
        self.b.enqueue(1, items, 'original 8s')
        job = self.b.jobs.get_nowait()
        self.assertTrue(self.e.parse_opts(job['text']).get('original'))
        self.assertNotIn('song_at', self.e.parse_opts(job['text']))
        self.assertEqual(self.b.pending_opts.get(1), pending)
        self.b.enqueue(1, items, '8s')
        next_job = self.b.jobs.get_nowait()
        self.assertEqual(self.e.parse_opts(next_job['text'])['song_at'], 4.125)
        self.assertNotIn(1, self.b.pending_opts)

    def test_original_album_keeps_pending_music_for_next_eligible_edit(self):
        import time
        self.b.bot_key = '123'
        self.b.pending_opts[1] = ('song: Artist - Pending from 4.125s', time.time())
        pending = self.b.pending_opts[1]
        for update_id, caption in ((1,'nomusic 8s'),(2,'')):
            self.b.dispatch_update(dict(update_id=update_id,message={
                'chat':{'id':1,'type':'private'},'from':{'id':1,'is_bot':False},
                'media_group_id':'fixture-album','video':{'file_id':f'v{update_id}','file_name':f'{update_id}.mp4'},
                'caption':caption}))
        self.b.flush_albums(force=True)
        job = self.b.jobs.get_nowait()
        self.assertEqual(len(job['items']),2)
        self.assertTrue(self.e.parse_opts(job['text']).get('original'))
        self.assertNotIn('song', self.e.parse_opts(job['text']))
        self.assertNotIn('song_at', self.e.parse_opts(job['text']))
        self.assertEqual(self.b.pending_opts.get(1),pending)
        self.b.enqueue(1,[dict(kind='local',path='fixture.mp4')],'8s')
        opts = self.e.parse_opts(self.b.jobs.get_nowait()['text'])
        self.assertEqual((opts['song'],opts['song_at']),('Artist - Pending',4.125))
        self.assertNotIn(1,self.b.pending_opts)

    def test_no_music_intent_does_not_reinterpret_quoted_text_or_named_track(self):
        opts = self.e.parse_opts('8s no music')
        self.assertTrue(opts.get('original'))
        self.assertNotIn('topic',opts)
        name, rest = self.e.person_from_text('Driver edit without music 8s')
        self.assertEqual(name,'Driver')
        self.assertTrue(self.e.parse_opts(rest).get('original'))
        self.assertEqual(self.e.parse_opts('8s song: Artist - No Music')['song'],'Artist - No Music')
        opts=self.e.parse_opts('8s "no music"')
        self.assertEqual(opts['hook'],'no music')
        self.assertFalse(opts.get('original',False))

    def test_original_visual_template_does_not_load_its_soundtrack(self):
        import numpy as np
        e = self.e
        source = self.folder/'source.mp4'; source.write_bytes(b'placeholder video metadata')
        ref = self.folder/'ref.mp4'; ref.write_bytes(b'placeholder reference metadata')
        template=dict(source=str(ref),name='fixture',dur=8.)
        info=dict(has_video=True,has_audio=False,duration=15.,w=640,h=480,fps=30.)
        analysis=dict(dur=15.,words=[],sents=[],lang=None,motion=np.zeros(4))
        beats=np.arange(0.,8.,.5)
        metadata=dict(dur=8.,period=.5,bpm=120.,beats_abs=beats,strength_abs=np.full(len(beats),.6),
                      rms=np.full(16,-20.))
        for original in (True,False):
            with self.subTest(original=original), \
                 patch.multiple(e,AI_MODE='off',set_format=Mock(),media_info=Mock(return_value=dict(info)),
                    analyze=Mock(return_value=dict(analysis)),local_brief=Mock(return_value={}),
                    reference_style=Mock(return_value=None),subject_evidence=Mock(return_value=('other','fixture')),
                    make_style=Mock(return_value=dict(shot=.5,slowmo=False)),template_look=Mock(),
                    choose_edit_style=Mock(return_value='fixture'),
                    fetch_song=Mock(side_effect=AssertionError('unexpected named song')),
                    automatic_music=Mock(side_effect=AssertionError('unexpected automatic song'))), \
                 patch.dict(e.AI,{'ok':False}), patch.dict(e.AUDIO_EXTRAS), \
                 patch.object(e,'prepare_music',return_value=dict(metadata)) as prepare, \
                 patch.object(e,'plan_montage',side_effect=e.UserError('controlled planning stop')) as plan:
                with self.assertRaisesRegex(e.UserError,'controlled planning stop'):
                    e.render_candidate([str(source)],dict(original=original,template=dict(template),ai=False,
                        inspire=False,mode='montage',length=10),None,self.folder/'render')
                self.assertEqual(plan.call_args.args[2],8.)  # preserve visual template duration
                if original:
                    self.assertIsNone(plan.call_args.args[3])
                    prepare.assert_not_called()
                else:
                    self.assertIsNotNone(plan.call_args.args[3])
                    prepare.assert_called_once_with(str(ref),8.)
