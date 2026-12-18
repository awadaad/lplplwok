import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from evaluation.blind import pack,freeze,fingerprint,tally


class ReviewTests(unittest.TestCase):
    def test_blind_assignment_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'footage').mkdir()
            (root/'tuning').mkdir()
            (root/'brief.txt').write_text('Speed test')
            (root/'music.wav').write_bytes(b'music')
            source=root/'footage'/'one.mp4'
            source.write_bytes(b'held')
            (root/'tuning'/'a.mp4').write_bytes(b'held')
            with self.assertRaises(ValueError):
                freeze(root,root/'tuning')
            source.write_bytes(b'distinct')
            with contextlib.redirect_stdout(io.StringIO()):
                freeze(root,root/'tuning')
            out=root/'pack'
            with self.assertRaises(FileNotFoundError):
                pack(root,out,6,True)
            for name in ['baseline','human','challenger']:
                (root/(name+'.mp4')).write_bytes(name.encode())
                (root/(name+'.sha256')).write_text(fingerprint(root/'frozen.json'))
            def stub(cmd,check):
                Path(cmd[-1]).write_bytes(b'neutral')
            with patch('evaluation.blind.playback_filters',return_value=[]), patch('evaluation.blind.subprocess.run',side_effect=stub):
                pack(root,out,6,True)
            key=out/'private.json'
            rows=json.loads(key.read_text())['assignments']
            self.assertEqual(len({tuple(order.values()) for order in rows.values()}),6)
            for code in rows:
                page=(out/code/'index.html').read_text()
                self.assertNotIn('challenger',page)
                vote=dict(overall='A',hook='tie',flow='B',sync='C')
                (root/(code+'.json')).write_text(json.dumps(vote))
            counts=tally(key,root)['preferences']
            self.assertEqual(counts['hook']['tie'],6)
            self.assertEqual(counts['overall']['human'],2)
            source.write_bytes(b'tampered')
            with self.assertRaises(ValueError):
                pack(root,root/'again',6,True)
