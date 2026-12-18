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
