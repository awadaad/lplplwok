"""Offline behavior and integration tests; no model, media or network."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import random

import numpy as np
from studio import director,references,scoped_references as scoped,telegram_evidence

ROOT=Path(__file__).resolve().parents[1]
FIXTURES=ROOT/'evaluation/scoped_advice_cases.json'
FIXTURE_SHA256='a07561ad7462c99250351c47e51a2f7f4e9de1ae7eb9aab7b05b606d68fd9bf4'  # pragma: allowlist secret -- preregistered fixture digest


def card(n,source,t,before,after,*,fits=None):
    return dict(n=n,source=source,at=t,observed='portrait',
                fits=list(director.STORY_PHASES) if fits is None else fits,
                temporal=dict(source=source,at=t,before=before,after=after,status='model advisory'))


class ScopedVisualAdvice(unittest.TestCase):
    def setUp(self):
        self.rows=scoped.snapshot()

    def test_locked_brief_matches_and_abstention(self):
        raw=FIXTURES.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),FIXTURE_SHA256)
        cases=json.loads(raw)['cases']
        self.assertEqual(len(cases),30)
        for c in cases:
            with self.subTest(topic=c['topic'],brief=c['brief']):
                advice=scoped.match(c['topic'],c['brief'],self.rows)
                self.assertEqual(advice['work_key'] if advice else None,c['expected'])
                if advice:
                    self.assertEqual(advice['mode'],scoped.MODE)
                    self.assertNotIn('profile',advice)
                    self.assertNotIn('shot',advice)
                    self.assertNotIn('bpm',advice)
                    self.assertNotIn('learned',advice)
        self.assertEqual(len(self.rows),3)
        self.assertEqual(len({r['cohort'] for r in self.rows}),1)

    def test_validate_rejects_bad_scope_audio_and_dedups_seed_titles(self):
        raw=json.loads(scoped.EVIDENCE.read_text('utf-8'))
        for mut in (
            lambda x:x.update(audio_requests=1),
            lambda x:x['sources'][0].update(full_source_sha256='0'*64),
            lambda x:x['sources'][0]['scope'][0].__setitem__(1,121),
            lambda x:x['sources'][0]['manual_review']['observed_visual_relations'][0].update(times=[0,5]),
            lambda x:x['sources'][0]['observations'][0]['ffprobe']['streams'].append({'codec_type':'audio'}),
            lambda x:x['sources'][0]['observations'][0]['segment']['moof'].update(track=2),
            lambda x:x['sources'][1]['mpd'].update(sha256=x['sources'][0]['mpd']['sha256']),
            lambda x:x['sources'][0]['observations'][0]['segment'].update(verified_picture_only_before_mdat=False),
        ):
            copy_raw=copy.deepcopy(raw);mut(copy_raw)
            with self.assertRaises((ValueError,TypeError,KeyError)):scoped.validate(copy_raw)
        self.assertEqual([x['work_key'] for x in scoped.validate(raw,['Big Buck Bunny'])],
                         ['ElephantsDream','TearsOfSteel'])
        with tempfile.TemporaryDirectory() as d:
            evidence=Path(d)/'evidence.json';evidence.write_bytes(scoped.EVIDENCE.read_bytes()+b' ')
            with mock.patch.object(scoped,'EVIDENCE',evidence):
                self.assertIsNone(scoped.match('Big Buck Bunny','edit'))
                self.assertIsNone(scoped.inventory())

    def test_eligible_actual_source_gate_and_projection(self):
        advice=scoped.match('animated woodland animals','rabbit reaction closeup')
        good=[card(1,0,1.5,'white rabbit in meadow','rabbit looks left'),
              card(2,1,1.5,'woodland tree','animal beside tree')]
        result=scoped.for_cards(advice,good)
        self.assertEqual(set(result),{'title','observed_relationship','scope'})
        self.assertIn('rabbit',result['observed_relationship'])
        self.assertNotIn('471',json.dumps(result))
        self.assertNotIn('pace',result['observed_relationship'])
        # Same matching brief, incompatible actual rows, missing observations,
        # wrong source/time, only one eligible card, or altered advice abstain.
        unrelated=[card(1,0,1.5,'basketball athlete','person jumps'),
                   card(2,1,1.5,'car','vehicle rolling')]
        bad_clock=copy.deepcopy(good);bad_clock[1]['temporal']['at']=8
        bad_source=copy.deepcopy(good);bad_source[1]['temporal']['source']=4
        wrong=copy.deepcopy(advice);wrong['relationship']['observed_relationship']='Invented effect'
        for cards in (unrelated,good[:1],[good[0],dict(good[1],fits=[])],
                      [dict(c,temporal=None) for c in good],bad_clock,bad_source,
                      [good[0],unrelated[1]]):
            self.assertIsNone(scoped.for_cards(advice,cards))
        self.assertIsNone(scoped.for_cards(wrong,good))
        # Two actual, differently described source observations, not a title
        # or generic portrait label alone, are required.
        dream=scoped.match('industrial fantasy animation','machines and character reaction')
        good_dream=[card(1,0,1.,'person looks upward','character reacts'),
                    card(2,1,2.,'mechanical machine','machine lights shift')]
        self.assertIsNotNone(scoped.for_cards(dream,good_dream))
        steel=scoped.match('cinematic dialogue','shot reverse shot between actors')
        self.assertIsNotNone(scoped.for_cards(steel,[card(1,0,1.,'woman looks up','woman face'),
                    card(2,1,2.,'man in portrait','man looks away')]))
        # No model or image requests are made anywhere in this projection.
        self.assertIsNone(scoped.for_cards(steel,[dict(n=1,source=0,at=1.,fits=['hook'],observed='portrait'),
                    dict(n=2,source=1,at=1.,fits=['payoff'],observed='face')]))

    def test_actual_plan_route_same_source_data_and_anchor_constraints(self):
        import editor_ai as e
        advice=scoped.match('animated woodland animals','rabbit reaction closeup')
        context={'subject':'animated woodland animals','brief':'rabbit reaction closeup',
                 'reference':{'shot':.7},'reference_profiles':[]}
        def run(advice,source_match):
            ans=[dict(dur=6.,motion=np.linspace(.2+i*.2,1+i*.2,24),
                      facesize=np.full(24,.1+i*.04),scene=np.zeros(24),score=np.ones(24))
                 for i in range(5)]
            candidates=[dict(si=i,t=t,v=float(10-i),inten=.5,face=.2)
                        for i in range(5) for t in (1.5,3.5)]
            prompts=[];source_ctx=[]
            def observed(pool,frames,analyses,srcs,ctx,ask):
                source_ctx.append(copy.deepcopy(ctx))
                result={}
                for j,c in enumerate(pool):
                    # Synthetic literal output fixture from existing accepted
                    # observer, no real recognition or new model call.
                    before='rabbit in meadow' if source_match else 'basketball player'
                    after='rabbit beside tree' if source_match else 'athlete moving'
                    result[j]=dict(n=j+1,source=c['si'],at=round(c['t'],4),role='reaction',
                                   before=before,after=after,measured_impulse=None,status='model advisory')
                return result
            def direct(prompt,images):
                prompts.append(prompt)
                data=json.loads(prompt.split('Data: ',1)[1])
                self.assertEqual(images,['sheet'])
                chosen={};used=set()
                for phase in director.STORY_PHASES:
                    c=next(c for c in data['cards'] if phase in c['fits'] and c['source'] not in used)
                    chosen[phase]=c['n'];used.add(c['source'])
                return dict(chosen,intent='Grounded contrast')
            story={}
            with mock.patch.object(e,'grab_frame',return_value=np.zeros((20,20,3),np.uint8)), \
                 mock.patch.object(e,'shot_desc',return_value=None), \
                 mock.patch.object(e,'vision_describe',return_value=None), \
                 mock.patch.object(e,'aesthetic_scores',return_value=None), \
                 mock.patch.object(e,'window_penalty',return_value=0.), \
                 mock.patch.object(e,'grid_jpeg',return_value='sheet'), \
                 mock.patch.object(e,'observe_action_rows',side_effect=observed):
                order=e.plan_by_roles(ans,candidates,[0.,1.,2.,3.,4.],[1.]*4,None,4.,'hype',None,1.,[],
                                      random.Random(1),['x']*5,story=story,story_context=context,
                                      ask_story=direct,temporal=True,scoped_advice=advice)
            self.assertEqual(story['status'],'directed')
            self.assertEqual(source_ctx,[context])
            self.assertEqual(len(prompts),1)
            for phase,slot in story['slots'].items():
                _,si,t=order[slot]
                self.assertEqual((si,t),(story['anchors'][phase]['source'],story['anchors'][phase]['at']))
            return story,order,prompts[0]
        base,order,prompt=run(None,True)
        related,order2,prompt2=run(advice,True)
        self.assertEqual(order,order2) # Same source recognition/eligible rows/model answer => same numeric plan.
        self.assertIn('scoped_visual_advice',related)
        self.assertNotIn('scoped_visual_advice',base)
        self.assertEqual(base['anchors'],related['anchors'])
        p=json.loads(prompt.split('Data: ',1)[1]);q=json.loads(prompt2.split('Data: ',1)[1])
        used=q['context'].pop('scoped_visual_advice')
        self.assertEqual(set(used),{'title','observed_relationship','scope'})
        self.assertEqual(p,q)
        self.assertIn('never infer subject, facts, timing, audio, effects, motion',prompt2)
        base_bad,order_bad,prompt_bad=run(None,False)
        unrelated,order_bad2,prompt_bad2=run(advice,False)
        self.assertEqual(prompt_bad,prompt_bad2)
        self.assertEqual(order_bad,order_bad2)
        self.assertEqual(base_bad,unrelated)
        self.assertNotIn('scoped_visual_advice',unrelated)

    def test_director_validation_is_not_relaxed_by_advice(self):
        cards=[card(1,0,1.,'rabbit','rabbit beside tree'),
               card(2,1,1.,'woods','rabbit in meadow'),card(3,2,1.,'rabbit','rabbit')]
        advice=scoped.for_cards(scoped.match('Big Buck Bunny','edit'),cards)
        self.assertIsNotNone(advice)
        bad=dict(hook=1,payoff=9,resolution=3,intent='Invent unavailable payoff')
        for raw in [bad,dict(bad,payoff=1),dict(bad,payoff=2,command='bad')]:
            ask=mock.Mock(return_value=raw)
            self.assertIsNone(director.story_treatment(cards,{}, {},ask,'sheet',scoped_advice=advice))
            self.assertEqual(ask.call_count,1)
        # An absent/invalid advisory does not alter the old prompt.
        ask1=mock.Mock(return_value=bad);ask2=mock.Mock(return_value=bad)
        director.story_treatment(cards,{}, {},ask1,'sheet')
        director.story_treatment(cards,{}, {},ask2,'sheet',scoped_advice={'title':'fake','shot':1})
        self.assertEqual(ask1.call_args.args[0],ask2.call_args.args[0])

    def test_readonly_inventory_count_and_measured_prior_unchanged(self):
        import editor_ai as e
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);cache=root/'cache';cache.mkdir()
            path=cache/'reference_index.sqlite3'
            with references.Index(path) as idx:
                self.assertEqual(idx.bootstrap_seed(),68)
                baseline=idx.stats()
                cohort=idx.cohort_stats()
            before=path.read_bytes()
            report=telegram_evidence.library_report(cache,root,'rap Tupac',now=1700000000)
            self.assertIn('Unique measured profiles: 68',report)
            self.assertIn('Separate scoped visual works: 3 (not measured-profile votes)',report)
            self.assertIn('Brief scoped visual advisory: no narrow match',report)
            positive=telegram_evidence.library_report(cache,root,'cinema Tears of Steel visual edit',now=1700000000)
            self.assertIn('Brief scoped visual advisory: one possible match',positive)
            self.assertNotIn('https://',positive)
            self.assertEqual(path.read_bytes(),before)
            with references.Index(path) as idx:
                self.assertEqual(idx.stats(),baseline)
                self.assertEqual(idx.cohort_stats(),cohort)
            prior=dict(shot=.7,palette='film',hits=.4)
            self.assertEqual(e.reference_style(prior,None),prior)
            # Scope projection has no learned flag or numeric metrics and does
            # not participate in Index or the reference-style prior.
            self.assertEqual(e.reference_style(prior,scoped.match('Big Buck Bunny','edit')),prior)
