import copy
import unittest
import numpy as np
from studio import score,critic


class CriticTests(unittest.TestCase):
    def test_selected_excerpt_not_just_any_sound(self):
        rng=np.random.default_rng(42)
        track=rng.normal(size=(48000*8,2)).astype('f')*.1
        effects=rng.normal(size=(48000*4,2)).astype('f')*.04
        music=dict(audio=track,start=4.)
        ref,proof=score.excerpt(music,4,dict(title='choice'))
        self.assertEqual(proof['start_sample'],192000)
        self.assertTrue(score.verify(ref,ref+effects)['verified'])
        for shift in (-96,96):
            shifted=np.roll(ref,shift,axis=0)
            self.assertFalse(score.verify(ref,shifted,exact=True)['verified'])
        for wrong in (effects,track[:len(ref)],np.zeros_like(effects)):
            self.assertFalse(score.verify(ref,wrong)['verified'])
        self.assertFalse(score.verify(None,effects)['verified'])

    def test_guard(self):
        old=dict(frames=120,av_length_gap_s=0,video_error_s=0,over_full_scale=0,
                 faults_s={'soft':[]},near_static_s=[],silent=False,audio_hash='a',
                 soundtrack=dict(verified=True),watch=dict(joins=[dict(index=1,cost=.7)],mean_cost=.7))
        new=copy.deepcopy(old)
        new['watch']=dict(joins=[dict(index=1,cost=.4)],mean_cost=.4)
        self.assertTrue(critic.accept(old,new,1))
        self.assertFalse(critic.accept(old,old,1))
        for change in (dict(audio_hash='b'),dict(frames=119),dict(over_full_scale=1),
                       dict(faults_s={'soft':[1]}),dict(soundtrack=dict(verified=False))):
            self.assertFalse(critic.accept(old,dict(new,**change),1))

    def test_visible_washout(self):
        frames=np.tile(np.array([40,200],dtype='uint8'),(90,20,16))
        frames[30]=255
        track=np.zeros(144000*2)
        track[96000:96500]=.8
        report=critic.watch(frames,track,30,[{},dict(t0=1,tin='flash'),dict(t0=2,tin='zoom')])
        self.assertEqual(report['weak']['time_s'],1.)
        self.assertGreater(report['weak']['accent'],.9)


class ShotRepairTests(unittest.TestCase):
    def test_repair_must_improve_without_new_defects(self):
        from studio.critic import accept_shot_repair
        before = dict(frozen=[1], black=[], flashcut=[2], repeat=[], soft=[])
        self.assertTrue(accept_shot_repair(before, dict(before, frozen=[])))
        self.assertFalse(accept_shot_repair(before, dict(before)))
        self.assertFalse(accept_shot_repair(before, dict(before, frozen=[], black=[1])))
        self.assertFalse(accept_shot_repair(before, dict(before, frozen=[], flashcut=[3])))
