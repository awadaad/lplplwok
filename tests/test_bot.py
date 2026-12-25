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

    def test_numeric_subject_identifiers_route_to_exact_local_collection_and_style(self):
        """Real authorized silent clips including decoys, actual job admission/routing."""
        import random
        import threading
        from pathlib import Path
        import cv2
        import numpy as np
        inbox=self.folder/'input';inbox.mkdir()
        self.c.update(ai=False,automusic=False,inspire=False,length=24)
        self.b.cancel_flag=threading.Event()
        self.b.edit=Mock()
        # Distinguishable procedural marker colors prove which local bytes
        # reached the rendering boundary, not just which name was displayed.
        subjects={'50 Cent':(20,25,240),'Cent':(240,25,20),
                  '21 Savage':(20,225,25),'Savage':(25,75,240),
                  'Porsche 911':(240,190,20),'Porsche':(45,30,220),
                  'Audi RS 6 Avant':(240,25,150),'Audi RS Avant':(50,240,200)}
        for name,color in subjects.items():
            path=inbox/(name+'.mp4')
            writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'mp4v'),15,(160,96))
            self.assertTrue(writer.isOpened())
            for k in range(30):
                frame=np.full((96,160,3),45,np.uint8)
                cv2.rectangle(frame,(15+k,25),(85+k,70),color,-1)
                writer.write(frame)
            writer.release()
        captures=[]
        def render(paths,opts,progress,wd,**kw):
            selected=Path(paths[0]);self.assertEqual(len(paths),1)
            self.assertFalse(self.e.media_info(selected)['has_audio'])
            cap=cv2.VideoCapture(str(selected))
            try:
                ok,frame=cap.read();self.assertTrue(ok)
                pixel=np.median(frame[35:60,30:60],axis=(0,1))
                self.assertLess(float(np.max(abs(pixel-np.asarray(subjects[selected.stem])))),8.)
            finally:cap.release()
            # Actual style chooser receives the admitted options independently.
            style=self.e.choose_edit_style(dict(opts),None,None,random.Random(1))
            captures.append((selected,dict(opts),kw.get('meta_title'),style))
            raise self.e.UserError('controlled stop before rendering')
        briefs=[('Maak een edit van 50 Cent 20s','50 Cent',20,None,None),
                ('Porsche 911','Porsche 911',24,None,None),
                ('Audi RS 6 Avant 12s','Audi RS 6 Avant',12,None,None),
                ('Maak een edit van 21 Savage sad edit 16s','21 Savage',16,'sad','cinematic'),
                ('21 Savage hard edit 16s','21 Savage',16,'hard','velocity'),
                ('50 Cent song: Fixture Title','50 Cent',24,None,None)]
        with patch.multiple(self.e,WORK=self.folder/'work',LAST=self.folder/'last',INBOX=inbox,
                            LIBRARY_DIR=self.folder/'library',OUT_DIR=self.folder/'out',AI_MODE='off'), \
             patch.object(self.e,'make_edit',side_effect=render), \
             patch.object(self.e,'gather_footage',side_effect=AssertionError('unexpected remote footage')) as remote:
            for brief,name,length,intent,style in briefs:
                with self.subTest(brief=brief):
                    self.message(brief)
                    job=self.b.jobs.get_nowait()
                    self.assertEqual(job['items'][0]['name'],name)
                    self.assertEqual(job['items'][0]['brief'],brief)
                    self.b.run_job(job)
                    path,opts,title,chosen=captures[-1]
                    self.assertTrue(path.samefile(inbox/(name+'.mp4')))
                    self.assertEqual((opts['topic'],title,opts['length'],opts.get('intent')),
                                     (name,name,length,intent))
                    if style:self.assertEqual(chosen,style)
            remote.assert_not_called()
        self.assertEqual(len(captures),len(briefs))
        self.assertEqual(captures[-1][1]['song'],'Fixture Title')
        self.assertTrue(captures[3][0].samefile(captures[4][0]))
        self.assertNotEqual(captures[3][3],captures[4][3])

    def test_bare_numeric_subject_versus_explicit_or_trailing_duration(self):
        for brief,subject,length,pace in (
                ('Tupac 30 fast','Tupac',30,'fast'),
                ('50 Cent 30 fast','50 Cent',30,'fast'),
                ('Porsche 911 15','Porsche 911',15,None),
                ('20s Tupac','Tupac',20,None),
                ('subject:"Audi RS 6" 12s','Audi RS 6',12,None),
                ('30 Tupac','30 Tupac',None,None),
                ('2Pac','2Pac',None,None)):
            with self.subTest(brief=brief):
                name,rest=self.e.person_from_text(brief)
                parsed=self.e.parse_opts(rest)
                self.assertEqual((name,parsed.get('length'),parsed.get('pace')),(subject,length,pace))
        self.assertEqual(self.e.parse_opts('30 fast'),{'length':30,'pace':'fast'})
        self.assertEqual(self.e.parse_opts('20s 30'),{'length':30})
        self.assertTrue(self.e.settings_only('30 song: Fixture Title'))
        opts=self.e.parse_opts('30 song: Fixture Title')
        self.assertEqual((opts['length'],opts['song']),(30,'Fixture Title'))
        name,rest=self.e.person_from_text('50 Cent sad edit 15s song: Artist 12 - Track 50 from 45s')
        opts=self.e.parse_opts(rest)
        self.assertEqual((name,opts['intent'],opts['length'],opts['song'],opts['song_at']),
                         ('50 Cent','sad',15,'Artist 12 - Track 50',45))

    def test_known_style_prefix_and_explicit_negation_route_exact_local_subject(self):
        """Real silent authorized source and decoy collections, actual Bot routing."""
        import random
        import threading
        from pathlib import Path
        import cv2
        import numpy as np
        inbox=self.folder/'input';inbox.mkdir()
        self.c.update(ai=False,automusic=False,inspire=False,length=24,captions=True)
        self.b.cancel_flag=threading.Event()
        self.b.edit=Mock()
        subjects={'Tupac':(20,25,240),'van Tupac':(240,25,20),'van Tupac zonder':(20,225,25),
                  'Tupac without':(25,75,240),'21 Savage':(240,190,20),'voor 21 Savage':(45,30,220),
                  '50 Cent':(240,25,150),'over 50 Cent':(50,240,200),'Van Gogh':(200,40,220),
                  'van Van Gogh':(40,200,220),'of Tupac':(230,110,40),
                  'Porsche 911':(60,40,220),'op Porsche 911':(40,170,70)}
        for name,color in subjects.items():
            path=inbox/(name+'.mp4')
            writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'mp4v'),15,(160,96))
            self.assertTrue(writer.isOpened())
            for k in range(30):
                frame=np.full((96,160,3),45,np.uint8)
                cv2.rectangle(frame,(15+k,25),(85+k,70),color,-1)
                writer.write(frame)
            writer.release()
        captures=[]
        def render(paths,opts,progress,wd,**kw):
            self.assertEqual(len(paths),1);selected=Path(paths[0])
            self.assertFalse(self.e.media_info(selected)['has_audio'])
            cap=cv2.VideoCapture(str(selected))
            try:
                ok,frame=cap.read();self.assertTrue(ok)
                pixel=np.median(frame[35:60,30:60],axis=(0,1))
                self.assertLess(float(np.max(abs(pixel-np.asarray(subjects[selected.stem])))),8.)
            finally:cap.release()
            style=self.e.choose_edit_style(dict(opts),None,None,random.Random(1))
            captures.append((selected,dict(opts),kw.get('meta_title'),style))
            raise self.e.UserError('controlled stop before rendering')
        briefs=[('Maak een dark cinematic edit van Tupac 15s no captions','Tupac',15,'cinematic',False,None,None,None),
                ('Maak een cinematic edit van Tupac zonder captions 15s','Tupac',15,'cinematic',False,None,None,None),
                ('Maak een cinematic edit van Tupac zonder aura 15s','Tupac',15,'cinematic',True,True,None,'aura'),
                ('Make a cinematic edit of Tupac without captions 15s','Tupac',15,'cinematic',False,None,None,None),
                ('Maak een hard edit voor 21 Savage 20s no flashes','21 Savage',20,'hard',True,None,True,None),
                ('Maak een sad edit over 50 Cent 12s no captions','50 Cent',12,'sad',False,None,None,None),
                ('Maak een cinematic edit van Van Gogh 15s','Van Gogh',15,'cinematic',True,None,None,None),
                ('Maak een cinematic edit Van Gogh 15s','Van Gogh',15,'cinematic',True,None,None,None),
                ('Make a no cinematic edit of Tupac 15s','Tupac',15,None,True,None,None,'cinematic'),
                ('Maak een smooth edit op Porsche 911 15s','Porsche 911',15,'smooth',True,None,None,None)]
        with patch.multiple(self.e,WORK=self.folder/'work',LAST=self.folder/'last',INBOX=inbox,
                            LIBRARY_DIR=self.folder/'library',OUT_DIR=self.folder/'out',AI_MODE='off'), \
             patch.object(self.e,'make_edit',side_effect=render), \
             patch.object(self.e,'gather_footage',side_effect=AssertionError('unexpected remote footage')) as remote:
            for brief,name,length,intent,captions,no_glow,no_flash,blocked in briefs:
                with self.subTest(brief=brief):
                    self.message(brief)
                    job=self.b.jobs.get_nowait()
                    self.assertEqual(job['items'][0]['name'],name)
                    self.assertEqual(job['items'][0]['brief'],brief)
                    self.b.run_job(job)
                    path,opts,title,chosen=captures[-1]
                    self.assertTrue(path.samefile(inbox/(name+'.mp4')))
                    self.assertEqual((opts['topic'],title,opts['length'],opts.get('intent'),opts['captions'],
                                      opts.get('no_glow'),opts.get('no_flash')),
                                     (name,name,length,intent,captions,no_glow,no_flash))
                    if no_glow:self.assertFalse(opts.get('aura_on'))
                    if no_flash:self.assertFalse(opts.get('flicker'))
                    if blocked:
                        self.assertIn(blocked,opts.get('excluded_presets',()))
                        self.assertNotEqual(chosen,blocked)
            remote.assert_not_called()
        self.assertEqual(len(captures),len(briefs))
        self.assertTrue(captures[6][0].samefile(captures[7][0]))  # name particle preserved
        self.assertEqual((captures[4][3],captures[5][3]),('velocity','cinematic'))

    def test_negation_synonyms_and_name_particles_are_not_speculative_nlp(self):
        for brief,subject in (
                ('Van Gogh edit','Van Gogh'),('cinematic edit Van Gogh 15s','Van Gogh'),
                ('Maak een cinematic edit Van Gogh 15s','Van Gogh'),
                ('Maak een cinematic edit van Van Gogh 15s','Van Gogh'),
                ('Maak een edit van Van Gogh 15s','Van Gogh'),
                ('Make edit of Of Monsters and Men 15s','Of Monsters and Men'),
                ('subject:"van Tupac" smooth edit','van Tupac'),
                ('Maak een no cinematic edit van Tupac 15s','Tupac')):
            with self.subTest(brief=brief):
                name,_=self.e.person_from_text(brief)
                self.assertEqual(name,subject)
        for word in ('no captions','without captions','without subs','zonder captions','zonder ondertitels'):
            name,rest=self.e.person_from_text('Maak een cinematic edit van Tupac 15s '+word)
            opts=self.e.parse_opts(rest)
            self.assertEqual(name,'Tupac')
            self.assertIs(opts['captions'],False)
            self.assertEqual(opts['length'],15)
        name,rest=self.e.person_from_text('Maak een smooth edit van Tupac zonder aura zonder flashes 15s')
        self.assertEqual(name,'Tupac')
        opts=self.e.parse_opts(rest)
        self.assertTrue(opts['no_glow']);self.assertTrue(opts['no_flash'])
        self.assertFalse(opts['aura_on']);self.assertFalse(opts['flicker'])
        # The existing downstream effect constraint consumes these parsed
        # explicit negatives. Do not invent a generalized no-effects switch.
        shot=dict(aura=True,flash=True,tin='flash',tout='dip',hits=[(.1,'exposure',2,'film'),(.2,'beat',1,None)])
        self.e.momentum.constrain_effects([shot],opts)
        self.assertFalse(shot['aura']);self.assertFalse(shot['flash'])
        self.assertEqual((shot['tin'],shot['tout']),('hard','hard'))
        self.assertEqual(shot['hits'],[(.2,'beat',1,None)])
        name,rest=self.e.person_from_text('Tupac cinematic edit 15s song: Artist - Without Captions')
        opts=self.e.parse_opts(rest)
        self.assertEqual(opts['song'],'Artist - Without Captions')
        self.assertNotIn('captions',opts)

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

    def test_queued_remake_keeps_admitted_settings_and_source_identity(self):
        import threading
        from studio.jobs import JobJournal
        original=self.folder/'original.mp4';original.touch()
        later=self.folder/'later.mp4';later.touch()
        self.c['ai']=False
        self.c['ref_style']={'shot':1.2,'palette':'warm'}
        self.b.cfg['last']={'1':dict(paths=[str(original)],text='cinematic edit',title='Original title',name='Original person')}
        self.b.cancel_flag=threading.Event()
        self.b.edit=Mock()
        self.message('/length 12')
        self.message('/pace slow')
        self.message('/song Fixture A from 0:02.500')
        self.message('/watermark first')
        self.message('/again')
        self.message('/length 45')
        self.message('/pace fast')
        self.message('/song Fixture B from 0:08.000')
        self.message('/watermark second')
        self.message('/style reset')
        self.b.cfg['last']['1']=dict(paths=[str(later)],text='later edit',title='Later title',name='Later person')
        job=JobJournal(self.folder/'jobs.sqlite3').pending()[0]
        with patch.multiple(self.e,WORK=self.folder/'work',LAST=self.folder/'last',
                            INBOX=self.folder,LIBRARY_DIR=self.folder,OUT_DIR=self.folder/'out'), \
             patch.object(self.e,'make_edit',side_effect=self.e.UserError('controlled stop')) as render:
            self.b.run_job(job)
        render.assert_called_once()
        opts=render.call_args.args[1]
        self.assertEqual(opts['length'],12)
        self.assertEqual(opts['pace'],'slow')
        self.assertEqual(opts['song'],'Fixture A')
        self.assertEqual(opts['song_at'],2.5)
        self.assertEqual(opts['watermark'],'first')
        self.assertEqual(opts['ref_style']['palette'],'warm')
        self.assertEqual(opts['name'],'Original person')
        self.assertEqual(render.call_args.kwargs['meta_title'],'Original title')
        self.assertTrue(original.samefile(render.call_args.args[0][0]))

    def test_saved_recording_is_bound_to_cache_key_and_bytes_not_new_defaults(self):
        import threading
        import hashlib
        local=self.folder/'local.mp4';local.touch()  # no actual media decoding
        old=self.folder/'music_1_0123456789abcdef.ogg';old.write_bytes(b'old marker')
        new=self.folder/'music_1_abcdef0123456789.ogg';new.write_bytes(b'new marker')
        self.b.cancel_flag=threading.Event()
        self.c.update(ai=False,music=str(old),secret='not for job storage',other_path='/unrelated/private/path')
        self.b.enqueue(1,[dict(kind='local',path=str(local))],'10s',seed=2)
        self.c['music']=str(new)
        job=self.b.journal.pending()[0]
        snap=job['settings_snapshot']
        self.assertEqual(snap['music_upload'],old.name)
        self.assertEqual(snap['music_upload_sha256'],hashlib.sha256(b'old marker').hexdigest())
        self.assertNotIn('secret',snap)
        self.assertNotIn('other_path',snap)
        self.assertNotIn(str(old),str(snap))
        with patch.multiple(self.e,WORK=self.folder/'work',LAST=self.folder/'last',
                            INBOX=self.folder,LIBRARY_DIR=self.folder,OUT_DIR=self.folder/'out'), \
             patch.object(self.e,'make_edit',side_effect=self.e.UserError('controlled stop')) as render:
            self.b.run_job(job)
            render.assert_called_once()
            self.assertTrue(old.samefile(render.call_args.kwargs['music_path']))
            render.reset_mock()
            old.write_bytes(b'changed marker')
            self.b.run_job(job)
            render.assert_not_called()
            self.assertIn('unavailable or changed',str(self.b.send.call_args_list))
            old.unlink()
            self.c['music']=str(old)
            self.b.enqueue(1,[dict(kind='local',path=str(local))],'10s song: Explicit Fixture',seed=3)
            explicit=self.b.journal.pending()[-1]
            self.b.run_job(explicit)
            render.assert_called_once()
            self.assertIsNone(render.call_args.kwargs['music_path'])
            self.assertEqual(render.call_args.args[1]['song'],'Explicit Fixture')

    def test_preview_remake_origin_context_remains_bound(self):
        source=self.folder/'source.mp4';source.touch()
        self.b.cfg.update(last={'1':dict(paths=[str(source)],text='10s fast',output_id='bound',
                                        title='Origin',name='Original subject')},
                          outputs={'bound':dict(chat=1,path=str(source))})
        self.b.on_button({'id':'cb','data':'again:bound','from':{'id':1},'message':{'chat':{'id':1}}})
        self.assertEqual(self.b.jobs.qsize(),1)
        self.b.cfg['last']['1']['name']='Different subject'
        self.b.cfg['last']['1']['title']='Different title'
        job=self.b.journal.pending()[0]
        self.assertEqual(job['remake_context'],{'title':'Origin','name':'Original subject'})
        self.assertTrue(source.samefile(job['paths'][0]))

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

    def test_expired_subject_acquisition_skips_optional_remote_broll_and_keeps_status(self):
        import hashlib,subprocess,threading
        from pathlib import Path
        from contextlib import ExitStack
        e=self.e;clock=[0.];observed=[]
        self.b.cancel_flag=threading.Event();self.b.edit=Mock(return_value=True)
        inbox=self.folder/'input';inbox.mkdir()
        e.CANCEL.clear();self.addCleanup(e.CANCEL.clear)
        self.c['ai']=False
        self.message('Ava Star');job=self.b.jobs.get_nowait();self.b.current=job
        terminal='Acquisition verified coverage incomplete/unavailable; retaining candidates · 0.0/60.0s verified (0/3 source IDs), 1 candidate clips. Stop: acquisition time safety ceiling.'
        def gather(name,dest,progress,**kw):
            clock[0]=11.
            path=Path(dest)/'verified.mp4'
            subprocess.run([e.FFMPEG,'-v','error','-y','-f','lavfi','-i','testsrc2=size=128x72:rate=15',
                            '-t','8','-an','-c:v','libx264','-pix_fmt','yuv420p',str(path)],
                           check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=20)
            self.assertEqual(kw['deadline'],10.)
            kw['outcome']['coverage_summary']=terminal
            progress(terminal,stage=True)
            return [(str(path),dict(vid='fixture',video_only_verified=True,sha256=hashlib.sha256(path.read_bytes()).hexdigest()))]
        def render(paths,opts,progress,wd,**kw):
            self.assertEqual(len(paths),1);self.assertFalse(e.media_info(paths[0])['has_audio'])
            progress('Rendering next stage',stage=True)
            self.assertEqual(self.b.acquisition_note({'chat':1}),'')  # different job, same owner
            self.message('/status');observed.append(self.b.send.call_args.args[1])
            raise e.UserError('controlled stop before rendering')
        with ExitStack() as stack:
            stack.enter_context(patch.multiple(e,WORK=self.folder/'work',LAST=self.folder/'last',INBOX=inbox,
                                              LIBRARY_DIR=self.folder/'library',OUT_DIR=self.folder/'out',
                                              RUNNING_JOB=self.folder/'running.json',AI_MODE='off'))
            stack.enter_context(patch.object(e.time,'monotonic',side_effect=lambda:clock[0]))
            stack.enter_context(patch.object(e.acquisition,'SOFT_DEADLINE_S',10.))
            stack.enter_context(patch.object(e,'library_load',return_value=[]))
            stack.enter_context(patch.object(e,'gather_footage',side_effect=gather))
            stack.enter_context(patch.object(e,'make_edit',side_effect=render))
            stack.enter_context(patch.dict(e.YT_BLOCK,bot=False,login=False))
            search=stack.enter_context(patch.object(e,'_search',return_value=[]))
            self.b.run_job(job)
            search_count=search.call_count
        self.assertIn('Rendering next stage',observed[0])
        self.assertEqual((search_count,terminal in observed[0]),(0,True),
                         'actual Bot optional queries after ceiling / terminal coverage visible from /status')
        self.assertEqual(self.b.acquisition_note(job),'')  # completion/cancellation does not retain previous job's state

    def test_nonexpired_subject_handoff_reuses_deadline_and_retains_milestone_on_completion(self):
        import threading
        from pathlib import Path
        from contextlib import ExitStack
        e=self.e;clock=[0.];inbox=self.folder/'input';inbox.mkdir();out=self.folder/'out';out.mkdir()
        self.b.cancel_flag=threading.Event();self.b.edit=Mock(return_value=True);self.b.hq=None
        self.b.outbox=Mock();self.b.outbox.contains_master.return_value=False
        self.b.send_preview=Mock(return_value=True);self.c['ai']=False
        self.message('Ava Star');job=self.b.jobs.get_nowait();self.b.current=job
        terminal='Acquisition verified coverage target reached · 12.0/12.0s verified (2/2 source IDs), 3 candidate clips. Stop: verified usable coverage target reached.'
        # The renderer and acquired-input evidence are mocked here; this is
        # only a control for actual Bot completion/status routing, not render QC.
        def gather(name,dest,progress,**kw):
            self.assertEqual(kw['deadline'],10.);clock[0]=5.
            kw['outcome']['coverage_summary']=terminal;progress(terminal,stage=True)
            path=Path(dest)/'fixture.mp4';path.write_bytes(b'local synthetic source marker')
            return [(str(path),dict(vid='fixture',title='fixture'))]
        def render(paths,opts,progress,wd,**kw):
            progress('Rendering next stage',stage=True)
            master=out/'master.mp4';master.write_bytes(b'mocked output marker');preview=wd/'preview.mp4';preview.write_bytes(b'mocked preview marker')
            return dict(path=str(master),preview=str(preview),title='fixture',hashtags=[],mode='montage',duration=10,shots=4,
                        music=False,competition=dict(winner=0,trials=1,metrics=dict(silent=True),job='trial'),degraded=False)
        with ExitStack() as stack:
            stack.enter_context(patch.multiple(e,WORK=self.folder/'work',LAST=self.folder/'last',INBOX=inbox,
                                              LIBRARY_DIR=self.folder/'library',OUT_DIR=out,
                                              RUNNING_JOB=self.folder/'running.json',AI_MODE='off'))
            stack.enter_context(patch.object(e.time,'monotonic',side_effect=lambda:clock[0]))
            stack.enter_context(patch.object(e.acquisition,'SOFT_DEADLINE_S',10.))
            stack.enter_context(patch.object(e,'library_load',return_value=[]))
            stack.enter_context(patch.object(e,'gather_footage',side_effect=gather))
            broll=stack.enter_context(patch.object(e,'gather_broll',return_value=[]))
            stack.enter_context(patch.object(e,'make_edit',side_effect=render))
            stack.enter_context(patch.object(e,'feedback_record'))
            stack.enter_context(patch.dict(e.YT_BLOCK,bot=False,login=False))
            self.b.run_job(job)
        broll.assert_called_once();self.assertEqual(broll.call_args.kwargs['deadline'],10.)
        self.b.send_preview.assert_called_once()
        self.assertNotIn(terminal,self.b.send_preview.call_args.args[2])
        delivered=[call.args[1] for call in self.b.send.call_args_list if 'How good is this edit?' in call.args[1]]
        self.assertEqual(len(delivered),1);self.assertIn(terminal,delivered[0])
        self.assertEqual(self.b.acquisition_note(job),'')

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
            result=dict(path=str(master),preview=str(preview),title='test',hashtags=[],mode='montage',
                        duration=10,shots=4,music=False,sound=None,ai='qwen3-vl:8b',
                        story=dict(status='fallback: no valid grounded model treatment'),story_alignment=None,
                        competition=dict(winner=0,trials=2,metrics=dict(silent=True),job='trial',
                            visual_review_evidence='no_validated_pairwise_votes'),degraded=True)
            result["creative_evidence"]=self.e.creative_status.capture(result,model_requested=True,model_ready=True,
                model_paused=True,story_expected=True)
            return result
        with patch.multiple(self.e,WORK=work,OUT_DIR=out,INBOX=inbox,LAST=last,LIBRARY_DIR=self.folder/'library',AI_MODE='off'), \
                patch.object(self.e,'make_edit',side_effect=render),patch.object(self.e,'feedback_record'):
            self.b.run_job(job)
        self.b.send_preview.assert_called_once()
        caption=self.b.send_preview.call_args.args[2]
        self.assertIn("Creative direction fallback: local model paused after failed requests",caption)
        self.assertIn("No validated visual comparison; selected by technical QC.",caption)
        self.assertIn("Local model configured: qwen3-vl:8b",caption)
        self.assertNotIn("Local AI (qwen3-vl:8b) helped",caption)
        self.assertIn("Degraded: selected soundtrack missing or unverified",caption)
        record=self.b.cfg['last']['1']
        self.assertIn(record['output_id'],self.b.cfg['outputs'])
        self.assertEqual(record['job_id'],job['_queue_id'])
        oid=record['output_id']
        self.b.on_button({'id':'cb','data':f'again:{oid}','from':{'id':1},'message':{'chat':{'id':1}}})
        paths=self.b.jobs.get_nowait()['paths']
        self.assertEqual(len(paths),1)
        self.assertTrue(os.path.samefile(paths[0],source))

    def test_command_help_and_menu_cover_supported_canonical_commands(self):
        import ast, inspect, re, textwrap
        node=ast.parse(textwrap.dedent(inspect.getsource(self.e.Bot.command)))
        supported=set()
        for n in ast.walk(node):
            if isinstance(n,ast.Compare) and isinstance(n.left,ast.Name) and n.left.id=='cmd':
                for operand in n.comparators:
                    values=operand.elts if isinstance(operand,(ast.Tuple,ast.List)) else [operand]
                    supported.update(x.value.removeprefix('/') for x in values if isinstance(x,ast.Constant)
                                     and isinstance(x.value,str) and x.value.startswith('/'))
        menu=dict(self.e.TELEGRAM_COMMANDS)
        aliases_or_managed_disabled={'start','edit','make','inspire','restart','shutdown'}
        self.assertEqual(supported,set(menu)|aliases_or_managed_disabled)
        self.assertEqual(len(menu),len(self.e.TELEGRAM_COMMANDS))
        self.assertTrue(all(re.fullmatch(r'[a-z0-9_]{1,32}',k) and 1<=len(v)<=256 for k,v in menu.items()))
        for command in supported|{'versions','pin','latest','rollback'}:
            self.assertRegex(self.e.HELP,rf'/{command}(?![a-z_])')
        self.assertLessEqual(len(self.e.HELP),4000)

    def test_direct_command_suffix_and_extra_arguments_are_fail_closed(self):
        self.b.command_username='editorai_test_bot'
        self.c.update(song='authorized title',music_name='saved upload')
        self.b.pending_opts[1]=('from 2s',0)
        with patch.object(self.b,'learn_links') as learn,patch.object(self.b,'exit_with') as exit_:
            for text in ('/nomusic@DifferentBot',' /nomusic@bad!','/nomusic unexpected',
                         '/shutdown unexpected','/restart unexpected','/learn unknown-argument','/learnrefs unexpected'):
                self.message(text)
                self.assertEqual(self.c['song'],'authorized title')
            self.save.assert_not_called();learn.assert_not_called();exit_.assert_not_called()
            self.message('/nomusic@EditorAI_test_bot')
            self.assertNotIn('song',self.c);self.assertNotIn('music_name',self.c)
            self.assertNotIn(1,self.b.pending_opts);self.save.assert_called_once()

    def test_menu_rate_limit_is_not_a_fatal_or_sleeping_startup_operation(self):
        import threading
        bot=self.b
        bot.api='https://invalid.example.invalid';bot._http_local=threading.local();bot.rq=Mock()
        bot.rq.post.return_value.json.return_value={'ok':False,'error_code':429,'parameters':{'retry_after':500}}
        with patch.object(self.e.time,'sleep') as sleep:
            self.assertIsNone(self.e.Bot.call(bot,'setMyCommands',commands=[],timeout=5))
        sleep.assert_not_called();bot.rq.post.assert_called_once()
        self.assertFalse(hasattr(bot,'next_edit'))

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

    def test_original_single_source_keeps_sound_on_picture_clock(self):
        # Loud source sound is not permission to promote it to a soundtrack.
        # The source classification and detector output are metadata only.
        import numpy as np
        import random
        import subprocess
        from unittest.mock import call
        e = self.e
        source=self.folder/'source.mp4'; picture_only=self.folder/'picture.mp4'
        # Actual source has only a silent audio stream; the production
        # branch receives scripted classification/loudness metadata.
        subprocess.run([e.FFMPEG,'-v','error','-nostdin',
            '-f','lavfi','-i','testsrc2=size=96x54:rate=30',
            '-f','lavfi','-i','anullsrc=r=48000:cl=stereo','-t','15',
            '-c:v','libx264','-threads','1','-c:a','aac',str(source)],check=True)
        subprocess.run([e.FFMPEG,'-v','error','-nostdin','-i',str(source),
            '-an','-c:v','copy',str(picture_only)],check=True)
        sourceinfo=e.media_info(str(source)); pictureinfo=e.media_info(str(picture_only))
        self.assertTrue(sourceinfo['has_audio'])
        self.assertFalse(pictureinfo['has_audio'])
        beats=np.arange(0.,8.,.5)
        metadata=dict(L=8.,dur=15.,period=.5,bpm=120.,start=4.,drop=None,
                      beats=beats,strength=np.full(len(beats),.01),
                      rms=np.full(30,-16.),acc=dict(events=[]),path=str(source))
        analysis=dict(dur=15.,words=[],sents=[],lang=None,motion=np.zeros(4),loud=-16.)
        scenarios=[
            ('crowd','8s no music',True), ('ambience','8s original',True),
            ('music','8s ownsound',True), ('silence','8s no music',False),
            ('silence','8s original',True), ('music','8s no music use clip music',True),
            ('music','8s use clip music',True),
        ]
        for kind,request,audible in scenarios:
            with self.subTest(kind=kind,request=request):
                path=source if audible else picture_only
                info=dict(sourceinfo if audible else pictureinfo,
                          audio_kind=dict(kind=kind,parts={kind:1.}))
                opts=dict(e.parse_opts(request),ai=False,inspire=False,mode='montage',pace='normal')
                observed={}
                def plan_stop(ans,style,length,music,rng,dialogue):
                    twin=random.Random()
                    twin.setstate(rng.getstate())
                    observed.update(music=music,
                        actual=e.montage_cuts(length,style,music,rng)[0],
                        untimed=e.montage_cuts(length,style,None,twin)[0])
                    raise e.UserError('controlled planning stop')
                with patch.multiple(e,AI_MODE='off',set_format=Mock(),media_info=Mock(return_value=dict(info)),
                        analyze=Mock(return_value=dict(analysis,loud=-100. if kind=='silence' else -16.)),
                        transcribe=Mock(return_value=([],[],None)),local_brief=Mock(return_value={}),reference_style=Mock(return_value=None),
                        subject_evidence=Mock(return_value=('other','fixture')),
                        make_style=Mock(return_value=dict(shot=1.1,slowmo=False)),
                        choose_edit_style=Mock(return_value='fixture'),
                        load_ref_db=Mock(return_value=Mock(ok=False)),
                        fetch_song=Mock(side_effect=AssertionError('unexpected named song')),
                        automatic_music=Mock(side_effect=AssertionError('unexpected automatic song'))), \
                     patch.dict(e.AI,{'ok':False}), patch.dict(e.AUDIO_EXTRAS), \
                     patch.object(e,'prepare_music',return_value=dict(metadata)) as prepare, \
                     patch.object(e,'choose_music',return_value=(dict(metadata),dict(
                         path=str(source),source='music in your video',title='fixture'),[])) as choose, \
                     patch.object(e,'plan_montage',side_effect=plan_stop):
                    with self.assertRaisesRegex(e.UserError,'controlled planning stop'):
                        e.render_candidate([str(path)],opts,None,self.folder/'render',seed=7)
                    if opts.get('original'):
                        self.assertTrue(observed['music'] is None,
                            f"Original sound promoted to soundtrack; cuts {observed['actual']} vs unmetered {observed['untimed']}")
                        self.assertEqual(observed['actual'],observed['untimed'])
                        choose.assert_not_called()
                        # Read precisely the two selected source windows
                        # with the real local decoder, never a separate
                        # continuous soundtrack [4,12]. Actual PCM is zero.
                        timeline=[dict(src=0,s=9.,span=1.,dur=1.,t0=0.),
                                  dict(src=0,s=2.,span=.8,dur=.8,t0=1.)]
                        with patch.object(e,'load_audio',wraps=e.load_audio) as decode:
                            mix=e.build_audio(timeline,[str(path)],[info],None,'montage',1.8,
                                              np.random.default_rng(7))
                        if audible:
                            self.assertEqual(decode.call_args_list,[
                                call(str(path),e.SR,2,9.,1.+.02),call(str(path),e.SR,2,2.,.8+.02)])
                        else:
                            decode.assert_not_called()
                        self.assertEqual(mix.shape,(round(1.8*e.SR),2))
                        self.assertFalse(np.any(mix))
                    else:
                        choose.assert_called_once()
                        self.assertTrue(observed['music']['from_source'])
                        self.assertNotEqual(observed['actual'],observed['untimed'])
                    prepare.assert_not_called()

    def test_source_only_precedence_preserves_admission_snapshot_and_saved_upload(self):
        import hashlib,threading,time
        e=self.e
        work=self.folder/'snapshot-work';work.mkdir()
        inbox=self.folder/'snapshot-input';inbox.mkdir()
        source=inbox/'source.mp4';source.write_bytes(b'placeholder source metadata')
        first=self.folder/'music_1_0123456789abcdef.wav';first.write_bytes(b'first fixture metadata')
        second=self.folder/'music_1_1111111111111111.wav';second.write_bytes(b'second fixture metadata')
        self.c.update(music=str(first),music_name='first',ai=False)
        self.b.cancel_flag=threading.Event()
        self.b.mark_running=Mock()
        pending=('from 4.125s',time.time())
        self.b.pending_opts[1]=pending
        items=[dict(kind='local',path=str(source))]
        # Admit a source-only edit, then an ordinary soundtrack edit; the
        # one-off timestamp must apply only to the latter. Both snapshots
        # remain tied to the original managed upload, not the next setting.
        self.b.enqueue(1,items,'no music 8s',seed=111)
        original=self.b.jobs.get_nowait()
        self.assertEqual(self.b.pending_opts.get(1),pending)
        self.assertNotIn('song_at',e.parse_opts(original['text']))
        self.b.enqueue(1,items,'8s',seed=112)
        musical=self.b.jobs.get_nowait()
        self.assertNotIn(1,self.b.pending_opts)
        self.assertEqual(e.parse_opts(musical['text'])['song_at'],4.125)
        for job in (original,musical):
            snapshot=job['settings_snapshot']
            self.assertEqual(snapshot['music_upload'],first.name)
            self.assertEqual(snapshot['music_upload_sha256'],hashlib.sha256(first.read_bytes()).hexdigest())
        self.c.update(music=str(second),music_name='second')
        with patch.multiple(e,WORK=work,INBOX=inbox,OUT_DIR=self.folder/'snapshot-out',
                           LAST=self.folder/'snapshot-last',LIBRARY_DIR=self.folder/'snapshot-library',AI_MODE='off'), \
             patch.object(e,'make_edit',side_effect=e.UserError('controlled stop')) as render:
            self.b.run_job(original)
            self.assertTrue(render.call_args.args[1]['original'])
            self.assertIsNone(render.call_args.kwargs['music_path'])
            self.b.run_job(musical)
            self.assertTrue(os.path.samefile(render.call_args.kwargs['music_path'],first))
            self.assertEqual(render.call_args.args[1]['song_at'],4.125)
            self.b.enqueue(1,items,'8s',seed=113)
            self.b.run_job(self.b.jobs.get_nowait())
            self.assertTrue(os.path.samefile(render.call_args.kwargs['music_path'],second))
        self.assertTrue(os.path.samefile(self.c['music'],second))


class LiteralBriefExclusionControls(unittest.TestCase):
    def test_existing_explicit_negative_switches_survive_subject_routing(self):
        import editor_ai as e
        cases=(
            ("make an edit of Tupac, no dialogue and no 3d 20s",("quotes","fx3d_on")),
            ("make an edit of Tupac no eyes eyes 20s",("eyes_on",)),
            ("make an edit of Tupac quotes do not use dialogue 20s",("quotes",)),
            ("Maak een edit van Tupac zonder dialoog en geen 3d zonder eyes 20s",("quotes","fx3d_on","eyes_on")),
            ("Tupac 20s noquotes quotes no3d 3d noeyes eyes",("quotes","fx3d_on","eyes_on")),
            ("Tupac 20s eyes off 3d false dialogue off",("quotes","fx3d_on","eyes_on")),
        )
        for text,keys in cases:
            with self.subTest(text=text):
                subject,rest=e.person_from_text(text)
                self.assertEqual(subject,"Tupac")
                opts=e.parse_opts(rest)
                self.assertEqual(opts["length"],20)
                self.assertNotIn("topic",opts)
                self.assertTrue(all(opts.get(key) is False for key in keys),opts)
        opts=e.parse_opts("20s quotes 3d eyes")
        self.assertTrue(all(opts.get(k) is True for k in ("quotes","fx3d_on","eyes_on")))

    def test_literal_subject_song_hook_and_only_unquoted_actual_time(self):
        import editor_ai as e
        exact=e.parse_opts('subject:"Keep Chronological Order" 20s song: "From 1:05.125" from 2:05.100')
        self.assertEqual(exact,dict(topic="Keep Chronological Order",length=20,song="From 1:05.125",song_from="time",song_at=125.1))
        self.assertEqual(e.person_from_text('subject:"Audi RS 6" 12s'),("Audi RS 6","12s"))
        for title in ("Artist - No Eyes","No Lyrics","The Drop","Keep Chronological Order","From 1:60"):
            with self.subTest(title=title):
                opts=e.parse_opts('12s song: "'+title+'"')
                self.assertEqual(opts,dict(length=12,song=title))
                self.assertIsNone(e.song_at('12s song: "'+title+'"')[0])
        opts=e.parse_opts('12s music: "The Drop" no dialogue and no 3d')
        self.assertEqual(opts,dict(length=12,song="The Drop",quotes=False,fx3d_on=False))
        self.assertTrue(e.settings_only('12s music: "The Drop" no dialogue'))
        self.assertFalse(e.settings_only('subject:"No Eyes" song: "The Drop"'))
        self.assertEqual(e.parse_opts('12s "song: No Eyes" no 3d'),
                         dict(length=12,hook="song: No Eyes",fx3d_on=False))
        self.assertEqual(e.parse_opts('12s "no lyrics"'),dict(length=12,hook="no lyrics"))
        self.assertEqual(e.parse_opts('12s song "The Drop"'),dict(length=12,song="The Drop"))
        self.assertEqual(e.parse_opts('12s song: Artist - No SFX'),dict(length=12,song="Artist - No SFX"))
        self.assertEqual(e.parse_opts('12s song: Artist - Track no eyes'),dict(length=12,song="Artist - Track",eyes_on=False))
        for bad in ("from 1:60","from 1:02.1039","from -3s","from 1s from 2s"):
            with self.assertRaises(e.UserError):
                e.song_at(bad)
        self.assertEqual(e.person_from_text("Porsche 911 15"),("Porsche 911","15"))

    def test_literal_recording_survives_pending_timing_and_song_command(self):
        import editor_ai as e
        from unittest.mock import Mock,patch
        bot=e.Bot.__new__(e.Bot)
        bot.cfg={}
        bot.pending_opts={}
        bot.command_addressed_here=lambda _:True
        bot.send=Mock()
        chat={}
        with patch.object(e,"save_cfg"):
            bot.command(1,chat,'/song "From 1:05.125" from 2:05.100')
        self.assertEqual((chat["song"],chat["song_at"]),("From 1:05.125",125.1))
        bot.pending_opts={1:('song: "The Drop" from 4.125s',e.time.time())}
        bot.snapshot_settings=lambda _:{"ai":False}
        job=bot.build_job(1,[{"kind":"local","path":"fixture.mp4"}],"12s from 1.005s",seed=2)
        parsed=e.parse_opts(job["text"])
        self.assertEqual((parsed["song"],parsed["song_at"],parsed["length"]),("The Drop",1.005,12))

    def test_final_effect_constraint_preserves_unrelated_effect_and_clock(self):
        from studio import momentum
        shots=[dict(src=0,s=1.,dur=2.,eyes=True,fx3d="eyes",aura=True),
               dict(src=1,s=2.,dur=1.,eyes=True,fx3d="split",aura=True)]
        baseline=[dict(s) for s in shots]
        momentum.constrain_effects(shots,dict(no_eyes=True))
        self.assertEqual([x.get("eyes") for x in shots],[False,False])
        self.assertEqual([x["fx3d"] for x in shots],[False,"split"])
        momentum.constrain_effects(shots,dict(no_fx3d=True))
        self.assertEqual([x["fx3d"] for x in shots],[False,False])
        for before,after in zip(baseline,shots):
            self.assertEqual({k:before[k] for k in ("src","s","dur","aura")},
                             {k:after[k] for k in ("src","s","dur","aura")})
        momentum.constrain_effects(baseline,{})
        self.assertEqual([x["fx3d"] for x in baseline],["eyes","split"])
