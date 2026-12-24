"""Offline checks for persistence and retries after a failed Telegram upload."""
from contextlib import closing
import tempfile
import sqlite3
import unittest
from pathlib import Path
from unittest import mock

from studio.outbox import PreviewOutbox


class OutboxTests(unittest.TestCase):
    def test_persistence_backoff_and_completion(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "preview.mp4"
            source.write_bytes(b"fixture video")
            queue = PreviewOutbox(root)
            ident = queue.add(source, dict(chat=1, caption="hello", width=540, height=960, duration=8,
                                           markup={}, master="master.mp4"), now=100)
            source.unlink()
            restored = PreviewOutbox(root)
            self.assertEqual(restored.count(), 1)
            self.assertEqual(restored.due(now=129), [])
            first, = restored.due(now=130)
            self.assertEqual(first["payload"]["caption"], "hello")
            self.assertEqual(restored.path(ident).read_bytes(), b"fixture video")
            restored.defer(ident, first["attempts"], now=130)
            self.assertEqual(restored.due(now=159), [])
            self.assertEqual(restored.due(now=160)[0]["attempts"], 1)
            restored.complete(ident)
            self.assertEqual(restored.count(), 0)
            self.assertFalse(restored.path(ident).exists())

    def test_invalid_identifier_and_failed_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            queue = PreviewOutbox(folder)
            with self.assertRaises(ValueError):
                queue.path("../../other")
            with self.assertRaises(OSError):
                queue.add(Path(folder) / "missing.mp4", dict(chat=1, caption="", width=540, height=960,
                                                              duration=8, markup={}, master="master.mp4"))
            self.assertEqual(queue.count(), 0)


class BotOutboxTests(unittest.TestCase):
    def test_failed_upload_retries_after_restart_without_rerender(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.mp4"
            source.write_bytes(b"original preview")
            bot = editor.Bot.__new__(editor.Bot)
            bot.outbox = PreviewOutbox(root)
            bot.is_allowed = lambda *args: True
            bot.call = mock.Mock(return_value=None)
            bot.send = mock.Mock()
            markup = dict(inline_keyboard=[])
            self.assertFalse(bot.send_preview(1, source, "caption", 540, 960, 8, markup, "master.mp4"))
            self.assertEqual(bot.outbox.count(), 1)
            source.unlink()
            bot.outbox = PreviewOutbox(root)
            calls = []
            def upload(method, files, **kwargs):
                calls.append((method, files["video"][1].read(), kwargs))
                return {"message_id": 1}
            bot.call = mock.Mock(side_effect=upload)
            bot.retry_deliveries(now=10**12)
            self.assertEqual(bot.outbox.count(), 0)
            self.assertEqual(calls[0][0:2], ("sendVideo", b"original preview"))
            self.assertEqual((calls[0][2]["caption"], calls[0][2]["width"], calls[0][2]["height"]),
                             ("caption", 540, 960))

    def test_corrupt_pending_metadata_does_not_block_other_previews(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.mp4"
            source.write_bytes(b"preview")
            bot = editor.Bot.__new__(editor.Bot)
            bot.outbox = PreviewOutbox(root)
            bot.is_allowed = lambda *args: True
            bot.call = mock.Mock(return_value=None)
            bot.send = mock.Mock()
            bot.send_preview(1, source, "caption", 540, 960, 8, {}, "master.mp4")
            with closing(sqlite3.connect(bot.outbox.db)) as db, db:
                db.execute("INSERT INTO previews VALUES (?,?,?,?)", ("a"*32, "{", 0, 0))
            bot.call = mock.Mock(return_value={"message_id": 1})
            bot.retry_deliveries(now=10**12)
            self.assertEqual(bot.call.call_count, 1)
            self.assertEqual(bot.outbox.count(), 1)

    def test_retry_does_not_send_to_a_revoked_recipient(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.mp4"
            source.write_bytes(b"preview")
            bot = editor.Bot.__new__(editor.Bot)
            bot.outbox = PreviewOutbox(root)
            bot.is_allowed = lambda *args: False
            bot.call = mock.Mock(return_value=None)
            bot.send = mock.Mock()
            bot.send_preview(1, source, "caption", 540, 960, 8, {}, "master.mp4")
            bot.call.reset_mock()
            bot.retry_deliveries(now=10**12)
            bot.call.assert_not_called()
            self.assertEqual(bot.outbox.count(), 1)

    def test_repeated_failure_and_missing_file_are_deferred(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.mp4"
            source.write_bytes(b"preview")
            bot = editor.Bot.__new__(editor.Bot)
            bot.outbox = PreviewOutbox(root)
            bot.is_allowed = lambda *args: True
            bot.call = mock.Mock(return_value=None)
            bot.send = mock.Mock()
            bot.send_preview(1, source, "caption", 540, 960, 8, {}, "master.mp4")
            future = 10**12
            item, = bot.outbox.due(now=future)
            bot.retry_deliveries(now=future)
            self.assertEqual(bot.outbox.due(now=future), [])
            bot.outbox.path(item["id"]).unlink()
            bot.retry_deliveries(now=future+31)
            self.assertEqual(bot.outbox.count(), 1)
            self.assertEqual(bot.outbox.due(now=future+31), [])


if __name__ == "__main__":
    unittest.main()
