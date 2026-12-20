"""Generated music, real decoding and scoring, no live services."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from studio import picker, score


class Picker(unittest.TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ,EDITOR_DATA=str(self.home)))

    def test_license_before_download(self):
        for license in ('','https://creativecommons.org/licenses/by-nc/4.0/'):
            data={'metadata':dict(identifier='track',mediatype='audio',licenseurl=license)}
            with patch.object(picker,'request',return_value=json.dumps(data).encode()) as get:
                self.assertIsNone(picker.download({'identifier':'track'},self.home,99))
                get.assert_called_once()
        with self.assertRaises(ValueError):
            picker.request('https://archive.org.example.com/file',100,1e15)

    def test_reference_direction_and_replay(self):
        fast=picker.direction('football',.8,None,[dict(channels=4,newest_days=2,title='New techno track')])
        slow=picker.direction('emotional',.1,None,[])
        self.assertIn('techno',fast['genres'])
        self.assertGreater(fast['bpm'],slow['bpm'])
        items=[(bpm,dict(title=str(bpm),id=str(bpm))) for bpm in (88,141)]
        def rank(profile,recent):
            return picker.audition(items,profile,[],8,recent,
                lambda bpm,L:dict(bpm=bpm,dur=30,rms=[-12]),
                lambda *args:(1.6,dict(start=6,why='phrase')),None)[1]['id']
        self.assertEqual(rank(fast,[]),'141')
        self.assertEqual(rank(slow,[]),'88')
        self.assertEqual(rank(fast,['141']),'88')

    def test_openverse_license_and_dedup(self):
        p=dict(genres=['ambient'])
        row=dict(category='music',license='cc0',license_url=picker.CC0,id='a'*36,
                 title='Calm',url='https://cdn.freesound.org/demo.mp3')
        with patch.object(picker,'request',side_effect=[
                json.dumps(dict(results=[dict(row,license='by'),row])).encode(),b'fixture']) as req:
            self.assertEqual(len(list(picker.openverse(p,self.home,100))),1)
            self.assertEqual(req.call_count,2)

    def test_catalog_mp3_selection_and_offline_cache(self):
        import editor_ai as editor
        path=score.compose(self.home,'fast',16)
        raw=subprocess.check_output(['ffmpeg','-loglevel','error','-i',str(path),'-f','mp3','-'])
        entry=dict(identifier='sample',mediatype='audio',licenseurl=picker.CC0,
                   subject='phonk',title='Demo')
        meta=dict(metadata=entry,files=[dict(name='Demo.mp3',size=len(raw),
                                               sha1=hashlib.sha1(raw).hexdigest())])
        def request(url,*args,**kwargs):
            if 'advancedsearch' in url:
                return json.dumps(dict(response=dict(docs=[entry]))).encode()
            if '/metadata/' in url:
                return json.dumps(meta).encode()
            if '/download/' in url:
                return raw
            return b'{"results":[]}'
        def pick(online):
            return picker.pick(self.home,self.home,'fast football',.8,None,[],6,[],online,
                               editor.prepare_music,editor.track_fit,None,lambda *_:None,1)
        with patch.object(picker,'request',side_effect=request):
            mus,sound=pick(True)
        self.assertEqual(sound['title'],'Demo')
        self.assertEqual(sound['id'],hashlib.sha256(raw).hexdigest())
        self.assertTrue(0<=sound['section']<=mus['dur']-6+.01)
        with patch.object(picker,'request',side_effect=AssertionError):
            self.assertEqual(pick(False)[1]['id'],sound['id'])
            (self.home/'cc0_music'/(sound['id']+'.mp3')).write_bytes(b'changed')
            with patch.dict(os.environ,EDITOR_ORIGINAL_SCORE='0'):
                self.assertEqual(pick(False),(None,None))
