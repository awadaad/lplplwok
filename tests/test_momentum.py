import unittest
import numpy as np
from studio.momentum import attacks, refine, opening_bonus, clean_joins


class MomentumTests(unittest.TestCase):
    def test_subdivision_and_window_offset(self):
        music=np.zeros((3000,2))
        music[1300:1320]=.08
        music[1500:1530]=1.
        music[500:530]=1.
        found=attacks(dict(audio=music,start=1),1,1000)
        self.assertEqual(len(found),1)
        self.assertAlmostEqual(found[0][0],.5)

    def test_preserve_intro_and_snap(self):
        cuts,weights=refine([0,.52,1.04,2],[1,.3,.2],[(.5,1),(1,1),(1.5,.9)],.5,.6,30)
        self.assertEqual(cuts,[0,.52,1.,1.5,2])
        self.assertEqual(len(cuts),len(weights)+1)

    def test_silence(self):
        self.assertEqual(attacks(dict(audio=np.zeros((1000,2)),start=0),1,1000),[])

    def test_readable_opening(self):
        image=np.tile([30.,190.],(18,16))
        moving=[np.roll(image,i,1)*.2+image*.8 for i in range(4)]
        self.assertGreater(opening_bonus(moving,None),opening_bonus([image]*4,image))

    def test_join_pair(self):
        plan=[dict(t0=0,dur=.5,tout='zoom'),dict(t0=.5,dur=.5,tin='zoom',tout='whip'),
              dict(t0=1,dur=.5,tin='whip',sfx='whoosh')]
        clean_joins(plan,[(.5,1),(1,1)],30)
        self.assertEqual(plan[0]['tr_out'],plan[1]['tr_in'])
        self.assertIsNone(plan[1]['tout'])
        self.assertIsNone(plan[2]['tin'])
        self.assertIsNone(plan[2]['sfx'])


class BriefTests(unittest.TestCase):
    def setUp(self):
        import editor_ai as editor
        from unittest.mock import Mock
        self.editor = editor
        self.bot = editor.Bot.__new__(editor.Bot)
        self.bot.cfg = {'chats': {}}
        self.bot.pending_opts = {}
        self.bot.is_allowed = lambda *a: True
        self.bot.enqueue = Mock()
        self.bot.send = Mock()

    def request(self, text):
        self.bot.enqueue.reset_mock()
        self.bot.handle({'chat': {'id': 1}, 'from': {'id': 1}, 'text': text})
        self.bot.enqueue.assert_called_once()
        chat, items, rest = self.bot.enqueue.call_args.args
        self.assertEqual((chat, items[0]['kind']), (1, 'person'))
        return items[0]['name'], self.editor.parse_opts(rest)

    def test_auto(self):
        for artist in ('NLE Choppa', 'Nle Choppa', 'N.L.E. Choppa'):
            name, opts = self.request(artist + ' edit')
            self.assertEqual(name, artist)
            self.assertEqual(self.editor.subject_category(dict(name=name)), 'other')
            self.assertNotIn('preset', opts)
            self.assertNotIn('intent', opts)

    def test_visual_preset_does_not_invent_a_subject_category(self):
        plan = self.editor.planning_world
        self.assertEqual(plan(dict(name="velocity", _category="other")), "hype")
        self.assertEqual(plan(dict(name="velocity", _category="rap")), "rap")
        self.assertEqual(plan(dict(name="velocity", _category="drill")), "rap")
        self.assertEqual(plan(dict(name="cinematic", _category="car")), "car")
        self.assertEqual(plan(dict(name="velocity")), "football")

    def test_unseen_person_is_classified_from_evidence(self):
        for name in ("Central Cee", "LeBron James", "Unknown Artist"):
            self.assertEqual(self.editor.subject_category(dict(name=name)), "other")
        self.assertEqual(self.editor.subject_category(dict(name="Unknown Artist", facts=[("WORK", "RAPPER")])), "rap")
        self.assertEqual(self.editor.subject_category(dict(name="Unknown Player", facts=[("WORK", "BASKETBALL PLAYER")])),
                         "basketball")

    def test_artist_name_is_not_treated_as_a_preset(self):
        import random
        name, opts = self.request("EsDeeKid edit")
        self.assertEqual(name, "EsDeeKid")
        self.assertNotIn("preset", opts)
        for seed in range(50):
            self.assertNotEqual(self.editor.choose_edit_style(dict(name=name), {}, {}, random.Random(seed)), "esdee")
        name, explicit = self.request("Mara preset:esdee")
        self.assertEqual(name, "Mara")
        self.assertEqual(self.editor.choose_edit_style(explicit, {}, {}, random.Random(1)), "esdee")

    def test_mixed(self):
        import random
        name, opts = self.request('Lucia Caminos dark cinematic aura edit, 12s no flashes '
                                  'song: Artist - Sad Edit from 1:05.125')
        self.assertEqual(name, 'Lucia Caminos')
        self.assertEqual((opts['length'], opts['song'], opts['song_at']), (12, 'Artist - Sad Edit', 65.125))
        self.assertTrue(opts['dark_grade'] and opts['cinematic'] and opts['no_flash'])
        self.assertNotIn('format', opts)
        self.assertEqual(self.editor.choose_edit_style(opts, {}, {}, random.Random(3)), 'aura')
        opts.update(preset='drill')
        self.assertEqual(self.editor.choose_edit_style(opts, {}, {}, random.Random(3)), 'drill')

    def test_prefix_and_name_words(self):
        for name in ('A Tribe Called Quest', 'Of Monsters and Men', 'Van Halen'):
            self.assertEqual(self.request(name + ' edit')[0], name)
        name, opts = self.request('Make a dark cinematic aura edit of Lucia Caminos')
        self.assertEqual((name, opts['intent']), ('Lucia Caminos', 'aura'))

    def test_literal_names(self):
        for subject in ('The Edit', 'A Tribe Called Quest', 'Hard', 'Aura', 'The 1975'):
            name, opts = self.request(f'subject:"{subject}" smooth edit 15s')
            self.assertEqual((name, opts['intent'], opts['length']), (subject, 'smooth', 15))
        self.assertEqual(self.request('Smooth Operator edit')[0], 'Smooth Operator')

    def test_exclusions(self):
        import random
        for neg in ('no aura edit', 'without dark aura edit', 'not aura edit', 'no aura'):
            name, opts = self.request('Transit ' + neg + ' strobe without flashes')
            self.assertEqual(name, 'Transit')
            self.assertNotIn('intent', opts)
            self.assertFalse(opts['aura_on'] or opts['flicker'])
            for seed in range(20):
                self.assertNotEqual(self.editor.choose_edit_style(opts, {}, {}, random.Random(seed)), 'aura')

    def test_template_and_retry_limits(self):
        from studio.momentum import constrain_effects
        shot = dict(tin='flash', tout='dip', flash=True, aura=True,
                    hits=[(0, k, 3) for k in ('stutter', 'exposure', 'strobe', 'black', 'glitch', 'look')])
        constrain_effects([shot], {})
        self.assertTrue(shot['flash'])
        for _ in range(2):
            constrain_effects([shot], dict(no_flash=True, no_glow=True))
        self.assertFalse(shot['flash'] or shot['aura'])
        self.assertEqual((shot['tin'], shot['tout'], shot['hits']), ('hard', 'hard', [(0,'stutter',3)]))

    def test_evidence_has_priority_over_soundtrack(self):
        classify = self.editor.subject_evidence
        for name in ('NLE Choppa', 'Keva Mist', 'Arvo Cloud'):
            opts = dict(name=name, song='Football mix', facts=[('WORK', 'RAPPER')])
            self.assertEqual(classify(opts), ('rap', 'occupation'))
            opts['facts'] = [('WORK', 'VOCALIST')]
            self.assertEqual(classify(opts), ('performance', 'occupation'))
            opts.pop('facts')
            self.assertEqual(classify(opts, ['Rap set', 'Rap battle']), ('rap', 'title consensus'))
            self.assertEqual(classify(opts, ['Rap set', 'Rap set!']), ('football', 'sound or hook'))
            self.assertEqual(classify(dict(name=name), ['Rap show', 'Rap show 2', 'NBA play', 'NBA goals']),
                             ('other', 'insufficient evidence'))

    def test_broll_cannot_establish_identity(self):
        metadata = {k:dict(title='Rap set '+k, broll=True) for k in ('one','two')}
        self.assertEqual(self.editor.subject_category(dict(src_meta=metadata)), 'other')


class AccentTests(unittest.TestCase):
    def test_sustained_harmonics_and_drum_attacks(self):
        for fs in (16000, 48000):
            for seed in range(24):
                rng = np.random.default_rng(seed)
                x = rng.normal(0, .002, fs * 3)
                t = np.arange(int(fs * .64)) / fs
                phase = 2*np.pi*rng.uniform(140,310)*t + .4*np.sin(2*np.pi*5*t)
                x[fs//4:fs//4+len(t)] += (.55*np.sin(phase)+.17*np.sin(2*phase))*np.minimum(1,t/.012)
                hits = (1.25, 1.75, 2.25)
                for at in hits:
                    q = int(fs * at)
                    y = (np.sin(2*np.pi*rng.uniform(54,130)*t) if at != 1.75
                         else rng.uniform(-1,1,len(t)))
                    x[q:q+len(t)] += y*np.exp(-rng.uniform(8,21)*t)
                found = attacks(dict(start=0, audio=np.column_stack([x,x])), 3, fs)
                np.testing.assert_allclose([i for i,_ in found], hits, atol=.035)


class RhythmContrastTests(unittest.TestCase):
    def test_uniform_beats_gain_holds_without_moving_protected_accents(self):
        from studio.momentum import shape_rhythm
        cuts=[i*.5 for i in range(17)]
        strengths=[.6]*16;strengths[8]=1.
        new,weights,audit=shape_rhythm(cuts,strengths,.5,[(0,8,"mid")],
                                       phrases=[2.,4.,6.],drop=2.,protected=.5,fps=30)
        self.assertTrue(audit["holds"])
        self.assertLess(audit["after"]["dominant_ratio"],audit["before"]["dominant_ratio"])
        self.assertTrue(set(new)<=set(cuts))
        for t in (0.,.5,2.,4.,6.,8.):
            self.assertIn(t,new)
        self.assertEqual(len(weights),len(new)-1)
        self.assertLessEqual(max(np.diff(new)),1.9)

    def test_build_and_already_varied_pacing_are_not_arbitrarily_changed(self):
        from studio.momentum import shape_rhythm
        cuts=[i*.5 for i in range(17)]
        new,_,audit=shape_rhythm(cuts,[.5]*16,.5,[(0,8,"build")],drop=8)
        self.assertEqual(new,cuts)
        self.assertFalse(audit["holds"])
        varied=[0.,.3,1.,1.4,2.4,2.8,3.8,4.2,5.3]
        new,_,_=shape_rhythm(varied,[.5]*(len(varied)-1),.5,[(0,5.3,"mid")])
        self.assertEqual(new,varied)

    def test_unusually_strong_individual_hit_remains(self):
        from studio.momentum import shape_rhythm
        cuts=[i*.5 for i in range(17)]
        strength=[.5]*16;strength[7]=1.
        new,_,_=shape_rhythm(cuts,strength,.5,[(0,8,"high")])
        self.assertIn(3.5,new)


class CutAccentEvidenceTests(unittest.TestCase):
    """Numeric analyzer output only; no waveform or recording is created."""

    def cuts(self, moments=None, strength=.60, events=None):
        import random
        from types import SimpleNamespace
        from unittest.mock import patch
        import editor_ai as editor
        actual = [(10.5, 'kick', strength), (11., 'snare', strength),
                  (11.5, 'kick', strength), (12., 'snare', strength)]
        music = dict(start=10., period=.5, rms=np.full(28, -18.),
                     beats=np.arange(.5, 4., .5), strength=np.full(7, .35),
                     acc=dict(events=actual if events is None else events),
                     moments=moments or {})
        style = dict(shot=.5)
        with patch.object(editor, 'load_ref_db', return_value=SimpleNamespace(ok=False)):
            cuts, strengths = editor.montage_cuts(4., style, music, random.Random(1))
        return cuts, strengths, style['_cut_on_hit']

    def test_isolated_vocal_and_bass_labels_cannot_confirm_themselves(self):
        # 130 ms away from the actual kick/snare. The labels used to move
        # both cuts onto themselves and falsely count them as measured hits.
        cuts, strengths, report = self.cuts(dict(vocal_entries=[10.63], bass_hits=[11.13]))
        base_cuts, base_strengths, base_report = self.cuts()
        self.assertEqual((cuts, strengths, report), (base_cuts, base_strengths, base_report))
        self.assertEqual(cuts[1:5], [.5, 1., 1.5, 2.])
        self.assertEqual(report, [4, 7])
        actual = np.array([.5, 1., 1.5, 2.])
        self.assertEqual(sum(bool(np.any(abs(actual - c) <= 1/60)) for c in cuts[1:-1]), report[0])

    def test_corroborated_cues_keep_measured_percussion_timestamps(self):
        cuts, strengths, report = self.cuts(dict(vocal_entries=[10.54], bass_hits=[11.02]))
        self.assertEqual(cuts, self.cuts()[0])
        self.assertEqual(strengths[1:3], [1., .95])
        self.assertEqual(report, [4, 7])

    def test_no_strong_percussion_cannot_be_promoted_by_a_structural_label(self):
        markers = dict(vocal_entries=[10.54], bass_hits=[11.02])
        self.assertEqual(self.cuts(markers, strength=.40), self.cuts(strength=.40))
        # A vocal cue, bass cue, or a nearby hi-hat is not a qualifying
        # kick/snare hit for this particular snap rule.
        events = [(10.55, 'hat', 1.)]
        self.assertEqual(self.cuts(markers, events=events), self.cuts(events=events))
        self.assertEqual(self.cuts(markers, events=[])[2], [0, 0])


class AttackOnsetClock(unittest.TestCase):
    """Use numeric measured RMS controls and silent inputs, never a waveform."""

    def estimate(self, runs, offset=0.):
        from unittest.mock import patch
        from studio import momentum
        level=np.zeros(200)
        for start,values in runs.items():
            level[start:start+len(values)]=values
        # Model only the detector's measured 5 ms RMS envelope. The input
        # samples remain exactly silent; no real or synthesized audio.
        with patch.object(momentum.np,'sqrt',return_value=level) as measurement:
            events=momentum.attacks(dict(start=offset,audio=np.zeros((2000,2))),1.,1000)
        power=measurement.call_args.args[0]
        self.assertEqual(len(power),200)
        self.assertFalse(np.any(power))
        return events

    def test_suppression_uses_returned_onset_instead_of_later_crest(self):
        rows={65:[.5,.9,.35,.5,.5,.35],80:[.35,.35,.9,1.,.9,1.,1.],140:[.9,.35,.5,.75,1.,1.]}
        # Raw crest bin 82 appeared >80 ms from onset bin 65, but its
        # recovered onset bin 80 is only 75 ms away. Keep the stronger one.
        events=self.estimate(rows)
        self.assertEqual(events,[(.325,.8375),(.7,.9)])
        self.assertTrue(np.all(np.diff([t for t,g in events])>=.08-1e-12))
        self.assertEqual(self.estimate(rows,offset=1.),events)

    def test_valid_earlier_onset_is_retained_and_actual_cut_lands_nearest_frame(self):
        rows={65:[.75,1.,.2],81:[1.,.35,.2,.5,.75],140:[.35,1.,.75,.35,1.,1.,.5]}
        # Stronger onset 81 is examined first. Crest 66 was only 75 ms
        # from 81, yet the backtracked onset 65 is a full 80 ms away.
        events=self.estimate(rows,offset=.45)
        self.assertEqual(events,[(.325,.90625),(.405,1.),(.7,.95625)])
        cuts,weights=refine([0.,.33,1.],[1.,.3],events,.5,0.,60)
        self.assertEqual(cuts,[0.,20/60,1.])
        self.assertLessEqual(abs(cuts[1]-.325),.5/60+1e-12)
        self.assertEqual(weights,[1.,.90625])

    def test_silent_features_still_do_not_claim_attacks_or_cuts(self):
        self.assertEqual(self.estimate({}),[])
        original=[0.,.33,1.]
        weights=[1.,.3]
        self.assertEqual(refine(original,weights,[],.5,0.,60),(original,weights))
