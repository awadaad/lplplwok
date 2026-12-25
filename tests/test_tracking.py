import unittest
import numpy as np
from studio.tracking import foreground_path, scene_window
from evaluation.measure import drift_stats, register_crop


class TrackingTests(unittest.TestCase):
    def moving(self, gap=(), rival=False):
        frames = []
        for i in range(30):
            image = np.full((108,192),130,np.uint8)
            image[10:30,40:90] = 220
            x = 25+i*4
            if i not in gap:
                image[44:60,x:x+22] = 240
            if rival:
                image[70:86,x:x+22] = 15
            frames.append(image)
        return frames

    def test_occlusion_both_polarities(self):
        frames = self.moving(range(11,18))
        for seq in (frames,[255-f for f in frames]):
            path = foreground_path(seq,15,.3)
            self.assertLess(max(abs(x*192-36-i*4) for i,(_,x) in enumerate(path)),3)

    def test_ambiguous_or_unconfirmed(self):
        for frames in (self.moving(rival=True),self.moving(range(9,24)),
                       self.moving(range(24,30)),self.moving()[:8]):
            self.assertIsNone(foreground_path(frames,15,.3))

    def test_window(self):
        info = dict(cut_times=[3.,6.],duration=9.)
        self.assertEqual(scene_window(info,3.2,.6),(3.,3.))
        self.assertIsNone(scene_window(info,2.8,.6))
        self.assertIsNone(scene_window(info,3.,2.))

    def test_exact_contiguous_proposal_never_crosses_intended_or_known_cut(self):
        import copy
        from editor_ai import shot
        from studio.tracking import contiguous_window
        plan=[shot(0,.1,1.2,t0=0.,zoom="static",zi=0.),
              shot(0,1.3,1.2,t0=1.2,zoom="static",zi=0.)]
        info=dict(duration=3.,fps=30.,cut_times=[])
        for i in (0,1):self.assertEqual(contiguous_window(plan,i,info,[36,36],30),(.1,2.4))
        self.assertIsNone(contiguous_window(plan,0,dict(info,cut_times=[1.3]),[36,36],30))
        self.assertIsNone(contiguous_window(plan,0,dict(info,duration=2.5),[36,36],30))
        self.assertIsNone(contiguous_window(plan,0,info,[35,37],30))
        for differences in (dict(src=1),dict(s=1.4),dict(t0=1.3),dict(zoom="push"),dict(zi=.1),
                            dict(face=True),dict(speed=.9,span=1.08),dict(tin="whip"),dict(tin="hard"),
                            dict(story_target=dict(source=0,at=1.5)),dict(hit_sync=0.),dict(no_track=True),
                            dict(hits=[(.1,"strobe",3,None)])):
            with self.subTest(differences=differences):
                revised=copy.deepcopy(plan);revised[1].update(differences)
                self.assertIsNone(contiguous_window(revised,0,info,[36,36],30))
                self.assertIsNone(contiguous_window(revised,1,info,[36,36],30))

    def test_short_face_track(self):
        from editor_ai import pick_subject
        track = dict(e=np.ones(6),x=np.full(6,.4),sh=np.ones(6),px=.4)
        np.testing.assert_allclose(pick_subject([track],6,.4,.6),.4)

    def test_registration(self):
        im = np.random.default_rng(42).integers(0,255,(90,200,3),dtype=np.uint8)
        self.assertEqual(register_crop(im,im[:,50:110])[0],80)
        with self.assertRaises(ValueError):
            register_crop(im,im[:,50:110]*0)

    def test_recovery_requires_three_frames(self):
        trace = [dict(offset=v,cover='clear' if i else 'hidden',radius=.2)
                 for i,v in enumerate([1.,0.,.9,.05,.01,.04])]
        stats = drift_stats(trace,30)
        self.assertEqual(stats['fully_out'],1)
        self.assertEqual(stats['recovery_ms'],[66.7])
        self.assertEqual(drift_stats(trace[:-1],30)['recovery_ms'],[None])
