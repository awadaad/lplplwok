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
