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
            self.assertEqual(self.editor.subject_category(dict(name=name)), 'rap')
            self.assertNotIn('preset', opts)
            self.assertNotIn('intent', opts)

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
