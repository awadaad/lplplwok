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
