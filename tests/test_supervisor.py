"""Simulated Telegram transport, disposable data, and a real blocking worker queue."""
import io
import json
import os
import subprocess
import sys
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch, Mock

import engine_bridge
import updater as u
from test_updater import Source


def message(i,text,uid=7,kind='private',**extra):
    msg={'from':{'id':uid,'is_bot':False},'chat':{'id':uid,'type':kind},'text':text}
    return {'update_id':i,'message':dict(msg,**extra)}


class StopPoll(Exception):
    pass


class FakeTelegram:
    bot=12345
    token='dummy'

    def __init__(self):
        self.sent=[]
        self.inbox=[]

    def send(self,owner,text):
        self.sent.append((owner,text))

    def call(self,method):
        assert method=='getMe'
        return {'id':self.bot,'username':'EditorAI_test_bot'}

    def poll(self,offset):
        if not self.inbox:
            raise StopPoll
        return [self.inbox.pop(0)]


class Supervisor(unittest.TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root=self.home/'EditorAI-versions'
        self.root.mkdir()
        self.data=self.home/'EditorAI'
        self.data.mkdir()
        self.enterContext(patch.dict(os.environ,EDITOR_DATA=str(self.data),TELEGRAM_BOT_TOKEN=''))
        self.source=Source()
        self.source.add('9.27-dev')
        self.source.add('9.28-dev')
        self.api=FakeTelegram()
        self.info=dict(data=str(self.data),owner=7,offset=1,bot=self.api.bot)
        self.bot=u.Control(self.root,self.data,self.source,self.api,self.info)
        self.engine=self.enterContext(patch.object(u,'Engine'))
        self.engine.return_value.close.return_value=0
        def install(slot):
            p=u.python(slot)
            p.parent.mkdir(parents=True)
            p.touch()
        self.enterContext(patch.object(u,'provision',side_effect=install))
        self.health=self.enterContext(patch.object(u,'health'))
        self.enterContext(patch.object(u,'Telegram',return_value=self.api))

    def state(self):
        return json.loads((self.root/'selection.json').read_text())

    def code(self,i):
        self.bot.dispatch(message(i,'/versions'))
        return self.bot.challenge[0]

    def test_setup_separate_from_default_and_local_commands(self):
        with patch('builtins.input',side_effect=AssertionError),patch('getpass.getpass',side_effect=AssertionError):
            for args in ([],['menu'],['pin','9.27-dev'],['rollback'],['auto'],['latest']):
                self.assertEqual(u.main(args,self.source,self.home),1)
        self.engine.assert_not_called()
        self.assertFalse((self.root/'selection.json').exists())
        self.api.inbox=[message(1,'/start code',8,'group'),message(2,'/start code')]
        with patch.object(u.secrets,'token_hex',return_value='code'),patch.object(u,'protect',return_value=b''):
            with patch.dict(os.environ,TELEGRAM_BOT_TOKEN='dummy'):
                self.assertEqual(u.main(['setup'],self.source,self.home),0)
            self.assertNotIn('dummy',(self.root/'telegram.json').read_text())
            self.assertEqual(json.loads((self.root/'telegram.json').read_text())['owner'],7)
            with self.assertRaises(StopPoll):
                u.main([],self.source,self.home)
            self.assertEqual(self.state()['active'],'9.28-dev')
            self.source.add('9.29-dev')
            with self.assertRaises(StopPoll):
                u.main([],self.source,self.home)
            self.assertEqual(self.state()['active'],'9.29-dev')

    def test_ordinary_update_is_acknowledged_only_after_worker_handoff(self):
        self.bot.switch('run')
        self.engine.return_value.exchange.reset_mock()
        self.engine.return_value.exchange.side_effect=[u.Failure("worker unavailable"), None]
        with self.assertRaises(u.Failure):
            self.bot.dispatch(message(2, 'Mara edit'))
        self.assertEqual(self.info['offset'], 1)
        self.bot.dispatch(message(2, 'Mara edit'))
        self.assertEqual(self.info['offset'], 3)
        self.assertEqual(json.loads((self.root/'telegram.json').read_text())['offset'], 3)
        self.assertEqual(self.engine.return_value.exchange.call_count, 2)

    def test_lost_worker_ack_replays_without_duplicate_job(self):
        import queue
        import editor_ai as editor
        from studio.jobs import JobJournal
        self.bot.switch('run')
        self.engine.return_value.exchange.reset_mock()
        journal = JobJournal(self.home/'jobs.sqlite3')
        def editor_bot():
            bot = editor.Bot.__new__(editor.Bot)
            bot.bot_key = str(self.api.bot)
            bot._incoming_event = None
            bot.cfg = {'chats': {}}
            bot.current = None
            bot.pending_opts = {}
            bot.jobs = queue.Queue()
            bot.journal = journal
            bot.is_allowed = lambda *args: True
            bot.send = Mock()
            return bot
        first = editor_bot()
        second = editor_bot()
        attempts = []
        def exchange(request):
            target = first if not attempts else second
            target.dispatch_update(request['updates'][0])
            attempts.append(True)
            if len(attempts) == 1:
                raise u.Failure('lost worker acknowledgement')
        self.engine.return_value.exchange.side_effect = exchange
        update = message(2, 'Mara edit')
        with self.assertRaises(u.Failure):
            self.bot.dispatch(update)
        self.assertEqual(self.info['offset'], 1)
        second.restore_jobs()
        self.bot.dispatch(update)
        self.assertEqual(self.info['offset'], 3)
        self.assertEqual(second.jobs.qsize(), 1)
        self.assertEqual(len(journal.pending()), 1)
        self.assertEqual(second.jobs.get_nowait()['items'][0]['name'], 'Mara')

    def test_private_owner_only_no_replays(self):
        self.bot.switch('run')
        code=self.code(1)
        cmd='/pin 9.27-dev '+code
        for update in (message(2,cmd,8),message(3,cmd,7,'group'),message(4,cmd,forward_origin={}),
                       message(5,cmd,document={}),message(6,'/pin https://bad '+code),
                       message(7,'/pin builds/9.27-dev '+code),
                       {'update_id':8,'callback_query':{'data':cmd}}):
            self.bot.dispatch(update)
        self.assertEqual(self.state()['selected'],'auto')
        self.bot.dispatch(message(9,cmd))
        self.assertEqual(self.state()['selected'],'9.27-dev')
        self.bot.dispatch(message(10,'/rollback '+code))
        self.assertEqual(self.state()['active'],'9.27-dev')
        code=self.code(11)
        self.bot.dispatch(message(11,'/rollback '+code))
        self.assertEqual(self.state()['active'],'9.27-dev')
        self.bot.dispatch(message(12,'/rollback '+code))
        self.assertEqual(self.state()['selected'],'9.28-dev')
        self.bot.dispatch(message(13,'/rollback '+code))
        self.assertEqual(self.state()['selected'],'9.28-dev')
        self.assertTrue(all(x[0]==7 for x in self.api.sent))

    def test_pin_migration_offline_and_latest(self):
        with u.locked(self.root):
            u.manage('pin','9.27-dev',self.source,self.root,self.data)
        with patch.object(self.source,'releases',side_effect=AssertionError):
            self.assertEqual(self.bot.switch('run')['active'],'9.27-dev')
        self.source.offline=True
        code=self.code(1)
        self.bot.dispatch(message(2,'/latest '+code))
        self.assertEqual(self.state()['selected'],'9.27-dev')
        self.source.offline=False
        code=self.code(3)
        self.bot.dispatch(message(4,'/latest '+code))
        self.assertEqual(self.state()['selected'],'auto')
        self.source.offline=True
        self.bot.close()
        self.assertEqual(self.bot.switch('run')['active'],'9.28-dev')

    def test_wedged_cold_process_is_reaped_and_saved_version_restored(self):
        self.bot.switch('run')
        before=self.state()
        saved=self.bot.engine
        spawned=[]
        popen=subprocess.Popen
        def wedged(cmd,**kwargs):
            child=popen([sys.executable,'-I','-c','import time; time.sleep(120)'],**kwargs)
            spawned.append(child)
            return child
        def engine(slot,data,token,owner):
            if slot.name==before['installed'][before['active']][1]:
                return saved
            return real_engine(slot,data,token,owner)
        self.engine.side_effect=engine
        with patch.object(u.subprocess,'Popen',side_effect=wedged), \
             patch.object(real_engine,'COLD_START_SECONDS',0.15):
            with self.assertRaisesRegex(u.Failure,'cold start timed out'):
                self.bot.switch('pin','9.27-dev')
        self.assertEqual(self.state(),before)
        self.assertIs(self.bot.engine,saved)
        self.assertEqual(len(spawned),1)
        self.assertIsNotNone(spawned[0].poll())
        self.assertTrue(spawned[0].stdout.closed and spawned[0].stdin.closed)

    def test_first_auto_start_reaps_real_unaccepted_subprocess_before_next_worker(self):
        self.source.add('9.29-dev')
        spawned=[]
        popen=subprocess.Popen
        newest=self.source.refs['9.29-dev']
        # The production bridge writes binary LF-framed acknowledgements.
        # Text print emits CRLF on Windows. Deliberately enable that text-mode
        # translation on every platform so this fixture exercises binary framing.
        healthy_script=("import sys,json; sys.stdout.reconfigure(newline='\\r\\n'); "
                        "boot=json.loads(sys.stdin.readline()); assert boot['cold_start']==1; "
                        "sys.stdout.buffer.write(b'initialized\\n'); sys.stdout.buffer.flush(); "
                        "assert json.loads(sys.stdin.readline())=={'start':True}; "
                        "sys.stdout.buffer.write(b'ready\\n'); sys.stdout.buffer.flush(); sys.stdin.read()")
        def fake_process(cmd,**kwargs):
            slot=Path(kwargs['cwd']).parent.name
            if slot==newest:
                script='import time; time.sleep(120)'  # No initialized checkpoint.
            else:
                self.assertEqual(len(spawned),1)
                self.assertIsNotNone(spawned[0].poll())
                self.assertTrue(spawned[0].stdin.closed and spawned[0].stdout.closed)
                script=healthy_script
            child=popen([sys.executable,'-I','-c',script],**kwargs)
            spawned.append(child)
            return child
        def construct(slot,*args):
            # Make only the deliberately wedged fixture timeout rapidly. A
            # healthy Python subprocess may take longer on hosted Windows.
            with patch.object(real_engine,'COLD_START_SECONDS',.15 if slot.name==newest else 10):
                return real_engine(slot,*args)
        self.engine.side_effect=construct
        try:
            with patch.object(u.subprocess,'Popen',side_effect=fake_process):
                state=self.bot.switch('run')
            self.assertEqual(state['active'],'9.28-dev')
            self.assertEqual(state['previous'],None)
            self.assertEqual(state['selected'],'auto')
            self.assertEqual(set(state['installed']),{'9.29-dev','9.28-dev'})
            self.assertEqual(len(spawned),2)
            self.assertIsNone(spawned[1].poll())
            self.assertEqual(self.state(),state)
        finally:
            self.bot.close()
            for child in spawned:
                if child.poll() is None:
                    child.kill();child.wait()
                if not child.stdin.closed:child.stdin.close()
                if not child.stdout.closed:child.stdout.close()

    def test_real_private_bridge_accepts_then_processes_ordinary_updates(self):
        slot=self.root/'engine-fixture'
        app=slot/'app'
        app.mkdir(parents=True)
        (app/'editor_ai.py').write_text("""
import threading
from pathlib import Path
class Bot:
    def __init__(self, token):
        self.cfg={'owner':7,'owner_chat':7}
        self.rq=type('Session',(),{'close':lambda _:None})()
    def worker(self):
        while True:
            self.jobs.get()
    def run(self):
        self.call('getMe')
        threading.Thread(target=self.worker,daemon=True).start()
        while True:
            for update in self.call('getUpdates'):
                Path('seen').write_text(str(update['update_id']))
    def flush_albums(self,force):
        pass
""")
        with patch.object(u,'python',return_value=Path(sys.executable)):
            worker=real_engine(slot,self.data,'dummy',7)
        try:
            self.assertFalse((app/'seen').exists())
            worker.exchange({'updates':[{'update_id':12}]})
            self.assertEqual((app/'seen').read_text(),'12')
        finally:
            self.assertEqual(worker.close(),0)

    def test_cold_start_rejects_bad_protocol_and_never_acks_it(self):
        for response in (b'wrong\n',b'initialized\r\n'):
            with self.subTest(response=response):
                proc=Mock()
                proc.stdout.readline.return_value=response
                with patch.object(u.subprocess,'Popen',return_value=proc), \
                     self.assertRaisesRegex(u.Failure,'initialization failed'):
                    real_engine(self.root/'slot',self.data,'fake',7)
                self.assertEqual(proc.stdin.write.call_count,1)
                proc.kill.assert_called_once()
                proc.wait.assert_called_once()
                proc.stdout.close.assert_called_once()

    def test_bridge_requires_private_start_before_recovery_or_delivery(self):
        reached=[]
        class Bot:
            def __init__(self,token):
                self.cfg={'owner':7,'owner_chat':7}
                self.rq=Mock()
            def run(self):
                self.call('getMe')
                reached.append('recovery')
                self.delivery_worker()
                self.call('getUpdates')
            def delivery_worker(self):
                reached.append('delivery')
            def flush_albums(self,force):
                self.jobs.drained.set()
        for data,expected,code in [(b'',[],1),(b'{"start":false}\n',[],1),
                                   (b'{"start":true}\n',['recovery','delivery'],0)]:
            with self.subTest(data=data):
                reached.clear()
                reply=io.BytesIO()
                with self.assertRaises(SystemExit) as exc:
                    engine_bridge.run(Mock(Bot=Bot),dict(token='fake',owner=7,cold_start=1),
                                      io.BytesIO(data),reply)
                self.assertEqual(exc.exception.code,code)
                self.assertEqual(reached,expected)
                self.assertEqual(reply.getvalue(),b'initialized\n'+(b'ready\n' if expected else b''))

    def test_native_addressed_and_case_normalized_owner_controls(self):
        self.bot.switch('run')
        self.engine.return_value.exchange.reset_mock()
        with patch.object(self.api,'call',wraps=self.api.call) as api_call:
            for update in (message(1,'/versions@EditorAI_test_bot',8),
                           message(2,'/stopbot@EditorAI_test_bot',7,'group'),
                           message(3,'/stopbot@EditorAI_test_bot',forward_origin={}),
                           message(4,'/pin@EditorAI_test_bot',document={})):
                self.assertIsNone(self.bot.dispatch(update))
            api_call.assert_not_called()
            self.assertIsNone(self.bot.challenge)
            self.bot.dispatch(message(5,'/versions@DifferentBot'))
            self.assertIsNone(self.bot.challenge)
            self.bot.dispatch(message(6,' /VERSION@EditorAI_TEST_BOT  '))
            code=self.bot.challenge[0]
            self.bot.dispatch(message(7,'/PIN@editorai_test_bot\t9.27-dev   '+code))
            self.assertEqual(self.state()['selected'],'9.27-dev')
            self.assertIsNone(self.bot.challenge)
            self.assertIsNone(self.bot.dispatch(message(8,'/stopbot@DifferentBot')))
            self.assertEqual(self.bot.dispatch(message(9,'/StopBot@EditorAI_test_bot')),'stop')
            api_call.assert_called_once_with('getMe')
        self.engine.return_value.exchange.assert_not_called()
        self.assertTrue(all(recipient==7 for recipient,_ in self.api.sent))

    def test_ordinary_addressed_command_cannot_mutate_another_bot_and_valid_owner_suffix_routes(self):
        import editor_ai as editor
        self.bot.switch('run')
        self.engine.return_value.exchange.reset_mock()
        worker=editor.Bot.__new__(editor.Bot)
        worker.cfg={'owner':7,'owner_chat':7,'chats':{'7':{'song':'authorized title','music_name':'saved upload'}}}
        worker.allowed=set();worker.pair_code=None;worker.pending_opts={7:('from 2s',0)}
        worker.send=Mock();worker.show_jobs=Mock()
        def exchange(request):
            worker.handle(request['updates'][0]['message'])
        self.engine.return_value.exchange.side_effect=exchange
        c=worker.cfg['chats']['7']
        with patch.object(editor,'save_cfg') as save:
            self.bot.dispatch(message(1,'/nomusic@DifferentBot'))
            self.assertEqual(c['song'],'authorized title')
            save.assert_not_called();self.engine.return_value.exchange.assert_not_called()
            self.bot.dispatch(message(2,'/nomusic@EditorAI_test_bot extra'))
            self.assertEqual(c['song'],'authorized title');save.assert_not_called()
            self.bot.dispatch(message(3,'/JOBS@EDITORAI_TEST_BOT'))
            worker.show_jobs.assert_called_once_with(7,'')
            self.bot.dispatch(message(4,'/NOMUSIC@EditorAI_test_bot'))
            self.assertNotIn('song',c);self.assertNotIn('music_name',c);self.assertNotIn(7,worker.pending_opts)
            save.assert_called_once()
        self.assertEqual(self.info['offset'],5)

    def test_addressed_person_command_replays_same_durable_job_after_handoff_loss(self):
        import queue
        import editor_ai as editor
        from studio.jobs import JobJournal
        self.bot.switch('run')
        journal=JobJournal(self.home/'addressed-jobs.sqlite3')
        worker=editor.Bot.__new__(editor.Bot)
        worker.cfg={'owner':7,'owner_chat':7,'chats':{}};worker.allowed=set();worker.pair_code=None
        worker.jobs=queue.Queue();worker.journal=journal;worker.bot_key=str(self.api.bot)
        worker._incoming_event=None;worker.pending_opts={};worker.current=None;worker.send=Mock()
        updates=[]
        def exchange(request):
            update=request['updates'][0];updates.append(update)
            worker.dispatch_update(update)
            if len(updates)==1:
                raise u.Failure('fixture lost worker acknowledgement')
        self.engine.return_value.exchange.side_effect=exchange
        raw=message(4,' /PERSON@EDITORAI_TEST_BOT Mara Vale 20s ')
        with self.assertRaises(u.Failure):
            self.bot.dispatch(raw)
        self.assertEqual(self.info['offset'],1)
        self.bot.dispatch(raw)
        self.assertEqual(self.info['offset'],5)
        self.assertEqual(updates,[message(4,'/person Mara Vale 20s')]*2)
        self.assertEqual(len(journal.pending()),1)
        self.assertEqual(worker.jobs.qsize(),1)
        self.assertEqual(journal.pending()[0]['items'][0]['name'],'Mara Vale')

    def test_addressed_text_owner_gate_preserves_album_and_offset(self):
        self.bot.switch('run')
        self.engine.return_value.exchange.reset_mock()
        for update in (message(1,'/nomusic@EditorAI_test_bot',8),
                       message(2,'/nomusic@EditorAI_test_bot',7,'group'),
                       message(3,'/nomusic@EditorAI_test_bot',forward_sender_name='someone'),
                       message(4,'/nomusic@bad!'),message(5,'/nomusic@DifferentBot')):
            self.bot.dispatch(update)
        self.engine.return_value.exchange.assert_not_called()
        self.assertEqual(self.info['offset'],6)
        # An addressed command in an upload is not private command text.
        caption={'update_id':6,'message':{'chat':{'id':7,'type':'private'},'from':{'id':7,'is_bot':False},
                         'caption':'/nomusic@EditorAI_test_bot','video':{'file_id':'fixture'}}}
        self.bot.dispatch(caption)
        self.engine.return_value.exchange.assert_not_called()
        self.assertIn('separate text messages',self.api.sent[-1][1])
        # Ordinary album members and their captions are not normalized/dropped.
        album=dict(caption,update_id=7,message=dict(caption['message'],caption='20s fast montage',media_group_id='fixture'))
        self.bot.dispatch(album)
        self.engine.return_value.exchange.assert_called_once_with({'updates':[album]})
        self.assertTrue(all(recipient==7 for recipient,_ in self.api.sent))

    def test_managed_menu_uses_active_declared_commands_and_private_scope_even_when_registration_fails(self):
        records=[]
        class Bot:
            def __init__(self,token):
                self.cfg={'owner':7,'owner_chat':7};self.rq=Mock()
            def run(self):
                self.call('getMe')
                records.append(self.call('setMyCommands',commands=[
                    {'command':'person','description':'Selected engine supported command'},
                    {'command':'version','description':'Old description'},
                    {'command':'shutdown','description':'Unsupported managed control'},
                    {'command':'invalid@name','description':'Invalid command'}]))
                self.call('getUpdates')
            def flush_albums(self,force):
                self.jobs.drained.set()
        api=Mock();api.call.side_effect=[True,u.Failure('fixture registration unavailable')]
        for success in (True,False):
            reply=io.BytesIO()
            with patch.object(u,'Telegram',return_value=api), self.assertRaises(SystemExit) as exc:
                engine_bridge.run(Mock(Bot=Bot),dict(token='fixture',owner=7,cold_start=1),
                                  io.BytesIO(b'{"start":true}\n'),reply)
            self.assertEqual(exc.exception.code,0)
            self.assertEqual(reply.getvalue(),b'initialized\nready\n')
            self.assertIs(records[-1],success)
        self.assertEqual(api.call.call_count,2)
        for call in api.call.call_args_list:
            self.assertEqual(call.args,('setMyCommands',))
            self.assertEqual(call.kwargs['scope'],{'type':'chat','chat_id':7})
            self.assertEqual(call.kwargs['request_timeout'],5)
            menu={d['command']:d['description'] for d in call.kwargs['commands']}
            self.assertEqual(set(menu),{'person','versions','stopbot','help'})
            self.assertIn('pin, latest or rollback when available',menu['versions'])

    def test_failed_version_inspection_does_not_destroy_running_worker(self):
        self.bot.switch('run')
        self.code(1)
        path=self.root/'selection.json'
        saved=path.read_bytes()
        path.write_text('{broken')
        self.bot.dispatch(message(2,'/versions'))
        self.assertIsNone(self.bot.challenge)
        self.assertIn('Version information unavailable',self.api.sent[-1][1])
        self.assertIsNotNone(self.bot.engine)
        self.engine.return_value.close.assert_not_called()
        self.bot.dispatch(message(3,'/status'))
        self.engine.return_value.exchange.assert_called_once_with({'updates':[message(3,'/status')]})
        self.assertEqual(self.info['offset'],4)
        path.write_bytes(saved)
        self.code(4)

    def test_no_previous_version_explains_safe_rollback_failure(self):
        self.bot.switch('run')
        before=self.state()
        code=self.code(1)
        self.bot.dispatch(message(2,'/rollback '+code))
        self.assertEqual(self.state(),before)
        self.assertIn('No previous verified build',self.api.sent[-1][1])
        self.assertIsNone(self.bot.challenge)
        self.engine.return_value.close.assert_not_called()

    def test_version_commands_stay_visible_for_large_release_catalog(self):
        self.bot.switch('run')
        self.source.releases=lambda:{f'9.{v}-dev':'a'*40 for v in range(1,1001)}
        code=self.code(1)
        message=self.api.sent[-1][1]
        self.assertIn('/pin VERSION '+code,message)
        self.assertIn('latest 30 of 1000',message)
        self.assertIn('any exact published version',message)
        self.assertLess(len(message),4000)

    def test_addressed_command_identity_failure_does_not_stop_bot(self):
        self.bot.switch('run')
        with patch.object(self.api,'call',return_value={'id':8,'username':'EditorAI_test_bot'}):
            self.assertIsNone(self.bot.dispatch(message(1,'/stopbot@EditorAI_test_bot')))
            self.assertIn('identity unavailable',self.api.sent[-1][1])
        self.assertEqual(self.bot.dispatch(message(2,'/stopbot')),'stop')

    def test_bad_version_and_failed_worker(self):
        self.bot.switch('run')
        before=self.state()
        code=self.code(1)
        self.bot.dispatch(message(2,'/pin 77.77-dev '+code))
        self.assertEqual(self.state(),before)
        self.engine.side_effect=[u.Failure('no handshake'),self.engine.return_value]
        code=self.code(3)
        self.bot.dispatch(message(4,'/pin 9.27-dev '+code))
        self.assertEqual(self.state(),before)
        self.assertIn('failed',self.api.sent[-1][1])
        self.assertEqual(self.bot.slot.name,before['installed']['9.28-dev'][1])
        self.source.add('9.29-dev')
        self.health.side_effect=u.Failure('dependency error')
        self.assertEqual(self.bot.switch('run')['active'],'9.28-dev')

    def test_same_slot_confirmed_pin_never_commits_for_an_exited_child(self):
        self.bot.switch('run');before=self.state()
        code=self.code(1)
        dead_process=subprocess.Popen([sys.executable,'-I','-c','raise SystemExit(7)'],
                                     stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        self.addCleanup(dead_process.stdin.close);self.addCleanup(dead_process.stdout.close)
        self.assertEqual(dead_process.wait(timeout=10),7)
        dead=real_engine.__new__(real_engine);dead.p=dead_process
        self.bot.engine=dead
        restored=Mock();restored.close.return_value=0
        self.engine.reset_mock();self.engine.side_effect=[restored]
        # The target is already the saved slot, but the live worker died
        # between issuing the owner challenge and the confirmed command.
        self.bot.dispatch(message(2,'/pin '+before['active']+' '+code))
        self.assertEqual(self.state(),before)
        self.engine.assert_called_once()
        self.assertEqual(self.engine.call_args.args[0].name,before['installed'][before['active']][1])
        self.assertIs(self.bot.engine,restored)
        self.assertTrue(dead_process.stdin.closed and dead_process.stdout.closed)
        self.assertIn('Change failed.',self.api.sent[-1][1])
        self.assertNotIn('Verified.',self.api.sent[-1][1])
        self.assertEqual(self.info['offset'],3)

    def test_same_slot_confirmed_latest_never_unpins_for_cleanly_exited_child(self):
        self.bot.switch('run');self.bot.switch('pin','9.28-dev');before=self.state()
        code=self.code(1)
        dead_process=subprocess.Popen([sys.executable,'-I','-c','pass'],stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        self.addCleanup(dead_process.stdin.close);self.addCleanup(dead_process.stdout.close)
        self.assertEqual(dead_process.wait(timeout=10),0)
        dead=real_engine.__new__(real_engine);dead.p=dead_process
        self.bot.engine=dead
        restored=Mock();restored.close.return_value=0
        self.engine.reset_mock();self.engine.side_effect=[restored]
        # No newer release: /latest changes only selection mode. The dead
        # old child cannot authorize that change, even after exit code zero.
        self.bot.dispatch(message(2,'/latest '+code))
        self.assertEqual(self.state(),before)
        self.assertEqual(self.state()['selected'],'9.28-dev')
        self.engine.assert_called_once();self.assertIs(self.bot.engine,restored)
        self.assertTrue(dead_process.stdin.closed and dead_process.stdout.closed)
        self.assertIn('Editor worker unavailable during queue inspection.',self.api.sent[-1][1])
        self.assertNotIn('Verified.',self.api.sent[-1][1])

    def test_same_slot_mode_change_probes_busy_worker_without_draining_pending_job(self):
        from studio.jobs import JobJournal
        self.bot.switch('run');before=self.state()
        work=JobJournal(self.data/'jobs.sqlite3')
        current=work.add(dict(chat=7,text='running marker',items=[],seed=1))
        waiting=work.add(dict(chat=7,text='queued marker',items=[],seed=2))
        self.assertTrue(work.claim(current['_queue_id']))
        self.bot.engine.idle.return_value=False
        code=self.code(1);self.bot.dispatch(message(2,'/pin '+before['active']+' '+code))
        self.assertEqual(self.state()['selected'],before['active'])
        self.assertEqual(self.state()['active'],before['active'])
        self.assertEqual(self.state()['previous'],before['previous'])
        self.bot.engine.idle.assert_called_once();self.bot.engine.close.assert_not_called()
        self.engine.assert_called_once();self.assertIn('Verified.',self.api.sent[-1][1])
        self.assertEqual([x['_queue_id'] for x in work.pending()],[current['_queue_id'],waiting['_queue_id']])

    def test_busy_activation_waits_for_drain(self):
        self.bot.switch('run')
        started,done=threading.Event(),threading.Event()
        def drain():
            started.set()
            done.wait(5)
        self.bot.engine.close.side_effect=drain
        code=self.code(1)
        t=threading.Thread(target=self.bot.dispatch,args=(message(2,'/pin 9.27-dev '+code),))
        t.start()
        self.assertTrue(started.wait(3))
        self.assertEqual(self.state()['active'],'9.28-dev')
        self.assertEqual(self.engine.call_count,1)
        self.assertNotIn('Verified.',self.api.sent[-1][1])
        done.set()
        t.join(5)
        self.assertEqual(self.state()['active'],'9.27-dev')
        self.assertIn('Verified.',self.api.sent[-1][1])

    def test_switch_keeps_serving_jobs_status_and_cancel_until_idle(self):
        self.bot.switch('run')
        old=self.bot.engine
        code=self.code(1)
        new=Mock()
        self.engine.side_effect=[new]
        updates=[message(3,'/status'),message(4,'/jobs'),message(5,'A new creative brief'),
                 message(6,'/rollback '+code),message(7,'/cancel exact-job-id')]
        self.api.inbox=updates.copy()
        old.idle.side_effect=[False]*len(updates)+[True]
        events=[]
        def exchange(request):
            self.assertEqual(self.state()['active'],'9.28-dev')
            self.assertEqual(self.bot.drain_target,'9.27-dev')
            events.append(request['updates'][0])
        def close():
            self.assertEqual(events,[updates[0],updates[1],updates[2],updates[4]])
            self.assertEqual(self.info['offset'],8)
            return 0
        old.exchange.side_effect=exchange
        old.close.side_effect=close
        self.bot.dispatch(message(2,'/pin 9.27-dev '+code))
        self.assertEqual(self.state()['active'],'9.27-dev')
        self.assertIs(self.bot.engine,new)
        self.assertIsNone(self.bot.drain_target)
        self.assertIsNone(self.bot.challenge)
        self.assertTrue(any('already pending' in text for _,text in self.api.sent))
        new.exchange.assert_not_called()
        old.close.assert_called_once()

    def test_rollback_candidate_changed_during_busy_cancel_never_starts_unverified(self):
        import hashlib
        self.bot.switch('run')
        self.bot.switch('pin','9.27-dev')
        before=self.state();old=self.bot.engine
        self.assertEqual((before['active'],before['previous']),('9.27-dev','9.28-dev'))
        target=self.root/before['installed']['9.28-dev'][1]
        code=self.code(1)
        old.close.reset_mock();old.exchange.reset_mock();self.engine.reset_mock()
        old.idle.side_effect=[False,True]
        cancel=message(3,'/cancel exact-job-id')
        self.api.inbox=[cancel]
        def exchange(request):
            self.assertEqual(request['updates'],[cancel])
            self.assertEqual(self.bot.drain_target,'9.28-dev')
            # Even a self-consistent rewritten manifest must not replace the
            # original verified installation record selected before the drain.
            changed=target/'app'/'launch.py';changed.write_bytes(b'changed during active edit')
            manifest=target/'app'/'SHA256SUMS'
            names=[line.split('  ',1)[1] for line in manifest.read_text(encoding='ascii').splitlines()]
            manifest.write_text(''.join(f'{hashlib.sha256((target/"app"/n).read_bytes()).hexdigest()}  {n}\n' for n in names),encoding='ascii')
        old.exchange.side_effect=exchange
        self.bot.dispatch(message(2,'/rollback '+code))
        # Old implementation actually launches the changed slot before its
        # post-activation local() check spots the changed fingerprint.
        self.engine.assert_not_called()
        old.close.assert_not_called()
        self.assertIs(self.bot.engine,old)
        self.assertEqual(self.state(),before)
        self.assertEqual(self.info['offset'],4)
        self.assertIn('verification',self.api.sent[-1][1])
        self.assertIn('Selection unchanged',self.api.sent[-1][1])
        self.assertIsNone(self.bot.challenge)

    def test_pin_candidate_changed_during_worker_close_never_starts_and_restores_saved(self):
        self.bot.switch('run')
        before=self.state();old=self.bot.engine
        target=self.root/self.source.refs['9.27-dev']
        old.idle.return_value=True
        code=self.code(1)
        def close():
            (target/'app'/'launch.py').write_bytes(b'changed during worker termination')
            return 0
        old.close.side_effect=close
        restored=Mock();restored.close.return_value=0
        self.engine.reset_mock();self.engine.side_effect=[restored]
        self.bot.dispatch(message(2,'/pin 9.27-dev '+code))
        # The old process was already closed. Only the previously saved
        # verified build may be started, never the now-changed candidate.
        self.engine.assert_called_once()
        self.assertEqual(self.engine.call_args.args[0].name,before['installed'][before['active']][1])
        self.assertIs(self.bot.engine,restored)
        old.close.assert_called_once()
        self.assertEqual(self.state(),before)
        self.assertEqual(self.info['offset'],3)
        self.assertIn('Candidate source verification failed before launch',self.api.sent[-1][1])
        self.assertIsNone(self.bot.challenge)

    def test_unknown_queue_state_cannot_switch_or_close_old_worker(self):
        self.bot.switch('run')
        before=self.state()
        code=self.code(1)
        old=self.bot.engine
        old.idle.side_effect=u.Failure('Worker queue could not be verified.')
        self.bot.dispatch(message(2,'/pin 9.27-dev '+code))
        self.assertIs(self.bot.engine,old)
        self.assertEqual(self.state(),before)
        self.assertIsNone(self.bot.drain_target)
        old.close.assert_not_called()

    def test_failed_busy_handoff_retries_from_unacknowledged_offset(self):
        self.bot.switch('run')
        before=self.state()
        code=self.code(1)
        old=self.bot.engine
        old.idle.return_value=False
        old.exchange.side_effect=u.WorkerUnavailable('lost worker acknowledgement')
        restored=Mock()
        self.engine.side_effect=[restored]
        self.api.inbox=[message(3,'A durable new edit')]
        self.bot.dispatch(message(2,'/pin 9.27-dev '+code))
        self.assertEqual(self.info['offset'],3)
        self.assertEqual(self.state(),before)
        self.assertIs(self.bot.engine,restored)
        self.bot.dispatch(message(3,'A durable new edit'))
        restored.exchange.assert_called_once()
        self.assertEqual(self.info['offset'],4)

    def test_real_worker_idle_means_completed_job_and_no_pending_album(self):
        slot=self.root/'idle-fixture'
        app=slot/'app'
        app.mkdir(parents=True)
        (app/'editor_ai.py').write_text("""
import threading
from pathlib import Path
class Bot:
    def __init__(self, token):
        self.cfg={'owner':7,'owner_chat':7}
        self.rq=type('Session',(),{'close':lambda _:None})()
        self.released=threading.Event()
        self.pending=False
        self.unknown=False
    def worker(self):
        while True:
            self.jobs.get()
            Path('started').touch()
            self.released.wait(5)
            Path('completed').touch()
    def album_pending(self):
        if self.unknown:
            raise OSError('fixture')
        return self.pending
    def run(self):
        self.call('getMe')
        self.jobs.put(1)
        threading.Thread(target=self.worker,daemon=True).start()
        while True:
            for update in self.call('getUpdates'):
                action=update['action']
                if action=='status':
                    Path('status').touch()
                elif action=='release':
                    self.released.set()
                elif action=='album':
                    self.pending=True
                elif action=='unknown':
                    self.unknown=True
                elif action=='clear':
                    self.pending=self.unknown=False
    def flush_albums(self,force):
        pass
""")
        with patch.object(u,'python',return_value=Path(sys.executable)):
            worker=real_engine(slot,self.data,'dummy',7)
        try:
            until=time.monotonic()+3
            while not (app/'started').exists() and time.monotonic()<until:
                time.sleep(.01)
            self.assertTrue((app/'started').exists())
            self.assertFalse(worker.idle()) # dequeued, but still processing
            worker.exchange({'updates':[{'action':'status'}]})
            self.assertTrue((app/'status').exists())
            worker.exchange({'updates':[{'action':'release'}]})
            until=time.monotonic()+3
            while not worker.idle() and time.monotonic()<until:
                time.sleep(.01)
            self.assertTrue(worker.idle())
            self.assertTrue((app/'completed').exists())
            worker.exchange({'updates':[{'action':'album'}]})
            self.assertFalse(worker.idle())
            worker.exchange({'updates':[{'action':'unknown'}]})
            with self.assertRaisesRegex(u.Failure,'queue could not be verified'):
                worker.idle()
            worker.exchange({'updates':[{'action':'clear'}]})
            self.assertTrue(worker.idle())
        finally:
            self.assertEqual(worker.close(),0)

    def test_job_id_cancel_is_fail_closed_for_legacy_workers(self):
        received=[]
        replies=[]
        class Bot:
            def __init__(self,token):
                self.cfg={'owner':7,'owner_chat':7}
                self.rq=Mock()
            def handle(self,msg):
                received.append(msg['text'])
            def run(self):
                for update in self.call('getUpdates'):
                    self.handle(update['message'])
                self.call('getUpdates')
            def send(self,*args):
                replies.append(args)
            def flush_albums(self,force):
                self.jobs.drained.set()
        updates=[message(1,'/cancel 123'),message(2,'/cancel'),message(3,'/cancel@bot 456',8)]
        for capable in [False,True]:
            received.clear()
            replies.clear()
            Bot.JOB_ID_CANCEL=capable
            boot=dict(token='dummy',owner=7)
            packet=json.dumps({'updates':updates}).encode()+b'\n'
            with self.assertRaises(SystemExit):
                engine_bridge.run(Mock(Bot=Bot),boot,io.BytesIO(packet),io.BytesIO())
            if capable:
                self.assertEqual(received,['/cancel 123','/cancel','/cancel@bot 456'])
                self.assertEqual(replies,[])
            else:
                self.assertEqual(received,['/cancel'])
                self.assertEqual(len(replies),1)
                self.assertEqual(replies[0][0],7)
                self.assertIn('cannot cancel by job ID',replies[0][1])

    def test_bridge_drains_real_queue_and_never_polls(self):
        started,done=threading.Event(),threading.Event()
        finished=[]
        class Bot:
            def __init__(self,token):
                self.cfg={'owner':7,'owner_chat':7}
                self.rq=Mock()
            def call(self,*args,**kw):
                raise AssertionError('unexpected transport')
            def worker(self):
                while True:
                    job=self.jobs.get()
                    started.set()
                    done.wait(5)
                    finished.append(job)
            def run(self):
                threading.Thread(target=self.worker,daemon=True).start()
                self.jobs.put(1)
                self.call('getUpdates')
            def flush_albums(self,force):
                self.jobs.put(2)
        reply=io.BytesIO()
        t=threading.Thread(target=engine_bridge.run,args=(Mock(Bot=Bot),
            dict(token='dummy',owner=7),io.BytesIO(),reply))
        t.start()
        self.assertTrue(started.wait(3))
        self.assertTrue(t.is_alive())
        done.set()
        t.join(5)
        self.assertFalse(t.is_alive())
        self.assertEqual(finished,[1,2])
        self.assertEqual(reply.getvalue(),b'ready\n')

    def test_expired_code_and_update_replay_after_restart(self):
        self.bot.switch('run')
        code=self.code(1)
        self.bot.challenge=(code,0)
        self.bot.dispatch(message(2,'/pin 9.27-dev '+code))
        self.assertEqual(self.state()['selected'],'auto')
        old=json.loads((self.root/'telegram.json').read_text())
        self.bot.close()
        restarted=u.Control(self.root,self.data,self.source,self.api,old)
        restarted.switch('run')
        restarted.dispatch(message(2,'/versions'))
        self.assertIsNone(restarted.challenge)

    def test_failed_state_commit_restores_worker(self):
        self.bot.switch('run')
        before=self.state()
        with patch.object(u,'save',side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                self.bot.switch('pin','9.27-dev')
        self.assertEqual(self.state(),before)
        self.assertEqual(self.bot.slot.name,before['installed']['9.28-dev'][1])

    def test_failed_pin_keeps_authenticated_recovery_controls_until_explicit_rollback(self):
        from studio.jobs import JobJournal
        self.bot.switch('run');self.bot.switch('pin','9.27-dev');before=self.state()
        self.bot.close();self.source.offline=True
        cache=self.data/'.editor_cache';cache.mkdir()
        u.save(cache/'config.json',dict(owner=7,owner_chat=7))
        journal=JobJournal(self.data/'jobs.sqlite3')
        saved=journal.add(dict(chat=7,text='saved fixture',items=[],seed=1))
        self.assertTrue(journal.claim(saved['_queue_id']))
        pinned=before['installed'][before['active']][1]
        previous=before['installed'][before['previous']][1]
        restored=Mock();restored.close.return_value=0
        attempts=[];sent_notices=[]
        def launch(slot,*a,**kw):
            attempts.append(slot.name)
            if slot.name==pinned:raise u.WorkerColdStartFailure('fixture pin fails cold start')
            self.assertEqual(slot.name,previous)
            # No previous worker may start until owner confirmation.
            self.assertEqual(self.state(),before)
            self.assertTrue(any('not accepted' in text for text in sent_notices))
            return restored
        self.engine.side_effect=launch
        def api_call(method,**kw):
            if method=='getMe': return {'id':self.api.bot,'username':'EditorAI_test_bot'}
            self.assertEqual(method,'sendMessage');self.assertEqual(kw['chat_id'],7)
            sent_notices.append(kw['text'])
            return {'message_id':17,'chat':{'id':7,'type':'private'}}
        self.api.inbox=[message(1,'new edit while recovering'),message(2,'/versions'),
                        message(3,'/rollback recoverycode'),message(4,'new edit after rollback'),message(5,'/stopbot')]
        with patch.object(self.api,'call',side_effect=api_call),patch.object(u.secrets,'token_hex',return_value='recoverycode'):
            self.assertEqual(self.bot.run(),0)
        self.assertEqual(self.state()['active'],before['previous'])
        self.assertEqual(self.state()['selected'],before['previous'])
        self.assertEqual(self.state()['previous'],before['active'])
        self.assertEqual(attempts[-1],previous);self.assertEqual(attempts.count(previous),1)
        self.assertIn('not accepted',sent_notices[0]);self.assertIn('resend',sent_notices[0].lower())
        restored.exchange.assert_called_once_with({'updates':[message(4,'new edit after rollback')]})
        self.assertEqual(self.info['offset'],6)
        self.assertEqual([j['_queue_id'] for j in journal.pending()],[saved['_queue_id']])
        self.assertTrue(any('No editing worker' in text for _,text in self.api.sent))

    def _pinned_recovery_fixture(self):
        self.bot.switch('run');self.bot.switch('pin','9.27-dev');before=self.state()
        self.bot.close();self.source.offline=True
        cache=self.data/'.editor_cache';cache.mkdir()
        u.save(cache/'config.json',dict(owner=7,owner_chat=7))
        return before

    def test_recovery_requires_exact_previous_verified_health_and_authenticated_bot(self):
        before=self._pinned_recovery_fixture()
        path=self.root/'selection.json'
        self.engine.reset_mock()
        # Never turn a pin failure into an invisible selection change, and do
        # not open recovery polling when the previous slot is not verified.
        u.save(path,dict(before,previous=None))
        with patch.object(self.api,'call') as auth:
            self.assertFalse(self.bot.enter_pinned_recovery());auth.assert_not_called()
        u.save(path,before)
        config=self.data/'.editor_cache'/'config.json'
        u.save(config,dict(owner=8,owner_chat=8))
        with patch.object(self.api,'call') as auth:
            self.assertFalse(self.bot.enter_pinned_recovery());auth.assert_not_called()
        u.save(config,dict(owner=7,owner_chat=7))
        slot=self.root/before['installed'][before['previous']][1]
        # An actually altered source fails the exact cached package check.
        app=slot/'app'/'editor_ai.py';old=app.read_bytes();app.write_bytes(old+b'# changed')
        with patch.object(self.api,'call') as auth:
            self.assertFalse(self.bot.enter_pinned_recovery());auth.assert_not_called()
        app.write_bytes(old)
        self.health.side_effect=u.Failure('fixture previous deps fail')
        try:
            with patch.object(self.api,'call') as auth:
                self.assertFalse(self.bot.enter_pinned_recovery());auth.assert_not_called()
        finally:self.health.side_effect=None
        with patch.object(self.api,'call',return_value={'id':999,'username':'wrong'}) as auth:
            self.assertFalse(self.bot.enter_pinned_recovery());auth.assert_called_once()
        self.assertFalse(self.bot.recovering);self.assertEqual(self.state(),before);self.engine.assert_not_called()

    def test_recovery_notice_must_be_confirmed_and_owner_scope_is_exact(self):
        before=self._pinned_recovery_fixture()
        with patch.object(self.api,'call',return_value={'id':self.api.bot,'username':'FixtureBot'}):
            self.assertTrue(self.bot.enter_pinned_recovery())
        upload={'update_id':1,'message':{'chat':{'id':7,'type':'private'},'from':{'id':7,'is_bot':False},
                                        'video':{'file_id':'synthetic-no-fetch'},'caption':'new request'}}
        failed=[u.Failure('Telegram unavailable. fixture'),{'message_id':3,'chat':{'id':8,'type':'private'}},
                {'message_id':3,'chat':{'id':7,'type':'group'}},{'message_id':0,'chat':{'id':7,'type':'private'}}]
        with patch.object(u.time,'sleep'):
            for response in failed:
                with self.subTest(response=response),patch.object(self.api,'call') as send:
                    if isinstance(response,Exception):send.side_effect=response
                    else:send.return_value=response
                    self.assertEqual(self.bot.dispatch(upload),'retry')
                    self.assertEqual(self.info['offset'],1)
                    self.assertNotIn('selection',str(send.call_args.kwargs))
            with patch.object(self.api,'call',return_value={'message_id':4,'chat':{'id':7,'type':'private'}}) as send:
                self.assertIsNone(self.bot.dispatch(upload))
                self.assertEqual(self.info['offset'],2)
                self.assertIn('not accepted or queued',send.call_args.kwargs['text'])
                self.assertIn('resend',send.call_args.kwargs['text'].lower())
            with patch.object(self.api,'call') as send:
                self.bot.dispatch(message(2,'other user',uid=8))
                self.bot.dispatch(message(3,'group owner',kind='group'))
                self.bot.dispatch(message(4,'/rollback recoverycode',uid=8))
                send.assert_not_called()
                self.assertEqual(self.info['offset'],5)
        self.assertIsNone(self.bot.engine);self.assertEqual(self.state(),before)

    def test_failed_recovery_choice_does_not_close_controls_or_claim_running(self):
        before=self._pinned_recovery_fixture()
        with patch.object(self.api,'call',return_value={'id':self.api.bot,'username':'FixtureBot'}):
            self.assertTrue(self.bot.enter_pinned_recovery())
        self.engine.side_effect=u.WorkerColdStartFailure('fixture still cannot start')
        code=self.code(1)
        self.bot.dispatch(message(2,'/rollback '+code))
        self.assertTrue(self.bot.recovering);self.assertIsNone(self.bot.engine)
        self.assertEqual(self.state(),before);self.assertIn('No editing worker started',self.api.sent[-1][1])
        self.assertNotIn('Verified.',self.api.sent[-1][1])
        self.assertEqual(self.bot.dispatch(message(3,'/stopbot')),'stop')
        self.assertIn('Saved jobs remain queued',self.api.sent[-1][1])

    def test_recovery_status_is_distinct_from_running_or_failed_and_ignores_fixed_pilot(self):
        before=self._pinned_recovery_fixture()
        slot=self.root/before['installed'][before['previous']][1]
        class FixedPilot(u.Control):
            restart='start_v10.bat'
        fixed=FixedPilot(self.root,self.data,slot,self.api,self.info)
        with patch.object(self.api,'call') as auth:
            self.assertFalse(fixed.enter_pinned_recovery());auth.assert_not_called()
        status=self.root/'status-fixture.json';feed=u.StatusFeed(status)
        with patch.object(u,'_status',feed),patch.object(self.api,'call',return_value={'id':self.api.bot,'username':'FixtureBot'}):
            self.assertTrue(self.bot.enter_pinned_recovery());feed.write()
        snapshot=u.read_status(status)
        self.assertEqual(snapshot['state'],'recovering');self.assertIn('Saved pin',snapshot['summary'])
        self.assertIn('No editing worker',u.LABELS['recovering'])
        self.assertIsNone(self.bot.engine);self.assertEqual(self.state(),before)

    def test_unconfirmed_recovery_notification_breaks_batch_before_later_version_control(self):
        before=self._pinned_recovery_fixture()
        pinned=before['installed'][before['active']][1]
        self.engine.side_effect=u.WorkerColdStartFailure('fixture pin fails cold start')
        request=message(1,'owner pending request');later=message(2,'/versions');stop=message(3,'/stopbot')
        offsets=[];notifications=[]
        def poll(offset):
            offsets.append(offset)
            if len(offsets)<=2:return [request,later]
            return [stop]
        def call(method,**kw):
            if method=='getMe':return {'id':self.api.bot,'username':'FixtureBot'}
            notifications.append(kw['text'])
            if len(notifications)==1:raise u.Failure('Telegram unavailable. fixture')
            return {'message_id':9,'chat':{'id':7,'type':'private'}}
        with patch.object(self.api,'poll',side_effect=poll),patch.object(self.api,'call',side_effect=call),patch.object(u.time,'sleep'):
            self.assertEqual(self.bot.run(),0)
        self.assertEqual(offsets,[1,1,3]);self.assertEqual(len(notifications),2)
        self.assertEqual(self.info['offset'],4);self.assertEqual(self.state(),before)
        self.assertTrue(all(call.args[0].name==pinned for call in self.engine.call_args_list[-2:]))
        self.assertIn('Saved jobs remain queued',self.api.sent[-1][1])

    def test_owner_media_caption_with_version_text_cannot_bypass_confirmed_notice(self):
        before=self._pinned_recovery_fixture()
        with patch.object(self.api,'call',return_value={'id':self.api.bot,'username':'FixtureBot'}):
            self.assertTrue(self.bot.enter_pinned_recovery())
        upload={'update_id':1,'message':{'chat':{'id':7,'type':'private'},'from':{'id':7,'is_bot':False},
                                        'video':{'file_id':'synthetic-no-fetch'},'caption':'/versions'}}
        with patch.object(u.time,'sleep'),patch.object(self.api,'call',side_effect=u.Failure('Telegram unavailable. fixture')) as notice:
            self.assertEqual(self.bot.dispatch(upload),'retry');notice.assert_called_once()
            self.assertEqual(self.info['offset'],1);self.assertIsNone(self.bot.challenge)
        with patch.object(self.api,'call',return_value={'message_id':88,'chat':{'id':7,'type':'private'}}) as notice:
            self.assertIsNone(self.bot.dispatch(upload));notice.assert_called_once()
            self.assertIn('not accepted or queued',notice.call_args.kwargs['text'])
        self.assertEqual(self.info['offset'],2);self.assertIsNone(self.bot.challenge);self.assertEqual(self.state(),before)

    def test_recovery_explicit_latest_changes_mode_only_after_verified_worker_start(self):
        before=self._pinned_recovery_fixture();self.source.offline=False
        with patch.object(self.api,'call',return_value={'id':self.api.bot,'username':'FixtureBot'}):
            self.assertTrue(self.bot.enter_pinned_recovery())
        restored=Mock();restored.close.return_value=0
        self.engine.reset_mock()
        def activate(slot,*args):
            self.assertEqual(self.state(),before)
            self.assertEqual(slot.name,before['installed'][before['previous']][1])
            return restored
        self.engine.side_effect=activate
        code=self.code(1);self.bot.dispatch(message(2,'/latest '+code))
        self.assertFalse(self.bot.recovering);self.assertIs(self.bot.engine,restored)
        self.assertEqual(self.state()['selected'],'auto');self.assertEqual(self.state()['active'],before['previous'])
        self.assertIn('Verified.',self.api.sent[-1][1])

    def test_recovery_explicit_pin_can_select_verified_previous_while_github_offline(self):
        before=self._pinned_recovery_fixture()
        with patch.object(self.api,'call',return_value={'id':self.api.bot,'username':'FixtureBot'}):
            self.assertTrue(self.bot.enter_pinned_recovery())
        restored=Mock();restored.close.return_value=0
        self.engine.reset_mock();self.engine.side_effect=[restored]
        code=self.code(1);self.bot.dispatch(message(2,'/pin '+before['previous']+' '+code))
        self.assertFalse(self.bot.recovering);self.assertIs(self.bot.engine,restored)
        self.assertEqual(self.state()['selected'],before['previous']);self.assertEqual(self.state()['active'],before['previous'])
        self.assertEqual(self.engine.call_args.args[0].name,before['installed'][before['previous']][1])
        self.assertIn('Verified.',self.api.sent[-1][1])

    def test_owner_stop_and_drain(self):
        self.api.inbox=[message(1,'/stopbot',8),message(2,'/stopbot',7,'group'),
                        message(3,'/status'),message(4,'/stopbot')]
        self.assertEqual(self.bot.run(),0)
        self.assertEqual(self.info['offset'],5)
        self.assertEqual(self.engine.return_value.exchange.call_count,1)
        self.engine.return_value.close.assert_called_once()
        self.assertIn('stopped',self.api.sent[-1][1])

    def test_entry_point_has_no_interactive_fallback(self):
        batch=(Path(u.__file__).parent/'start_editor_bot.bat').read_text().lower()
        self.assertIn('py -3.12 -i updater.py %*',batch)
        for word in ('pause','set /p','choice ','menu'):
            self.assertNotIn(word,batch)

    def test_worker_secret_isolation_and_lock(self):
        with patch.dict(os.environ,GH_TOKEN='dummy',GITHUB_TEST='dummy',GIT_ASKPASS='dummy'), \
             patch.object(u.subprocess,'Popen') as proc:
            proc.return_value.stdout.readline.side_effect=[b'initialized\n',b'ready\n']
            real_engine(self.root/'slot',self.data,'fake-telegram-value',7)
            self.assertNotIn('fake-telegram-value',str(proc.call_args.args))
            env=proc.call_args.kwargs['env']
            self.assertFalse({'GH_TOKEN','GITHUB_TEST','GIT_ASKPASS','TELEGRAM_BOT_TOKEN'} & env.keys())
        with u.locked(self.root/'engine-guard'):
            self.assertEqual(u.main([],self.source,self.home),1)



    def test_setup_shortcut_and_error_visibility(self):
        root=Path(u.__file__).parent
        batch=(root/'start_editor_bot.bat').read_text()
        self.assertLess(batch.index('exit /b 0'),batch.index('timeout /t 120'))
        self.assertIn('if not exist "updater.py"',batch)
        setup=(root/'setup_editor_bot.bat').read_text()
        self.assertIn('call start_editor_bot.bat setup',setup)
        self.assertIn('if errorlevel 1 exit /b 1',setup)

    def test_status_window_follows_supervisor(self):
        feed=u.StatusFeed(self.home/'status.json')
        states=[]
        self.engine.return_value.close.side_effect=lambda:(states.append(feed.snapshot()['state']),0)[-1]
        self.api.inbox=[message(1,'/status'),message(2,'/stopbot')]
        with patch.object(u,'_status',feed):
            self.assertEqual(self.bot.run(),0)
        snap=feed.snapshot()
        self.assertTrue(snap['summary'].startswith('Active '))
        self.assertIs(snap['net'],True)
        self.assertEqual(states[0],'stopping')

    def test_telegram_outage_is_shown_not_fatal(self):
        feed=u.StatusFeed(self.home/'status.json')
        outage=[u.Failure('Telegram unavailable. Check connectivity and retry.')]
        def poll(offset):
            if outage:
                raise outage.pop()
            return [message(1,'/stopbot')]
        self.api.poll=poll
        seen=[]
        with patch.object(u,'_status',feed),patch.object(u.time,'sleep',side_effect=lambda s: seen.append(feed.snapshot()['net'])):
            self.assertEqual(self.bot.run(),0)
        self.assertEqual(seen,[False])
        self.assertIs(feed.snapshot()['net'],True)

    def test_version_change_shows_switching(self):
        feed=u.StatusFeed(self.home/'status.json')
        with patch.object(u,'_status',feed):
            self.bot.switch('run')
            code=self.code(1)
            seen=[]
            real=self.bot.switch
            def switch(*args):
                seen.append(feed.snapshot()['state'])
                return real(*args)
            with patch.object(self.bot,'switch',side_effect=switch):
                self.bot.dispatch(message(2,'/pin 9.27-dev '+code))
        self.assertEqual(seen,['updating'])
        snap=feed.snapshot()
        self.assertEqual(snap['state'],'running')
        self.assertIn('9.27-dev',snap['summary'])
        self.assertIn('Verified',self.api.sent[-1][1])

real_engine=u.Engine
