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

    def test_music_words_have_boundaries(self):
        from studio.picker import direction
        for name in ('Carla', 'Photography', 'Rockwell', 'Sadie'):
            self.assertEqual(direction(name,.4,None,[]), direction('unknown',.4,None,[]))
        self.assertGreater(direction('hard edit',.1,None,[])['energy'],
                           direction('smooth edit',.9,None,[])['energy'])
        self.assertIn('hip hop', direction('unknown rap',.3,None,[])['genres'])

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


class SongSelection(unittest.TestCase):
    def setUp(self):
        import editor_ai
        self.e = editor_ai

    def test_from(self):
        for suffix in ('from 1:05.125','start at 65.125s','from 65,125 seconds'):
            name, rest = self.e.person_from_text('Driver 12s song: Artist - Track '+suffix)
            self.assertEqual(name,'Driver')
            opts = self.e.parse_opts(rest)
            self.assertEqual((opts['length'],opts['song'],opts['song_at']),(12,'Artist - Track',65.125))
        for bad in ('from 1:60','from 1:02.1039','from -3s','from 1s from 2s'):
            with self.assertRaises(self.e.UserError):
                self.e.song_at(bad)
        for word,mode in [('best part','best'),('from the start','start')]:
            name, rest = self.e.person_from_text('Driver '+word)
            self.assertEqual(name,'Driver')
            self.assertEqual(self.e.parse_opts(rest)['song_from'],mode)

    def test_saved(self):
        e=self.e
        bot=e.Bot.__new__(e.Bot)
        bot.cfg={'chats':{}}
        bot.is_allowed=lambda *a:True
        bot.send=lambda *a:None
        bot.pending_opts={}
        def send(text):
            bot.handle({'text':text,'chat':{'id':1},'from':{'id':1}})
        with patch.object(e,'save_cfg'):
            send('/song Artist - Song from 1:02.347')
            cfg=bot.chat_cfg(1)
            self.assertEqual((cfg['song'],cfg['song_at']),('Artist - Song',62.347))
            send('/song Artist - Song from 1:70')
            self.assertEqual(cfg['song_at'],62.347)
            send('/nomusic')
            self.assertNotIn('song_at',cfg)

    def test_fixed(self):
        import numpy as np
        e=self.e
        m=dict(dur=12.,beats_abs=np.array([3.,3.5,4.]),strength_abs=np.ones(3))
        for sec in (0.,3.129,3.499,6.):
            e.user_song_window(m,6,dict(song_from='time',song_at=sec))
            e.set_music_window(m,6,2)
            self.assertEqual(round(m['start']*48000),round(sec*48000))
        with self.assertRaises(e.UserError):
            e.user_song_window(m,6,dict(song_from='time',song_at=6.001))

    def test_hooks(self):
        import numpy as np
        from studio import sections
        e=self.e
        env=np.ones(int(e.AM_HZ*40))
        m=dict(dur=40,beats_abs=np.arange(0,40,.5),downbeats_abs=np.arange(0,40,2),
               acc=dict(energy=env,pause=0*env,vocal=0*env))
        self.assertEqual(e.song_sections(m,8)[0]['start'],0)
        lines=[(10,'our victory is here'),(18,'fading into dawn'),(30,'our victory is here')]
        m['context']=sections.evidence(lines,[10.1,10.3],40,'victory',lambda _:dict(ids=[0,999,-1]))
        best=e.song_sections(m,8)[0]
        self.assertEqual(best['start'],10)
        for why in ('aligned reference','brief match','local lyric choice','repeated lyric'):
            self.assertIn(why,best['why'])
        self.assertFalse(sections.evidence([(0,'a single line')],[],10,'',lambda _:dict(ids=[-1,True,45]))['hooks'])
