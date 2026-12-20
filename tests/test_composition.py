import unittest

import numpy as np

from studio.composition import Track, Reveal, direct


class CompositionTests(unittest.TestCase):
    def test_subframe_and_clamping(self):
        track = Track(((0.,1.), (.5,1.1),(1.,1.)), 1., 1.1, (.25,.25,.75,.75))
        self.assertEqual([track.sample(t) for t in (-1,0,.5,1,1.2)], [1.,1.,1.1,1.,1.])
        self.assertAlmostEqual(track.sample(.5/60),1+.1/60)
        self.assertAlmostEqual(track.sample(.75),1.05)

    def test_invalid_keyframes(self):
        for keys in [(), ((0.,2.),), ((0.,1.),(0.,1.)), ((float('nan'),1.),), ((-1.,1.),)]:
            with self.assertRaises(ValueError):
                Track(keys,1.,1.2)
        with self.assertRaises(ValueError):
            Track(((0.,1.),),1.,1.2,(0,0,1,1.5))

    def test_framing_and_determinism(self):
        layer = Reveal.at(.4, 1.)
        close = np.full((640,360,3),100,np.uint8)
        source = np.zeros((360,640,3),np.uint8)
        source[172:188,412:428] = 220
        def draw(t):
            return layer.composite(close, source, t, 420, 180)
        self.assertIs(draw(.01),close)
        self.assertIs(draw(1.),close)
        self.assertEqual(draw(.4)[320,180,0],220)
        self.assertLess(draw(.4)[5,5,0],100)
        self.assertTrue(np.all(close==100))
        for t in np.arange(60)/60:
            self.assertTrue(1 <= layer.camera.sample(t) <= 1.15)
            np.testing.assert_array_equal(draw(t),draw(t))

    def test_one_measured_hit_after_rounding(self):
        plan = [dict(src=0,dur=.49),dict(src=0,dur=1.),dict(src=0,dur=1.5)]
        info = [dict(w=640,h=360)]
        music = [(.2,1.),(1.01,.8),(2.1,.4)]
        direct(plan,info,music,30,'aura',True)
        self.assertEqual([s.get('reveal_s') for s in plan],[None,.5,None])
        direct(plan,info,music,30,'sad',True)
        self.assertFalse(any('reveal_s' in s for s in plan))

    def test_skip_conflicting_shots(self):
        for key in ('tmpl','card','censor','fx3d','echo','dialogue','loop_tail'):
            plan = [dict(src=0,dur=2.,**{key:True})]
            direct(plan,[dict(w=640,h=360)],[(.5,1.)],30,'hard',True)
            self.assertNotIn('reveal_s',plan[0])

    def test_no_double_zoom(self):
        from editor_ai import camera
        layer = Reveal.at(.45,1.)
        shot = dict(zoom='shake',impact=True,beats=[.45],base=1.5,_reveal=layer)
        self.assertEqual(camera(shot,.45,1.,0), (1.13,0.,0.,0.))

    def test_skip_missing_attack_or_landscape(self):
        plan = [dict(src=0,dur=2.)]
        for events, portrait in (([],True), ([(.4,1)],False), ([(.3,float("nan"))],True)):
            direct(plan,[dict(w=640,h=360)],events,30,'aura',portrait)
            self.assertNotIn('reveal_s',plan[0])

    def test_content_is_continuous_across_panel_edges(self):
        layer = Reveal.at(.45,1.3)
        source = np.zeros((360,640,3),np.uint8)
        source[130:230,270:370] = 255
        close = np.zeros((640,360,3),np.uint8)
        close[220:420,80:280] = 255
        for t in np.arange(78)/60:
            frame = layer.composite(close, source, t, 320, 180)
            active = frame[:,180,0] > 170
            self.assertTrue(active[320])
            self.assertEqual(np.count_nonzero(np.diff(active)),2)
