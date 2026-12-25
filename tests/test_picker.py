"""Authorized existing recording selection using nonmusical calibration fixtures."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from studio import picker


class Picker(unittest.TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ,EDITOR_DATA=str(self.home)))

    def test_named_exact_and_ambiguous_never_download(self):
        library=self.home/"music-library"; library.mkdir()
        (library/"Artist - Track.wav").write_bytes(b"recording a")
        (library/"Artist - Track slowed.wav").write_bytes(b"recording b")
        self.assertEqual(picker.exact_named(library,"Artist - Track")[0].name,"Artist - Track.wav")
        self.assertIsNone(picker.exact_named(library,"Artist - Track remix"))
        other=library/"another.wav";other.write_bytes(b"other")
        other.with_suffix(".wav.json").write_text(json.dumps(dict(title="Track",artist="Artist")))
        with self.assertRaisesRegex(ValueError,"Multiple recordings"):
            picker.exact_named(library,"Artist - Track")

    def test_reference_direction_and_replay(self):
        fast=picker.direction('football',.8,None,[dict(channels=4,newest_days=2,title='New techno track')])
        slow=picker.direction('emotional',.1,None,[])
        self.assertIn('techno',fast['genres'])
        self.assertGreater(fast['bpm'],slow['bpm'])
        items=[(bpm,dict(title=str(bpm),id=str(bpm))) for bpm in (88,141)]
        def rank(profile,recent):
            return picker.audition(items,profile,[],8,recent,
                lambda bpm,L:dict(bpm=bpm,dur=30,rms=[-12]*60),
                lambda *args:(1.6,dict(start=6,why='phrase')),None)[1]['id']
        self.assertEqual(rank(fast,[]),'141')
        self.assertEqual(rank(slow,[]),'88')
        self.assertEqual(rank(fast,['141']),'88')

    def test_loud_intro_cannot_qualify_an_unrelated_silent_excerpt(self):
        items=[(k, dict(title=k,id=k)) for k in ('silent', 'sparse')]
        def measured(k, seconds):
            # Eight seconds; selection [2.25, 5.25). Its boundary bins also
            # include samples OUTSIDE the excerpt, so do not qualify it.
            rms=[-12.]*5+[-98.]*5+[-10.]*6
            if k == 'sparse':
                rms[7] = -35.  # one genuine audible bin inside a quiet build
            return dict(rms=rms,dur=8.,bpm=110,k=k)
        fit=lambda m,*a: (9. if m['k']=='silent' else .5, dict(start=2.25,why='phrase'))
        profile=dict(genres=[],energy=.3,bpm=110)
        _,selected=picker.audition(items,profile,[],3.,[],measured,fit,None)
        self.assertEqual(selected['id'],'sparse')
        self.assertIn('no audible excerpt',selected['auditions'][0]['status'])
        self.assertEqual(selected['section'],2.25)
        self.assertEqual(picker.audition(items[:1],profile,[],3.,[],measured,fit,None),(None,None))

    def test_rescue_an_audible_phrase_from_the_same_authorized_candidate(self):
        import numpy as np
        import editor_ai as e
        from studio import sections
        dur=12
        phrase=6.
        hits=np.arange(0,dur,.5)
        energy=np.ones(dur*int(e.AM_HZ))
        mus=dict(dur=dur,bpm=120,beats_abs=hits,downbeats_abs=hits[::4],
                 phrases_abs=np.array([0.,phrase]),rms=[-99.]*12+[-28.]*4+[-99.]*8,
                 acc=dict(energy=energy,vocal=energy*0,pause=energy*0),
                 context=sections.evidence([(0.,'opening hook')],[0.],dur,'opening hook',lambda _:None))
        profile=dict(genres=[],energy=.4,bpm=120)
        # Reproduce the previous top preference; the alternate is a real
        # candidate from song_sections, not an invented timestamp or recording.
        _,old=e.track_fit(mus,2.,.4)
        self.assertEqual(old['start'],0.)
        _,result=picker.audition([('one',dict(title='local',id='one'))],profile,[],2.,[],
                                  lambda *a:mus,e.track_fit,None)
        self.assertEqual((result['id'],result['section']),('one',phrase))
        self.assertIn('phrase start',result['why'])

    def test_rms_backed_alternate_when_structural_candidates_miss_real_window(self):
        # Actual automatic picker/scorer/section clock, numeric analyzer
        # evidence only. No sound is created or accessed.
        import numpy as np
        import editor_ai as e
        library=self.home/"music-library";library.mkdir()
        path=library/"ambient-phonk-fixture.wav";path.write_bytes(b"authorized fixture identity")
        def analyzed(metered=False,with_acc=True):
            duration=20.;t=np.arange(round(duration*e.AM_HZ))/e.AM_HZ
            energy=np.where((t>=8.)&(t<16.),.55,.05)
            rms=np.full(round(duration*2),-99.)
            rms[16:32]=-23.
            beats=np.arange(0.,duration,.5)
            strength=np.zeros(len(beats))
            if metered:strength[(beats>=8.)&(beats<16.)]=.9
            return dict(path=str(path),dur=duration,bpm=120.,period=.5,
                beats_abs=beats,strength_abs=strength,
                phrases_abs=np.array([]),downbeats_abs=np.array([]),
                drop_abs=None,rms=rms,
                acc=dict(energy=energy,vocal=energy*0,pause=(energy<.1).astype(float)) if with_acc else None)
        base=analyzed()
        self.assertEqual(e.song_sections(base,6.)[0]["start"],0.)
        self.assertFalse(picker.audible_excerpt(base,0.,6.))
        self.assertTrue(picker.audible_excerpt(base,8.,6.))
        for label,metered,with_acc,pace,shot,expected in (
                ('calm unmetered',False,True,'slow',1.5,True),
                ('no accent map',False,False,'slow',1.5,True),
                ('hard unmetered',False,True,'fast',.25,False),
                ('required meter',False,True,'slow',1.5,False),
                ('hard with measured beat evidence',True,True,'fast',.25,True)):
            with self.subTest(label=label),patch.dict(os.environ,EDITOR_MUSIC_LIBRARY=str(library)), \
                 patch.object(e,'CACHE',self.home), \
                 patch.object(e,'research_tracks',return_value=dict(candidates=[])), \
                 patch.object(e,'prepare_music',return_value=analyzed(metered,with_acc)):
                mus,sound=e.automatic_music(dict(inspire=False,pace=pace,
                    style_profile='metered-model' if label=='required meter' else None),'ambient',
                    dict(_category='other',shot=shot),[dict(motion=np.full(10,1.))],None,6.,
                    self.home,1,lambda *a,**kw:None)
                if not expected:
                    self.assertIsNone(sound)
                    continue
                self.assertIsNotNone(sound,"A real measured later window was never considered")
                self.assertEqual(sound['id'],hashlib.sha256(path.read_bytes()).hexdigest())
                self.assertEqual((sound['section'],mus['start'],mus['L']),(8.,8.,6.))
                self.assertEqual(sound['section_evidence'],'rms-backed')
                self.assertEqual(sound['fit_confidence'],'low')
                self.assertEqual(sound['metered'],metered)
                self.assertTrue(picker.audible_excerpt(mus,8.,6.))
                self.assertEqual(mus['drop'],None)
                self.assertFalse(len(mus['phrases']))
                self.assertFalse(len(mus['downbeats']))
                self.assertEqual(len(mus['beats']),12 if metered else 0)
                self.assertEqual(sound['bpm'],120 if metered else None)
                self.assertTrue(mus['fixed'])
                e.set_music_window(mus,6.,2.)
                self.assertEqual(mus['start'],8.)
                self.assertEqual(len(mus['beats']),12 if metered else 0)
                # The soundtrack lock for another candidate restores the
                # same RMS-only timing evidence with the exact source start.
                other=analyzed(metered,with_acc)
                e.apply_ranked_music_window(other,6.,sound['section'],sound)
                self.assertEqual(other['start'],8.)
                self.assertEqual(len(other['beats']),12 if metered else 0)
                bad=analyzed(metered,with_acc)
                # A different measured window still exists, but admitting
                # it here would silently change the locked source excerpt.
                bad['rms'][:]=-99.
                bad['rms'][24:40]=-23.
                self.assertIsNotNone(picker.rms_backed_window(bad,6.))
                with self.assertRaisesRegex(e.UserError,'fixed RMS-backed'):
                    e.apply_ranked_music_window(bad,6.,sound['section'],sound)
                self.assertNotIn('start',bad)
                if metered:
                    bad_strength=analyzed(metered,with_acc)
                    bad_strength['strength_abs'][:]=0.
                    with self.assertRaisesRegex(e.UserError,'measured beat support'):
                        e.apply_ranked_music_window(bad_strength,6.,sound['section'],sound)
                    self.assertNotIn('start',bad_strength)
        named=analyzed()
        e.user_song_window(named,6.,dict(song_from='time',song_at=4.125))
        self.assertEqual(named['start'],4.125)
        self.assertNotIn('_rms_only_excerpt',named)

    def test_timed_rms_alternate_considers_later_measured_beat_window(self):
        # Both intervals have complete numeric RMS evidence, but only
        # the later one has genuinely supported onset-strength pairs.
        # No audio or protected recording is accessed or generated.
        import numpy as np
        import editor_ai as e
        library=self.home/"music-library";library.mkdir()
        path=library/"local-fixture.wav";path.write_bytes(b"authorized fixture identity")
        def analyzed(support=True,quiet_bin=False):
            duration=30.
            rms=np.full(int(duration*2),-99.)
            rms[16:28]=-23.;rms[40:52]=-23.
            if quiet_bin:rms[45]=-99.
            beats=np.arange(0.,duration,.5);strength=np.zeros(len(beats))
            if support:strength[(beats>=20.)&(beats<26.)]=.9
            return dict(path=str(path),dur=duration,bpm=120.,period=.5,
                beats_abs=beats,strength_abs=strength,
                phrases_abs=np.array([]),downbeats_abs=np.array([]),
                drop_abs=None,rms=rms,acc=None)
        base=analyzed()
        self.assertEqual(e.song_sections(base,6.)[0]["start"],0.)
        self.assertFalse(picker.audible_excerpt(base,0.,6.))
        self.assertEqual(picker.rms_backed_window(base,6.)["start"],8.)
        self.assertFalse(picker.measured_beat_support(base,8.,6.))
        self.assertTrue(picker.measured_beat_support(base,20.,6.))
        for label,pace,shot,require,support,expected in (
                ('calm','slow',1.5,False,True,8.),
                ('hard energy','fast',1.5,False,True,20.),
                ('rapid cut rate','slow',.25,False,True,20.),
                ('explicit meter','slow',1.5,True,True,20.),
                ('hard without measured beat','fast',.25,False,False,None)):
            for quiet_bin in (False,True):
                with self.subTest(label=label,quiet_bin=quiet_bin),patch.dict(os.environ,EDITOR_MUSIC_LIBRARY=str(library)), \
                     patch.object(e,'CACHE',self.home), \
                     patch.object(e,'research_tracks',return_value=dict(candidates=[])), \
                     patch.object(e,'prepare_music',return_value=analyzed(support,quiet_bin)):
                    mus,sound=e.automatic_music(dict(inspire=False,pace=pace,
                        style_profile='metered-model' if require else None),'ambient',
                        dict(_category='other',shot=shot),[dict(motion=np.full(10,1.))],None,6.,
                        self.home,1,lambda *a,**kw:None)
                    if expected is None:
                        self.assertIsNone(sound)
                        continue
                    self.assertIsNotNone(sound)
                    self.assertEqual((sound['section'],mus['start'],mus['L']),(expected,expected,6.))
                    self.assertEqual(sound['id'],hashlib.sha256(path.read_bytes()).hexdigest())
                    self.assertEqual(sound['metered'],expected==20.)
                    self.assertEqual(sound['fit_confidence'],'low')
                    self.assertEqual(sound['bpm'],120 if expected==20. else None)
                    self.assertEqual(sound['section_evidence'],'rms-backed')
                    self.assertIsNone(mus['drop'])
                    self.assertFalse(len(mus['phrases']))
                    self.assertFalse(len(mus['downbeats']))
                    self.assertEqual(len(mus['beats']),12 if expected==20. else 0)
                    self.assertTrue(mus['fixed'])
                    restored=analyzed(support,quiet_bin)
                    e.apply_ranked_music_window(restored,6.,sound['section'],sound)
                    self.assertEqual(restored['start'],expected)
        named=analyzed()
        e.user_song_window(named,6.,dict(song_from='time',song_at=4.125))
        self.assertEqual(named['start'],4.125)
        self.assertNotIn('_rms_only_excerpt',named)

    def test_named_best_part_rescues_same_recording_without_overriding_explicit_time(self):
        import numpy as np
        import editor_ai as e
        from studio import sections
        library=self.home/"music-library";library.mkdir()
        path=library/"local-fixture.wav";path.write_bytes(b"authorized fixture identity")
        with patch.dict(os.environ,EDITOR_MUSIC_LIBRARY=str(library)):
            named=e.fetch_song('local-fixture')
        self.assertEqual(named['id'],hashlib.sha256(path.read_bytes()).hexdigest())
        def analyzed(metered=False,with_acc=False):
            duration=20.;rms=np.full(int(duration*2),-99.)
            rms[16:32]=-23.
            beats=np.arange(0.,duration,.5);strength=np.zeros(len(beats))
            if metered:strength[(beats>=8.)&(beats<16.)]=.9
            energy=np.ones(round(duration*e.AM_HZ))
            return dict(path=str(path),dur=duration,bpm=120.,period=.5,
                beats_abs=beats,strength_abs=strength,
                drop_abs=None,phrases_abs=np.array([]),downbeats_abs=np.array([]),rms=rms,
                acc=dict(energy=energy,vocal=energy*0,pause=energy*0) if with_acc else None)
        for metered in (False,True):
            for with_acc in (False,True):
                with self.subTest(metered=metered,with_acc=with_acc):
                    mus=analyzed(metered,with_acc);sound=dict(named)
                    self.assertEqual(e.song_sections(mus,6.)[0]['start'],0.)
                    self.assertFalse(picker.audible_excerpt(mus,0.,6.))
                    e.user_song_window(mus,6.,dict(song_from='best'),sound)
                    self.assertEqual((mus['start'],mus['L']),(8.,6.))
                    self.assertTrue(picker.audible_excerpt(mus,8.,6.))
                    self.assertEqual(sound['id'],named['id'])
                    self.assertEqual(sound['path'],named['path'])
                    self.assertEqual(sound['section'],8.)
                    self.assertEqual(sound['section_evidence'],'rms-backed')
                    self.assertEqual(sound['fit_confidence'],'low')
                    self.assertEqual(sound['metered'],metered)
                    self.assertEqual(sound['bpm'],120 if metered else None)
                    self.assertTrue(mus['fixed'])
                    self.assertTrue(mus['user_song'])
                    self.assertIsNone(mus['drop'])
                    self.assertFalse(len(mus['phrases']))
                    self.assertFalse(len(mus['downbeats']))
                    self.assertEqual(len(mus['beats']),12 if metered else 0)
                    replay=analyzed(metered,with_acc)
                    e.apply_ranked_music_window(replay,6.,sound['section'],sound)
                    self.assertEqual(replay['start'],8.)
                    self.assertEqual(len(replay['beats']),12 if metered else 0)
                    stale=analyzed(metered,with_acc);stale['rms'][:]=-99.;stale['rms'][24:40]=-23.
                    self.assertIsNotNone(picker.rms_backed_window(stale,6.))
                    with self.assertRaisesRegex(e.UserError,'fixed RMS-backed'):
                        e.apply_ranked_music_window(stale,6.,sound['section'],sound)
                    # Explicit selection on the same analysis must clear
                    # the prior fallback receipt, never relocate a lock.
                    e.user_song_window(mus,6.,dict(song_from='time',song_at=4.125),sound)
                    self.assertEqual(mus['start'],4.125)
                    self.assertNotIn('_rms_only_excerpt',mus)
                    self.assertNotIn('section_evidence',sound)
                    self.assertEqual(sound['id'],named['id'])
        expected_start=analyzed();e.user_song_window(expected_start,6.,dict(song_from='start'))
        self.assertEqual(expected_start['start'],0.)
        self.assertFalse(picker.audible_excerpt(expected_start,0.,6.))
        self.assertNotIn('_rms_only_excerpt',expected_start)
        # Keep a measured quiet introduction rather than relocating it
        # merely because later audio is louder.
        quiet=analyzed();quiet['rms'][5]=-50.
        e.user_song_window(quiet,6.,{},dict(named))
        self.assertEqual(quiet['start'],0.)
        self.assertNotIn('_rms_only_excerpt',quiet)
        # A legal measured structural alternate remains first choice.
        dur=12;energy=np.ones(dur*int(e.AM_HZ));hits=np.arange(0,dur,.5)
        structural=dict(dur=dur,bpm=120,beats_abs=hits,strength_abs=np.ones(len(hits)),
            downbeats_abs=hits[::4],phrases_abs=np.array([0.,6.]),drop_abs=None,
            rms=[-99.]*12+[-28.]*4+[-99.]*8,
            acc=dict(energy=energy,vocal=energy*0,pause=energy*0),
            context=sections.evidence([(0.,'opening hook')],[0.],dur,'opening hook',lambda _:None))
        self.assertEqual(e.song_sections(structural,2.)[0]['start'],0.)
        e.user_song_window(structural,2.,{},dict(named))
        self.assertEqual(structural['start'],6.)
        self.assertNotIn('_rms_only_excerpt',structural)
        # No recommendation from an isolated peak or missing measurements.
        for rms in ([-99.]*40,[-99.]*16+[-20.]+[-99.]*23,[]):
            bad=analyzed();bad['rms']=rms
            with self.assertRaisesRegex(e.UserError,'No verified audible best-part window'):
                e.user_song_window(bad,6.,{},dict(named))
        short=analyzed();short.update(dur=4.,rms=[-23.]*8)
        e.user_song_window(short,6.,{},dict(named))
        self.assertEqual((short['start'],short['L']),(0.,4.))

    def test_named_best_actual_render_and_locked_replay_use_same_evidence(self):
        import editor_ai as e
        import numpy as np
        from unittest.mock import Mock
        source=self.home/'source.mp4';source.write_bytes(b'placeholder local video metadata')
        library=self.home/'music-library';library.mkdir()
        recording=library/'local-fixture.wav';recording.write_bytes(b'authorized fixture identity')
        def metadata(valid=True):
            beats=np.arange(0.,20.,.5)
            return dict(path=str(recording),dur=20.,period=.5,bpm=120.,beats_abs=beats,
                strength_abs=np.zeros(len(beats)),rms=([-99.]*16+[-23.]*16+[-99.]*8 if valid else [-99.]*40),
                drop_abs=None,phrases_abs=np.array([]),downbeats_abs=np.array([]),
                sections_abs=[],acc=None)
        info=dict(has_video=True,has_audio=False,duration=15.,w=640,h=480,fps=30.)
        analysis=dict(dur=15.,words=[],sents=[],lang=None,motion=np.zeros(4))
        opts=dict(ai=False,inspire=False,mode='montage',length=6.,pace='normal',song='local-fixture')
        with patch.dict(os.environ,EDITOR_MUSIC_LIBRARY=str(library)), \
             patch.multiple(e,AI_MODE='off',set_format=Mock(),media_info=Mock(return_value=info),
                analyze=Mock(return_value=analysis),local_brief=Mock(return_value={}),
                reference_style=Mock(return_value=None),subject_evidence=Mock(return_value=('other','fixture')),
                make_style=Mock(return_value=dict(shot=.5,slowmo=False)),
                choose_edit_style=Mock(return_value='fixture'),
                automatic_music=Mock(side_effect=AssertionError('unexpected replacement soundtrack')),
                prepare_music=Mock(side_effect=lambda *a,**kw:metadata())),patch.dict(e.AI,{'ok':False}), \
             patch.dict(e.AUDIO_EXTRAS), \
             patch.object(e,'plan_montage',side_effect=e.UserError('controlled planning stop')) as planner:
            locked=e.fetch_song('local-fixture')
            e.user_song_window(metadata(),6.,opts,locked)
            with self.assertRaisesRegex(e.UserError,'controlled planning stop'):
                e.render_candidate([str(source)],opts,None,self.home/'first')
            first=planner.call_args.args[3]
            self.assertEqual((first['start'],first['L']),(8.,6.))
            self.assertTrue(first['_unmetered_excerpt'])
            self.assertFalse(len(first['beats']))
            self.assertIsNone(first['drop'])
            with self.assertRaisesRegex(e.UserError,'controlled planning stop'):
                e.render_candidate([str(source)],dict(opts,_locked_start=8.,_locked_sound=locked),
                                   None,self.home/'locked',music_path=str(recording))
            replay=planner.call_args.args[3]
            self.assertEqual((replay['start'],replay['L']),(8.,6.))
            self.assertTrue(replay['_unmetered_excerpt'])
            self.assertFalse(len(replay['beats']))
            self.assertIsNone(replay['drop'])
            calls=planner.call_count
            e.prepare_music.side_effect=lambda *a,**kw:metadata(False)
            with self.assertRaisesRegex(e.UserError,'fixed RMS-backed'):
                e.render_candidate([str(source)],dict(opts,_locked_start=8.,_locked_sound=locked),
                                   None,self.home/'stale',music_path=str(recording))
            self.assertEqual(planner.call_count,calls)

    def test_rms_fallback_requires_real_contiguous_and_complete_bounded_evidence(self):
        import numpy as np
        # The existing structural candidate check can retain a quiet build.
        # Without timing/phrase evidence, RMS-only rescue needs more than
        # one isolated detectable bin or an unknown part of the recording.
        for rms in ([-99.]*16+[-20.]+[-99.]*23,
                    [-99.]*16+[-10.,-99.]*12,
                    [-99.]*16+[-20.]*4,
                    [-99.]*16+[-20.]*4+[-99.]*4+[-20.]*4+[-99.]*12,
                    [-99.]*16+[float('nan')]*12+[-99.]*12):
            with self.subTest(rms=rms[:3]):
                self.assertIsNone(picker.rms_backed_window(dict(dur=20.,rms=rms),6.))
        long=[-99.]*480+[-15.]*20
        self.assertIsNone(picker.rms_backed_window(dict(dur=250.,rms=long),6.))
        tail=dict(dur=12.25,rms=[-99.]*16+[-23.]*8)
        row=picker.rms_backed_window(tail,4.2)
        self.assertEqual(row['start'],8.)
        self.assertEqual(picker.rms_backed_window(tail,4.2,exact_start=8.),row)
        self.assertIsNone(picker.rms_backed_window(tail,4.2,exact_start=0.))
        for invalid in (-1.,8.5,8.+.000005,float('nan'),float('inf')):
            self.assertIsNone(picker.rms_backed_window(tail,4.2,exact_start=invalid))
        self.assertTrue(picker.audible_excerpt(tail,row['start'],4.2))
        self.assertLessEqual(round(row['start']*48000),int((tail['dur']-4.2)*48000+1e-6))
        for times,gain in (([0.,.5,1.,1.5],[1.]*4),([8.,8.5,9.,9.5],[0.]*4),
                           ([8.,8.,9.,9.5],[1.]*4),([8.,8.5,9.,9.5],[1.])):
            self.assertFalse(picker.measured_beat_support(dict(tail,beats_abs=times,strength_abs=gain),8.,4.2))
        self.assertTrue(picker.measured_beat_support(dict(tail,
            beats_abs=[8.,8.5,9.,9.5],strength_abs=[.9]*4),8.,4.2))

    def test_locked_rms_only_replay_plans_no_invented_grid(self):
        import editor_ai as e
        import numpy as np
        from unittest.mock import Mock
        source=self.home/'source.mp4';source.write_bytes(b'placeholder local video metadata')
        recording=self.home/'recording.wav';recording.write_bytes(b'placeholder local recording identity')
        beats=np.arange(0.,20.,.5)
        metadata=dict(path=str(recording),dur=20.,period=.5,bpm=120.,beats_abs=beats,
            strength_abs=np.zeros(len(beats)),rms=[-99.]*16+[-23.]*16+[-99.]*8,
            drop_abs=10.,phrases_abs=np.array([8.]),downbeats_abs=np.array([8.,10.]),
            sections_abs=[(8.,14.,'drop')])
        locked=dict(path=str(recording),title='fixture',source='authorized local library',
                    section=8.,section_evidence='rms-backed',metered=False,why='RMS-backed alternate')
        info=dict(has_video=True,has_audio=False,duration=15.,w=640,h=480,fps=30.)
        analysis=dict(dur=15.,words=[],sents=[],lang=None,motion=np.zeros(4))
        with patch.multiple(e,AI_MODE='off',set_format=Mock(),media_info=Mock(return_value=info),
                analyze=Mock(return_value=analysis),local_brief=Mock(return_value={}),
                reference_style=Mock(return_value=None),subject_evidence=Mock(return_value=('other','fixture')),
                make_style=Mock(return_value=dict(shot=.5,slowmo=False)),
                choose_edit_style=Mock(return_value='fixture'),
                automatic_music=Mock(side_effect=AssertionError('unexpected new soundtrack')),
                prepare_music=Mock(return_value=metadata)),patch.dict(e.AI,{'ok':False}), \
             patch.dict(e.AUDIO_EXTRAS), \
             patch.object(e,'plan_montage',side_effect=e.UserError('controlled planning stop')) as planner:
            with self.assertRaisesRegex(e.UserError,'controlled planning stop'):
                e.render_candidate([str(source)],dict(ai=False,inspire=False,mode='montage',
                    length=6.,pace='normal',_locked_start=8.,_locked_sound=locked),
                    None,self.home/'locked',music_path=str(recording))
        observed=planner.call_args.args[3]
        self.assertEqual((observed['start'],observed['L']),(8.,6.))
        self.assertTrue(observed['_unmetered_excerpt'])
        self.assertFalse(len(observed['beats']))
        self.assertFalse(len(observed['phrases']))
        self.assertIsNone(observed['drop'])
        self.assertEqual(observed['sections'],[])

    def test_invalid_or_unmeasured_excerpt_is_not_an_audition(self):
        for start,rms in ((4.,[-10.]*8),(-1.,[-10.]*8),(float('nan'),[-10.]*8),
                          (1.,[float('inf')]*8),(1.,[]),(1.,[[-10.]])):
            with self.subTest(start=start,rms=rms):
                self.assertFalse(picker.audible_excerpt(dict(dur=4.,rms=rms),start,2.))

    def test_music_words_have_boundaries(self):
        from studio.picker import direction
        for name in ('Carla', 'Photography', 'Rockwell', 'Sadie'):
            self.assertEqual(direction(name,.4,None,[]), direction('unknown',.4,None,[]))
        self.assertGreater(direction('hard edit',.1,None,[])['energy'],
                           direction('smooth edit',.9,None,[])['energy'])
        self.assertIn('hip hop', direction('unknown rap',.3,None,[])['genres'])

    def test_automatic_music_distinct_recordings_not_duplicate_file_slots(self):
        # Actual authorized-library indexing, byte fingerprints, direction,
        # excerpt scoring and committed source clock. Analyzer evidence is
        # numeric metadata for inert file placeholders, not audio.
        import numpy as np
        import editor_ai as e
        library=self.home/"music-library";library.mkdir()
        duplicate=b"one locally available recording identity"
        alternate=b"different locally available recording identity"
        for i in range(64):
            (library/f"phonk-copy-{i:03}.wav").write_bytes(duplicate)
        alternative=library/"zz-phonk-alternate.wav";alternative.write_bytes(alternate)
        old_id=hashlib.sha256(duplicate).hexdigest()
        new_id=hashlib.sha256(alternate).hexdigest()
        for case in ("unusable duplicate","recent duplicate"):
            with self.subTest(case=case):
                audited=[];audited_paths=[]
                def prepare(path,length,max_seconds=240):
                    path=Path(path);digest=hashlib.sha256(path.read_bytes()).hexdigest()
                    audited.append(digest);audited_paths.append(path)
                    dur=16.
                    t=np.arange(round(dur*e.AM_HZ))/e.AM_HZ
                    energy=np.where((t>=4.)&(t<12.),.9,.18)
                    rms=np.full(round(dur*2),-99.)
                    if digest==new_id or case=="recent duplicate":
                        rms[8:24]=-18.
                    beats=np.arange(0.,dur,.5)
                    return dict(path=str(path),dur=dur,bpm=120.,period=.5,
                        beats_abs=beats,strength_abs=np.full(len(beats),.9),
                        phrases_abs=np.array([0.,4.]),downbeats_abs=beats[::4],
                        drop_abs=6.,rms=rms,
                        acc=dict(energy=energy,vocal=energy*0,pause=(energy<.3).astype(float)))
                options=dict(inspire=False,pace='fast',
                             avoid_sounds=[old_id] if case=="recent duplicate" else [])
                with patch.dict(os.environ,EDITOR_MUSIC_LIBRARY=str(library)), \
                     patch.object(e,'research_tracks',return_value=dict(candidates=[])), \
                     patch.object(e,'prepare_music',side_effect=prepare), \
                     patch.object(e,'CACHE',self.home):
                    mus,sound=e.automatic_music(options,'football',dict(_category='football',shot=.4),
                        [dict(motion=np.full(10,4.8))],None,6.,self.home,1,lambda *a,**kw:None)
                self.assertIsNotNone(sound,"Alias slots hid a distinct local recording")
                self.assertEqual(sound['id'],new_id)
                self.assertEqual(Path(mus['path']),alternative)
                self.assertEqual(audited,[old_id,new_id])
                self.assertEqual(audited_paths,[library/"phonk-copy-000.wav",alternative])
                self.assertEqual(len(sound['auditions']),2)
                self.assertEqual(sum(r.get('selected',False) for r in sound['auditions']),1)
                self.assertEqual((sound['section'],mus['start'],mus['L'],mus['drop']),(4.,4.,6.,2.))
                self.assertTrue(mus['fixed'])
                np.testing.assert_array_equal(mus['beats'],np.arange(0.,6.,.5))
                self.assertTrue(picker.audible_excerpt(mus,sound['section'],6.))
                e.set_music_window(mus,6.,3.)
                self.assertEqual((mus['start'],mus['drop']),(4.,2.))
                if case=="unusable duplicate":
                    self.assertIn('no audible excerpt',sound['auditions'][0]['status'])
                else:
                    self.assertGreater(sound['auditions'][1]['score'],sound['auditions'][0]['score'])

    def test_distinct_budget_keeps_normal_order_and_backfills_fingerprint_failures(self):
        import random
        library=self.home/"music-library";library.mkdir()
        files=[]
        for i in range(30):
            p=library/f"track-{i:03}.wav";p.write_bytes(f"placeholder identity {i}".encode())
            files.append(p)
        real=picker.fingerprint
        for fail_first in (False,True):
            with self.subTest(fail_first=fail_first):
                calls=[]
                def fingerprint(path):
                    if fail_first and Path(path)==files[0]:
                        raise OSError("controlled unreadable file")
                    return real(path)
                def prepare(path,seconds):
                    calls.append(Path(path))
                    return dict(dur=12.,bpm=110.,rms=[-20.]*24)
                with patch.dict(os.environ,EDITOR_MUSIC_LIBRARY=str(library)), \
                     patch.object(picker,'fingerprint',side_effect=fingerprint):
                    _,sound=picker.pick(self.home,self.home,'neutral',.5,None,[],4.,[],False,
                        prepare,lambda *a:(1.,dict(start=3.,why='phrase')),None,lambda _:None,7)
                start=1 if fail_first else 0
                expected=files[start:start+12]
                rest=files[start+12:]
                random.Random(7).shuffle(rest)
                expected+=rest[:8]
                self.assertEqual(calls,expected)
                self.assertEqual(len(sound['auditions']),20)
                self.assertEqual([r['id'] for r in sound['auditions']],[real(p) for p in expected])
                self.assertEqual(sum(r.get('selected',False) for r in sound['auditions']),1)

    def test_alias_heavy_search_exhausts_distinct_options_without_fabricated_fallback(self):
        # Mock inventory/fingerprint model exact aliases at library scale;
        # no local track access or synthetic audio.
        rows=[(self.home/f"phonk-alias-{i}.wav",dict(title='phonk',tags=[],artist='')) for i in range(1000)]
        digest='a'*64;messages=[]
        with patch.object(picker,'inventory',return_value=rows), \
             patch.object(picker,'fingerprint',return_value=digest) as identify:
            def prepare(*args):
                return dict(dur=12.,bpm=110.,rms=[-99.]*24)
            from unittest.mock import Mock
            analyzed=Mock(side_effect=prepare)
            result=picker.pick(self.home,self.home,'football',.8,None,[],4.,[],False,
                analyzed,lambda *a:(1.,dict(start=3.,why='phrase')),None,messages.append,7)
            self.assertEqual(result,(None,None))
            self.assertEqual(identify.call_count,len(rows))
            self.assertEqual(analyzed.call_count,1)
            self.assertTrue(any('initial scan bound reached' in msg for msg in messages))
            self.assertTrue(any('exhausting 1000 indexed files and 1 distinct recording auditions' in msg for msg in messages))
        with patch.object(picker,'inventory',return_value=[]), \
             patch.object(picker,'fingerprint',side_effect=AssertionError('no authorized recordings')) as identify:
            self.assertEqual(picker.pick(self.home,self.home,'football',.8,None,[],4.,[],False,
                Mock(side_effect=AssertionError('no soundtrack')),lambda *a:None,None,lambda _:None,7),(None,None))
            identify.assert_not_called()

    def test_local_recording_selection_and_no_fabricated_fallback(self):
        import editor_ai as editor
        library=self.home/"music-library";library.mkdir()
        # Nonmusical calibration pulses exercise decode, selection and timing.
        pulse=library/"Fast diagnostic.wav"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i",
                        r"aevalsrc=0.25*sin(2*PI*120*t)*exp(-9*mod(t\,0.5)):s=48000:d=16",
                        "-ac","2",str(pulse)],check=True)
        other=library/"Ambient diagnostic.wav"
        subprocess.run(["ffmpeg","-v","error","-i",str(pulse),"-af","atempo=0.8",str(other)],check=True)
        (library/"duplicate.wav").write_bytes(pulse.read_bytes())
        def pick():
            return picker.pick(self.home,self.home,'fast football',.8,None,[],6,[],True,
                               editor.prepare_music,editor.track_fit,None,lambda *_:None,1)
        with patch.dict(os.environ,EDITOR_MUSIC_LIBRARY=str(library)):
            mus,sound=pick()
        self.assertEqual(sound["source"],"authorized local library")
        self.assertTrue(0<=sound["section"]<=mus["dur"]-6+.01)
        self.assertEqual(len(sound["auditions"]),2)
        self.assertEqual(sum(r.get("selected",False) for r in sound["auditions"]),1)
        with patch.dict(os.environ,EDITOR_MUSIC_LIBRARY=str(self.home/"missing")):
            self.assertEqual(pick(),(None,None))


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

    def test_exact_named_resolution_does_not_search_external_audio(self):
        e=self.e
        with tempfile.TemporaryDirectory() as td:
            library=Path(td)
            (library/"Artist - Song.wav").write_bytes(b"existing recording")
            with patch.dict(os.environ,EDITOR_MUSIC_LIBRARY=td),patch.object(e,"_search",side_effect=AssertionError):
                self.assertEqual(e.fetch_song("Artist - Song")["source"],"authorized local library")
                with self.assertRaises(e.UserError):
                    e.fetch_song("Artist - Missing")

    def test_remote_video_only_format_never_selects_muxed_audio(self):
        e=self.e
        self.assertEqual(e.REMOTE_VIDEO_FORMAT,"bv[height<=1080][acodec=none]/bv[acodec=none]")
        with tempfile.TemporaryDirectory() as td:
            url="https://example.test/clip"
            def transport(cmd,**kwargs):
                receipt=Path(cmd[cmd.index("--print-to-file")+2]);p=receipt.parent/"whole.mp4"
                p.write_bytes(b"inert receipt fixture")
                receipt.write_text("\t".join(map(json.dumps,[url,"fixtureID",str(p),"Title",None]))+"\n",encoding="utf-8")
                return type("Result",(),dict(returncode=0,stdout=b"",stderr=b""))()
            # This legacy format-selector regression mocks byte validation;
            # test_footage_download exercises the actual silent video checks.
            committed=str(Path(td)/"verified.mp4")
            with patch.object(e,"_ytdlp",return_value=["mock"]),patch.object(e,"sh",side_effect=transport) as sh, \
                 patch.object(e,"_remote_clip_proof",return_value=(8.,"a"*64,())), \
                 patch.object(e,"_remote_clip_commit",return_value=(committed,"a"*64)):
                self.assertEqual(e.download_link(url,td),(committed,"Title"))
            cmd=sh.call_args.args[0]
            self.assertEqual(cmd[cmd.index("-f")+1],e.REMOTE_VIDEO_FORMAT)
            self.assertEqual(cmd[cmd.index("--max-downloads")+1],"1")


class SourceExcerptSelection(unittest.TestCase):
    """Use analyzer features, not generated or decoded music."""

    def analyzed(self, duration, length, energy, boundary, drop=None):
        import numpy as np
        import editor_ai as editor
        beats = np.arange(0., duration, .5)
        n = round(duration*editor.AM_HZ)
        level = np.where(np.arange(n) < boundary*editor.AM_HZ, energy[0], energy[1])
        mus = dict(dur=duration, bpm=120., period=.5, path='local-video.mp4',
                   beats_abs=beats, strength_abs=np.linspace(.2, .95, len(beats)),
                   kinds_abs=np.array(['kick' if i%2==0 else 'snare' for i in range(len(beats))]),
                   downbeats_abs=beats[::4], phrases_abs=np.array([0., boundary]),
                   drop_abs=drop, rms=np.full(round(duration*2), -25.),
                   acc=dict(energy=level, vocal=level*0, pause=level*0))
        # Exactly the same initial section selection as prepare_music.
        editor.set_music_window(mus, length, 0.)
        return mus

    def test_scored_build_before_drop_is_the_excerpt_actually_selected(self):
        import numpy as np
        import editor_ai as editor
        mus = self.analyzed(16., 6., (.2, .45), 2., drop=2.)
        self.assertEqual((mus['start'], mus['drop']), (2., None))
        fit, wanted = editor.track_fit(mus, 6., .2)
        self.assertEqual(wanted['start'], 0.)
        self.assertIn('drop at 33%', wanted['why'])
        with patch.object(editor, 'prepare_music', return_value=mus) as prepare:
            actual, sound, report = editor.choose_music([('local-video.mp4', 'music in your video', 1)], 6., .2)
        prepare.assert_called_once_with('local-video.mp4', 6.)
        self.assertIs(actual, mus)
        self.assertEqual((actual['start'], actual['drop'], actual['L']), (0., 2., 6.))
        self.assertEqual((sound['section'], sound['section_reason']), (0., wanted['why']))
        self.assertEqual(report[0][2:], (fit, wanted['why']))
        np.testing.assert_array_equal(actual['beats'], np.arange(0., 6., .5))
        np.testing.assert_array_equal(actual['strength'], actual['strength_abs'][:12])
        # Later planner lead changes must not silently replace the ranked excerpt.
        editor.set_music_window(actual, 6., 0.9)
        self.assertEqual((actual['start'], actual['drop']), (0., 2.))

    def test_nonzero_winning_excerpt_and_relative_beat_metadata_match(self):
        import numpy as np
        import editor_ai as editor
        mus = self.analyzed(12., 4., (.85, .2), 6.)
        self.assertEqual(mus['start'], 0.)
        _, wanted = editor.track_fit(mus, 4., .2)
        self.assertEqual(wanted['start'], 4.)
        with patch.object(editor, 'prepare_music', return_value=mus):
            actual, sound, _ = editor.choose_music([('local-video.mp4', 'music in your video', 1)], 4., .2)
        self.assertEqual(round(actual['start']*editor.SR), 4*editor.SR)
        self.assertEqual(sound['section'], 4.)
        np.testing.assert_array_equal(actual['beats'], actual['beats_abs'][8:16]-4.)
        np.testing.assert_array_equal(actual['strength'], actual['strength_abs'][8:16])
        np.testing.assert_array_equal(actual['kinds'], actual['kinds_abs'][8:16])
        np.testing.assert_array_equal(actual['downbeats'], [0., 2.])
        np.testing.assert_array_equal(actual['phrases'], [2.])


class TailSectionBounds(unittest.TestCase):
    """Numeric analyzer features, no waveform or recording."""

    def analyzed(self):
        import numpy as np
        # Local bar speeds up before a measured drop at 6.1 s even though
        # the full-recording median interval remains 0.55 s. Snapping the
        # 3.9 s pre-drop estimate to 4.2 s exceeds the legal 4 s start limit.
        beats = np.r_[np.array([.1, .65, 1.2, 1.75, 2.3, 2.85, 3.4, 3.95,
                                4.2, 4.65, 5.1, 5.55, 6.1]), np.arange(6.65, 12., .55)]
        period = float(np.median(np.diff(beats)))
        ticks = np.arange(1200)
        energy = np.select([ticks < 420, ticks < 610], [.1, .45], default=.95)
        return dict(dur=12., period=period, bpm=60/period, beats_abs=beats,
                    strength_abs=np.linspace(.25, .95, len(beats)),
                    downbeats_abs=beats[::4], phrases_abs=np.array([0., 6.1]),
                    drop_abs=6.1, rms=np.array([-35.]*8+[-20.]*4+[-12.]*12),
                    acc=dict(energy=energy, vocal=energy*0, pause=energy*0))

    def test_tail_snap_does_not_rank_a_truncated_window(self):
        import warnings
        import numpy as np
        import editor_ai as editor
        mus = self.analyzed()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            ranked = editor.song_sections(mus, 8.)
        self.assertTrue(all(0 <= s['start'] <= 4. for s in ranked), ranked)
        self.assertNotIn(4.2, [s['start'] for s in ranked])
        self.assertFalse([w for w in caught if issubclass(w.category, RuntimeWarning)])
        self.assertTrue(all(np.isfinite(s['score']) for s in ranked))
        self.assertEqual(ranked[0]['start'], 3.9)
        self.assertIn('drop at 27%', ranked[0]['why'])
        editor.user_song_window(mus, 8., {'song_from':'best'})
        self.assertEqual(round(mus['start']*editor.SR), round(ranked[0]['start']*editor.SR))
        self.assertAlmostEqual(mus['drop'], 2.2)
        self.assertEqual(mus['L'], 8.)
        selected = (mus['beats_abs'] >= mus['start']) & (mus['beats_abs'] < mus['start']+8.)
        np.testing.assert_array_equal(mus['beats'], mus['beats_abs'][selected]-3.9)
        np.testing.assert_array_equal(mus['strength'], mus['strength_abs'][selected])

    def test_automatic_audition_keeps_the_legal_predrop_offset(self):
        import editor_ai as editor
        mus = self.analyzed()
        profile = dict(genres=[], energy=.7, bpm=mus['bpm'])
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter('error', RuntimeWarning)
            actual, chosen = picker.audition([('one', dict(title='local', id='one'))],
                profile, [], 8., [], lambda *args: mus, editor.track_fit, None)
        self.assertIs(actual, mus)
        self.assertEqual(chosen['section'], 3.9)
        self.assertTrue(picker.audible_excerpt(actual, chosen['section'], 8.))

    def test_valid_downbeat_snap_and_explicit_tail_lock_unchanged(self):
        import editor_ai as editor
        mus = self.analyzed()
        ranked = editor.song_sections(mus, 7.5)
        self.assertEqual(ranked[0]['start'], 4.2)
        self.assertNotIn(3.9, [s['start'] for s in ranked])
        editor.user_song_window(mus, 8., {'song_from':'time','song_at':4.})
        editor.set_music_window(mus, 8., 1.)
        self.assertEqual(round(mus['start']*editor.SR), 4*editor.SR)
        self.assertEqual(mus['L'], 8.)

    def test_fractional_tail_cannot_round_beyond_the_full_excerpt(self):
        import math
        import numpy as np
        import editor_ai as editor
        mus = self.analyzed()
        length = 8. + .25/editor.SR
        last = mus['dur'] - length
        mus['drop_abs'] = None
        mus['downbeats_abs'] = np.array([0., 2.])
        mus['phrases_abs'] = np.array([0., last])
        ranked = editor.song_sections(mus, length)
        last_legal_sample = math.floor(last*editor.SR)
        self.assertIn(last_legal_sample/editor.SR, [s['start'] for s in ranked])
        self.assertTrue(all(0 <= s['start'] <= last+1e-9 for s in ranked))
        self.assertTrue(all(abs(round(s['start']*editor.SR)-s['start']*editor.SR) < 1e-8 for s in ranked))


class MusicTrendScope(unittest.TestCase):
    """Metadata-only trend evidence must stay within the requested subject/genre."""

    def setUp(self):
        import editor_ai as e
        from datetime import datetime
        import time
        self.e = e
        self.utc = datetime(2026, 12, 25)
        self.now = time.mktime(self.utc.timetuple())
        self.db = {'songs': {}, 'research': {}}

    def row(self, i, age, views, tag, platform='youtube'):
        from datetime import timedelta
        return dict(song='Fixture - Techno Current', url=f'meta:{tag}:{i}',
                    channel=f'{tag}:{i}', uploaded=(self.utc-timedelta(days=age)).strftime('%Y%m%d'),
                    views=views, platform=platform)

    def test_unrelated_popularity_cannot_inject_genre_or_flip_local_audition(self):
        e=self.e
        e.music_db_record(self.db, [self.row(i,180,10,'football') for i in range(2)],
                          '', 'football', now=self.now-120*86400)
        initial=e.music_db_rank(self.db,'player','football',now=self.now)
        profile=picker.direction('football',.8,None,initial)
        self.assertEqual(profile['genres'], ['phonk','trap'])
        self.assertEqual(initial[0]['confidence'],'medium')
        self.assertAlmostEqual(initial[0]['newest_days'],180.,delta=.1)
        self.assertEqual(initial[0]['verified_days'],120.)
        self.assertEqual(initial[0]['culture'],.218)
        # Unrelated recent high-reach observations of the same track.
        e.music_db_record(self.db, [self.row(i,1,100_000_000,'cars','tiktok') for i in range(3)],
                          '', 'cars', now=self.now)
        updated=e.music_db_rank(self.db,'player','football',now=self.now)
        self.assertEqual(updated,initial)
        self.assertEqual(picker.direction('football',.8,None,updated),profile)
        # Compare only numeric analyzer/control values, no recording or decode.
        items=[('neutral',dict(id='neutral',title='Neutral Flight')),
               ('techno',dict(id='techno',title='Workshop',tags=['techno']))]
        _,chosen=picker.audition(items,profile,updated,4.,[],
                lambda k,L:dict(key=k,bpm=profile['bpm'],dur=8.,rms=[-12]*16),
                lambda m,*a:(1.1 if m['key']=='neutral' else 1.,dict(start=0.,why='phrase')),None)
        self.assertEqual(chosen['id'],'neutral')
        self.assertEqual([x['score'] for x in chosen['auditions']],[1.1,1.])
        # The car evidence still counts on a car request, not discarded.
        cars=e.music_db_rank(self.db,'','cars',now=self.now)[0]
        self.assertEqual((cars['channels'],cars['confidence'],cars['verified_days']), (3,'high',0.))
        self.assertEqual(cars['platforms'],['tiktok'])

    def test_actual_subject_and_genre_matches_keep_freshness_and_confidence(self):
        e=self.e
        e.music_db_record(self.db,[self.row(0,4,50,'subject')], 'player','gym',now=self.now-3*86400)
        e.music_db_record(self.db,[self.row(1,2,100,'football'),self.row(2,7,90,'football','tiktok')],
                          'other player','football',now=self.now-2*86400)
        rank=e.music_db_rank(self.db,'player','football',now=self.now)[0]
        self.assertEqual((rank['n_subject'],rank['n_category'],rank['channels']), (1,2,3))
        self.assertEqual(rank['confidence'],'high')
        self.assertEqual(rank['verified_days'],2.)
        self.assertAlmostEqual(rank['newest_days'],2.,delta=.1)
        self.assertEqual(rank['platforms'],['tiktok','youtube'])
        self.assertIn('techno',picker.direction('football',.8,None,[rank])['genres'])
        self.assertEqual(e.music_db_rank(self.db,'unknown','travel',now=self.now),[])
        self.assertEqual(e.music_db_rank(self.db,'player','football',avoid=['Fixture - Techno Current'],now=self.now),[])

    def test_unknown_relevant_observation_date_is_not_replaced_by_global_freshness(self):
        e=self.e
        row=self.row(0,30,1,'football')
        row['uploaded']=None
        e.music_db_record(self.db,[row], '', 'football',now=self.now-10*86400)
        song=self.db['songs'][e.song_key(row['song'])]
        del song['edits'][row['url']]['seen']
        e.music_db_record(self.db,[self.row(0,1,10,'cars')], '', 'cars',now=self.now)
        metric=e.music_db_rank(self.db,'','football',now=self.now)[0]
        self.assertIsNone(metric['newest_days'])
        self.assertIsNone(metric['verified_days'])
        self.assertEqual(metric['confidence'],'low')


class ExactContextCandidateTests(unittest.TestCase):
    """Numeric measured windows of one fixture recording; no audio samples."""

    def analyzed(self):
        import numpy as np
        import editor_ai as editor
        duration=12.;hz=editor.AM_HZ
        vocal=np.zeros(round(duration*hz),np.float32)
        vocal[round(5.7*hz):round(6.03*hz)]=1.
        energy=np.full(len(vocal),.65,np.float32);pause=np.zeros_like(vocal)
        beats=np.arange(0.,duration,.5);start=6.09
        return dict(path='authorized-numeric-fixture.wav',dur=duration,bpm=120.,period=.5,
                    beats_abs=beats,strength_abs=np.full(len(beats),.65),
                    downbeats_abs=np.asarray([6.]),phrases_abs=np.asarray([start]),drop_abs=None,
                    rms=np.full(round(duration/.5),-18.),acc=dict(energy=energy,vocal=vocal,pause=pause),
                    context=dict(hooks=[(start,.65,'brief match')],lines=[start],refs=[]))

    def test_exact_later_phrase_wins_measured_vocal_continuity_not_loudness(self):
        import numpy as np
        import editor_ai as editor
        mus=self.analyzed();ranked=editor.song_sections(mus,4.)
        self.assertEqual([x['start'] for x in ranked],[6.09,6.,0.])
        self.assertEqual([x['score'] for x in ranked],[1.88,1.53,.78])
        self.assertIn('brief match',ranked[0]['why'])
        self.assertNotIn('starts mid-vocal',ranked[0]['why'])
        self.assertIn('starts mid-vocal',ranked[1]['why'])
        hz=editor.AM_HZ;v=mus['acc']['vocal'];energy=mus['acc']['energy']
        for start,value in ((6.,.90),(6.09,.45)):
            self.assertAlmostEqual(float(v[int((start-.15)*hz):int((start+.05)*hz)].mean()),value,places=5)
            self.assertAlmostEqual(float(energy[int(start*hz):int((start+4.)*hz)].mean()),.65,places=5)
        score,section=editor.track_fit(mus,4.,.65,dict(target_energy=.65,require_audible_excerpt=True))
        self.assertEqual((score,section['start']),(1.88,6.09))
        # The correction preserves both candidates, not a preference for a
        # later start. With the opposite measured vocal continuity the
        # original early downbeat should still win on the same energy.
        opposite=self.analyzed();v=opposite['acc']['vocal'];v[:]=0.
        v[round(6.03*hz):round(6.24*hz)]=1.
        reverse=editor.song_sections(opposite,4.)
        self.assertEqual(reverse[0]['start'],6.)
        self.assertNotIn('starts mid-vocal',reverse[0]['why'])
        self.assertIn('starts mid-vocal',next(x for x in reverse if x['start']==6.09)['why'])

    def test_automatic_audition_and_replay_keep_exact_same_source_boundary(self):
        import numpy as np
        import editor_ai as editor
        mus=self.analyzed();recording=mus['path'];requested=4.
        profile=dict(genres=[],energy=.65,bpm=120.)
        actual,sound=picker.audition([(recording,dict(title='numeric fixture',id='same-recording'))],
                profile,[],requested,[],lambda *_:mus,editor.track_fit,None)
        self.assertIs(actual,mus);self.assertEqual(actual['path'],recording)
        self.assertEqual((sound['id'],sound['section']),('same-recording',6.09))
        self.assertEqual(round(sound['section']*editor.SR),292320)
        editor.apply_ranked_music_window(actual,requested,sound['section'],sound)
        self.assertEqual((actual['start'],actual['L'],actual['fixed']),(6.09,requested,True))
        sel=(actual['beats_abs']>=6.09)&(actual['beats_abs']<10.09)
        np.testing.assert_array_equal(actual['beats'],actual['beats_abs'][sel]-6.09)
        np.testing.assert_array_equal(actual['strength'],actual['strength_abs'][sel])
        np.testing.assert_array_equal(actual['phrases'],[0.])
        # A later preferred lead must not relocate the already-auditioned interval.
        editor.set_music_window(actual,requested,1.7)
        self.assertEqual((actual['path'],actual['start'],actual['L']),(recording,6.09,requested))

    def test_named_best_part_respects_exact_boundaries_explicit_choices_and_sample_dedup(self):
        import numpy as np
        import editor_ai as editor
        for options,expected in ((dict(song_from='best'),6.09),(dict(song_from='start'),0.),
                                 (dict(song_from='time',song_at=6.),6.),(dict(song_from='time',song_at=6.015),6.015)):
            with self.subTest(settings=options):
                mus=self.analyzed();recording=mus['path']
                editor.user_song_window(mus,4.,options)
                self.assertEqual((mus['path'],mus['start'],mus['L'],mus['fixed']),(recording,expected,4.,True))
                editor.set_music_window(mus,4.,2.)
                self.assertEqual(mus['start'],expected)
        # Same exact sample still deduplicates; illegal tail is never ranked.
        mus=self.analyzed();sr=editor.SR
        mus['phrases_abs']=np.asarray([6.09,6.09+.2/sr,8.+1/sr])
        mus['context']['lines']=[6.09,6.09+.3/sr]
        ranked=editor.song_sections(mus,4.)
        self.assertEqual([x['start'] for x in ranked],[6.09,6.,0.])
        self.assertEqual(len(set(round(s['start']*sr) for s in ranked)),len(ranked))


# Automatic-route/status validation uses only metadata and numeric arrays.
from unittest import mock
from types import SimpleNamespace
import numpy as np
import editor_ai as editor
from studio import competition, checkpoints

class AuditionContinuationTests(unittest.TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.library=self.home/"music-library"
        self.library.mkdir()
        self.rows=[(self.library/f"r{i:02}.wav",
                   dict(title=f"r{i:02}",artist="",tags=[],source="authorized local library",
                        filename=f"r{i:02}.wav")) for i in range(32)]
        self.enterContext(mock.patch.dict(os.environ,EDITOR_MUSIC_LIBRARY=str(self.library)))
        self.attempted=[]
        self.messages=[]
        self.outcome={}
        self.good=None

    @staticmethod
    def fingerprint(path):
        return hashlib.sha256(("metadata only "+str(path)).encode()).hexdigest()

    def prepare(self,path,seconds):
        self.attempted.append(path)
        if path!=self.good:
            return None
        return dict(path=str(path),dur=60.,bpm=110.,period=.5,rms=np.full(120,-20.),
                    beats_abs=np.arange(0.,60.,.5),strength_abs=np.full(120,.8),
                    downbeats_abs=np.array([]),phrases_abs=np.array([]),drop_abs=None,acc=None)

    def call(self,**kwargs):
        return picker.pick(self.home,self.home,"Central Cee edit",.5,None,[],30.,[],False,
                           self.prepare,editor.track_fit,{},self.messages.append,7,outcome=self.outcome,**kwargs)

    def test_actual_picker_continues_after_twenty_failed_distinct_candidates(self):
        with mock.patch.object(picker,"inventory",return_value=self.rows), \
             mock.patch.object(picker,"fingerprint",side_effect=self.fingerprint) as hashed:
            self.assertEqual(self.call(),(None,None))
            initial=set(self.attempted[:20])
            self.assertEqual(len(initial),20)
            self.assertEqual(set(self.attempted),{p for p,_ in self.rows})
            self.assertEqual(self.outcome,dict(status="exhausted",indexed=32,checked=32,auditioned=32))
            self.good=next(p for p,r in self.rows if p not in initial)
            self.attempted.clear();hashed.reset_mock()
            mus,sound=self.call()
            self.assertEqual(Path(mus["path"]),self.good)
            self.assertEqual(sound["id"],self.fingerprint(self.good))
            self.assertEqual(sound["section"],0.)
            self.assertEqual(len(sound["auditions"]),32)
            self.assertEqual(sum(r.get("selected",False) for r in sound["auditions"]),1)
            self.assertEqual(len(set(self.attempted)),32)
            self.assertEqual(hashed.call_count,32)
            self.assertEqual(self.outcome["status"],"selected")

    def test_valid_initial_batch_keeps_previous_budget_and_order(self):
        self.good=self.rows[0][0]
        with mock.patch.object(picker,"inventory",return_value=self.rows), \
             mock.patch.object(picker,"fingerprint",side_effect=self.fingerprint):
            mus,sound=self.call()
        self.assertEqual(Path(mus["path"]),self.good)
        self.assertEqual(len(self.attempted),20)
        self.assertEqual(len(sound["auditions"]),20)
        self.assertEqual(self.outcome["checked"],20)

    def test_missing_empty_and_exhausted_diagnostics_are_distinct(self):
        self.library.rmdir()
        self.assertEqual(self.call(),(None,None))
        self.assertEqual(self.outcome["status"],"library-missing")
        self.assertIn("add recordings",picker.search_failure_reason(self.outcome))
        self.library.mkdir()
        self.assertEqual(self.call(),(None,None))
        self.assertEqual(self.outcome["status"],"no-eligible-files")
        self.assertIn("no eligible local audio files",picker.search_failure_reason(self.outcome))
        self.assertIn("upload an authorized recording",picker.search_failure_reason(self.outcome))
        with mock.patch.object(picker,"inventory",return_value=self.rows), \
             mock.patch.object(picker,"fingerprint",side_effect=self.fingerprint):
            self.assertEqual(self.call(),(None,None))
        self.assertEqual(self.outcome["status"],"exhausted")
        self.assertIn("32 distinct",picker.search_failure_reason(self.outcome))

    def test_unreadable_catalog_is_not_reported_as_empty_or_complete_quality_search(self):
        def unreadable_inventory(root,*,check,errors):
            errors.append("PermissionError")
            return []
        with mock.patch.object(picker,"inventory",side_effect=unreadable_inventory):
            self.assertEqual(self.call(),(None,None))
        self.assertEqual(self.outcome["status"],"library-error")
        self.assertIn("could not be completely read",picker.search_failure_reason(self.outcome))
        self.outcome.clear()
        with mock.patch.object(picker,"inventory",return_value=self.rows), \
                mock.patch.object(picker,"fingerprint",side_effect=PermissionError("inert read failure")):
            self.assertEqual(self.call(),(None,None))
        self.assertEqual(self.outcome["auditioned"],0)
        self.assertEqual(self.outcome["unreadable_entries"],32)
        self.assertIn("32 catalog entries could not be read",picker.search_failure_reason(self.outcome))

    def test_cancellation_between_batches_propagates(self):
        def cancel():
            if len(self.attempted)>=20:
                raise editor.Cancelled()
        with mock.patch.object(picker,"inventory",return_value=self.rows), \
             mock.patch.object(picker,"fingerprint",side_effect=self.fingerprint):
            with self.assertRaises(editor.Cancelled):
                self.call(cancel_check=cancel)
        self.assertEqual(len(self.attempted),20)
        self.assertFalse(any("exhausting" in m for m in self.messages))

    def test_expired_or_mid_search_deadline_is_partial_not_exhaustion(self):
        with mock.patch.object(picker.time,"monotonic",side_effect=lambda:2. if len(self.attempted)>=20 else 0.), \
             mock.patch.object(picker,"inventory",return_value=self.rows), \
             mock.patch.object(picker,"fingerprint",side_effect=self.fingerprint):
            self.assertEqual(self.call(deadline=1.),(None,None))
        self.assertEqual(len(self.attempted),20)
        self.assertEqual(self.outcome["status"],"deadline")
        self.assertIn("incomplete",picker.search_failure_reason(self.outcome))
        self.assertFalse(any("exhausting" in m for m in self.messages))

    def test_full_catalog_is_not_silently_truncated_at_five_thousand(self):
        names=[f"r{i:05}.wav" for i in range(5001)]
        with mock.patch.object(picker.os,"walk",return_value=[(str(self.library),[],names)]), \
             mock.patch.object(Path,"is_dir",return_value=True), \
             mock.patch.object(Path,"is_symlink",return_value=False), \
             mock.patch.object(Path,"is_file",lambda p:p.suffix==".wav"), \
             mock.patch.object(Path,"stat",return_value=SimpleNamespace(st_size=1)):
            rows=picker.inventory(self.library)
        self.assertEqual(len(rows),5001)
        self.assertEqual(rows[-1][0].name,"r05000.wav")

    def test_optional_research_failure_does_not_block_local_auto_pick(self):
        self.good=self.rows[0][0]
        options=dict(inspire=True,pace="normal",_music_brief="Central Cee edit")
        self.assertNotIn("song",options)
        def progress(text,**kw):
            self.messages.append(text)
        with mock.patch.object(picker,"inventory",return_value=self.rows), \
             mock.patch.object(picker,"fingerprint",side_effect=self.fingerprint), \
             mock.patch.object(editor,"research_tracks",side_effect=ValueError("inert malformed index")), \
             mock.patch.object(editor,"prepare_music",side_effect=lambda p,L,**kw:self.prepare(p,L)), \
             mock.patch.object(editor,"CACHE",self.home):
            music,sound=editor.automatic_music(options,"Central Cee",dict(_category="rap",shot=1.),
                      [dict(motion=np.ones(4))],None,30.,self.home,7,progress)
        self.assertIsNotNone(music)
        self.assertEqual(sound["id"],self.fingerprint(self.good))
        self.assertEqual(options["_soundtrack_search"]["research_status"],"unavailable")
        self.assertEqual(options["_soundtrack_search"]["status"],"selected")
        self.assertTrue(any("Continuing with authorized local recordings" in m for m in self.messages))


class RequiredSoundtrackStatusTests(unittest.TestCase):
    def scenario(self,options,status,intentional):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            calls=[]
            def render(srcs,settings,progress,work,**kw):
                calls.append(settings.get("automusic"))
                work.mkdir()
                kw["out_path"].write_bytes(b"inert master fixture")
                return dict(path=str(kw["out_path"]),mode="montage",music=False,
                    soundtrack_search=dict(status=status,auditioned=20),
                    timeline=[],pace=.5,excerpt={},intentional_silence=intentional,ai=False)
            m=dict(soundtrack=dict(verified=False),watch=dict(joins=[],weak=None,mean_cost=.1),
                   faults_s={k:[] for k in ("black","frozen","flashcut","soft","repeat")},
                   frames=1800,silent=True,intentional_silence=intentional,
                   av_length_gap_s=0,video_error_s=0,over_full_scale=0,near_static_s=[])
            with mock.patch.dict(os.environ,EDITOR_CANDIDATES="1",EDITOR_REPAIR="0"), \
                 mock.patch.object(competition,"inspect_render",return_value=m), \
                 mock.patch.object(competition,"refresh"):
                res=competition.compete(render,None,root,root,[],dict(ai=False,pace="normal",preview=False,**options),
                                         None,root,meta_title="Central Cee edit")
        return calls,res

    def test_missing_older_automusic_default_is_required_and_reason_survives(self):
        # The renderer ignores None and uses DEFAULTS. The competition
        # must not accidentally interpret the same queued setting as off.
        for status in ("library-missing","no-eligible-files","library-error","exhausted","deadline","error"):
            with self.subTest(status=status):
                calls,res=self.scenario({"automusic":None},status,False)
                self.assertEqual(calls,[True])
                self.assertTrue(res["degraded"])
                self.assertTrue(res["competition"]["metrics"]["soundtrack_required"])
                self.assertEqual(res["competition"]["metrics"]["soundtrack_quality_issue"],
                                 picker.search_failure_reason({"status":status,"auditioned":20}))
                self.assertIn("soundtrack_search",checkpoints.RESULT_FIELDS)

    def test_explicit_disabled_or_original_and_silent_remains_intentional(self):
        for opts,status in (({"automusic":False},"disabled"),({"automusic":True,"original":True},"source-only")):
            calls,res=self.scenario(opts,status,True)
            self.assertFalse(res["degraded"])
            self.assertFalse(res["competition"]["metrics"]["soundtrack_required"])
            self.assertTrue(res["competition"]["metrics"]["intentional_silence"])


class NamedRecordingReceiptTests(unittest.TestCase):
    """Inert bytes only: labels and exact local byte resolution, not audio decoding."""
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.library=self.home/"library";self.library.mkdir()
        self.enterContext(patch('socket.socket',side_effect=AssertionError('no external lookup')))

    def put(self,filename,payload=b"inert fixture",meta=None):
        path=self.library/filename;path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(payload)
        if meta is not None:path.with_suffix(path.suffix+'.json').write_text(json.dumps(meta),encoding='utf-8')
        return path

    def resolve(self,name):
        return picker.resolve_named(self.library,name)

    def test_exact_name_stable_byte_receipt_and_distinct_artist(self):
        a=self.put('Alice - Song.wav',b'A');self.put('Bob - Song.wav',b'B')
        result=self.resolve('Alice - Song')
        self.assertEqual(result['status'],'found')
        self.assertEqual(result['path'],a.resolve())
        self.assertEqual(result['row']['id'],hashlib.sha256(b'A').hexdigest())
        self.assertEqual(result['receipt']['sha256'],result['row']['id'])
        self.assertTrue(picker.verify_named_receipt(result['receipt'],root=self.library))
        self.assertEqual(self.resolve('Song')['status'],'ambiguous')
        self.assertEqual(self.resolve('Nobody - Song')['status'],'missing')

    def test_same_bytes_aliases_not_ambiguity_and_opaque_metadata(self):
        first=self.put('Alice - Song.wav',b'same')
        self.put('opaque/recording.wav',b'same',dict(title='Song',artist='Alice'))
        result=self.resolve('Alice Song')
        self.assertEqual(result['status'],'found')
        self.assertEqual(result['row']['id'],hashlib.sha256(first.read_bytes()).hexdigest())
        self.assertEqual(self.resolve('Song')['status'],'found')

    def test_filename_explicit_cover_cannot_masquerade_as_original(self):
        cover=self.put('Alice - Song (Cover).wav',meta=dict(title='Song',artist='Alice'))
        self.assertEqual(self.resolve('Alice Song')['status'],'conflict')
        self.assertEqual(self.resolve('Alice Song Cover')['path'],cover.resolve())
        original=self.put('Alice - Song.wav',b'original bytes')
        self.assertEqual(self.resolve('Alice Song')['path'],original.resolve())

    def test_declared_version_or_title_suffix_binds_exact_variant(self):
        slow=self.put('Alice - Song.wav',meta=dict(title='Song',artist='Alice',version='slowed'))
        self.assertEqual(self.resolve('Alice Song')['status'],'conflict')
        self.assertEqual(self.resolve('Alice Song Slowed')['path'],slow.resolve())
        slow.with_suffix('.wav.json').write_text(json.dumps(dict(title='Song Remix',artist='Alice')),encoding='utf-8')
        self.assertEqual(self.resolve('Alice Song')['status'],'conflict')
        self.assertEqual(self.resolve('Alice Song Remix')['path'],slow.resolve())
        self.assertEqual(self.resolve('Alice Song Slowed')['status'],'missing')

    def test_conflicting_title_artist_and_version_not_a_selection(self):
        path=self.put('Alice - Song.wav',meta=dict(title='Other Track',artist='Bob'))
        self.assertEqual(self.resolve('Alice Song')['status'],'conflict')
        self.assertEqual(self.resolve('Bob Other Track')['status'],'conflict')
        path.unlink();path.with_suffix('.wav.json').unlink()
        self.put('Alice - Song (Cover).wav',meta=dict(title='Song',artist='Alice',version='remix'))
        self.assertEqual(self.resolve('Alice Song')['status'],'conflict')
        self.assertNotEqual(self.resolve('Alice Song Cover')['status'],'found')

    def test_ordinary_words_inside_title_and_explicit_original(self):
        p=self.put('Alice - Cover Me.wav')
        self.assertEqual(self.resolve('Alice Cover Me')['path'],p.resolve())
        q=self.put('Alice - Live Forever.wav',b'B',dict(title='Live Forever',artist='Alice',version='original recording'))
        self.assertEqual(self.resolve('Alice Live Forever')['path'],q.resolve())

    def test_matching_unreadable_is_unresolved_but_unrelated_bytes_not_hashed(self):
        good=self.put('Alice - Song.wav',b'good')
        unavailable=self.put('alias.wav',b'unreadable',dict(title='Song',artist='Alice'))
        unrelated=self.put('Bob - Different.wav',b'unreadable')
        original=picker._named_file_receipt;checked=[]
        def read(root,path,**kwargs):
            checked.append(path)
            if path in (unavailable,unrelated):raise PermissionError('inert test')
            return original(root,path,**kwargs)
        with patch.object(picker,'_named_file_receipt',side_effect=read):
            self.assertEqual(self.resolve('Alice Song')['status'],'unavailable')
            unavailable.unlink()
            self.assertEqual(self.resolve('Alice Song')['path'],good.resolve())
        self.assertNotIn(unrelated,checked)

    def test_partial_catalog_and_unreadable_metadata_are_not_absence(self):
        self.put('Alice - Song.wav')
        def walk(root,**kwargs):
            kwargs['onerror'](PermissionError('inert inaccessible directory'))
            return iter([])
        with patch.object(picker.os,'walk',side_effect=walk):
            self.assertEqual(self.resolve('Missing')['status'],'unavailable')
        alias=self.put('alias.wav',b'different')
        alias.with_suffix('.wav.json').write_bytes(b'{not json')
        self.assertEqual(self.resolve('Alice Song')['status'],'unavailable')
        self.assertEqual(self.resolve('Missing')['status'],'unavailable')
        with self.assertRaisesRegex(ValueError,'completely checked'):
            picker.exact_named(self.library,'Missing')

    def test_ineligible_exact_file_is_unavailable_not_missing(self):
        self.put('Alice - Empty.wav',b'')
        self.assertEqual(self.resolve('Alice Empty')['status'],'unavailable')
        self.assertEqual(self.resolve('Missing')['status'],'missing')

    def test_metadata_only_leads_do_not_become_recordings(self):
        (self.library/'leads.json').write_text(json.dumps([dict(title='Song',artist='Alice',url='https://example.invalid/lead')]),encoding='utf-8')
        self.assertEqual(self.resolve('Alice Song')['status'],'missing')
        self.assertIsNone(picker.exact_named(self.library,'Alice Song'))

    def test_orphaned_or_changed_same_size_time_receipt_fails_closed(self):
        path=self.put('Alice - Song.wav',b'A bytes')
        result=self.resolve('Alice Song');receipt=result['receipt']
        before=path.stat();path.write_bytes(b'B bytes')
        os.utime(path,ns=(before.st_atime_ns,before.st_mtime_ns))
        self.assertFalse(picker.verify_named_receipt(receipt,root=self.library))
        self.assertEqual(self.resolve('Alice Song')['row']['id'],hashlib.sha256(b'B bytes').hexdigest())
        path.unlink()
        self.assertFalse(picker.verify_named_receipt(receipt,root=self.library))

    def test_mutation_during_byte_read_not_admitted(self):
        path=self.put('Alice - Song.wav',b'A bytes');checker_calls=[]
        def check():
            checker_calls.append(1)
            if len(checker_calls)==5:path.write_bytes(b'B bytes')
            return True
        self.assertEqual(picker.resolve_named(self.library,'Alice Song',check=check)['status'],'unavailable')

    def test_child_symlink_and_mock_junction_never_opened(self):
        outside=self.home/'outside';outside.mkdir();file=outside/'Alice - Song.wav';file.write_bytes(b'not authorized')
        child=self.library/'link'
        try:child.symlink_to(outside,target_is_directory=True)
        except (OSError,NotImplementedError):pass
        try:(self.library/'Alice - Song.wav').symlink_to(file)
        except (OSError,NotImplementedError):pass
        self.put('junction/Bob - Song.wav',b'mock junction')
        with patch.object(Path,'is_junction',lambda p:p.name=='junction',create=True):
            self.assertEqual(self.resolve('Bob Song')['status'],'missing')
            self.assertEqual(self.resolve('Alice Song')['status'],'missing')
        # Mock classification, not a native Windows reparse-point test.
        self.assertEqual(self.resolve('Bob Song')['status'],'found')

    def test_matching_sidecar_change_during_resolution_is_unavailable(self):
        path=self.put('Alice - Song.wav',meta=dict(title='Song',artist='Alice'))
        original=picker._named_file_receipt
        def changed(root,p,**kwargs):
            receipt=original(root,p,**kwargs)
            path.with_suffix('.wav.json').write_text(json.dumps(dict(title='Song',artist='Alice',version='cover')),encoding='utf-8')
            return receipt
        with patch.object(picker,'_named_file_receipt',side_effect=changed):
            self.assertEqual(self.resolve('Alice Song')['status'],'unavailable')

    def test_receipt_rechecks_configured_root_and_no_path_escape(self):
        path=self.put('Alice - Song.wav');receipt=self.resolve('Alice Song')['receipt']
        other=self.home/'other';other.mkdir();copy=other/path.name;copy.write_bytes(path.read_bytes())
        self.assertFalse(picker.verify_named_receipt(receipt,root=other))
        self.assertFalse(picker.verify_named_receipt(dict(receipt,path=str(copy)),root=self.library))

    def test_cancellation_and_deadline_do_not_become_missing(self):
        self.put('Alice - Song.wav')
        class Cancelled(Exception):pass
        def cancelled():raise Cancelled()
        with self.assertRaises(Cancelled):picker.resolve_named(self.library,'Alice Song',check=cancelled)
        self.assertEqual(picker.resolve_named(self.library,'Alice Song',check=lambda:False)['status'],'unavailable')
