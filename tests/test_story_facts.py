import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import cv2
import numpy as np

from studio import director, factual_constraints as fc, story_facts

BRIEF='Show a red panel, then a green panel, finally a blue panel. Preserve natural chronology.'
FAMILY='A moving silent short that follows a couple from early pregnancy through the growing belly to the two parents holding their newborn baby. Build anticipation, deliver the clearly visible baby reveal as the conclusion, preserve natural chronology and do not generate audio.'
PIN=('loopback','test-only-oracle-not-a-model','b'*64)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def fixture(specs=((3,0,'red'),(1,1,'green'),(2,2,'blue'))):
    colors={'red':(0,0,255),'green':(0,255,0),'blue':(255,0,0),'unknown':(120,120,120)}
    rows=[]
    for id_, frame, color in specs:
        raw=cv2.imencode('.jpg',np.full((96,128,3),colors[color],np.uint8))[1].tobytes()
        sample=fc.Sample(id_,'a'*64,frame,frame*1000000,digest(raw))
        rows.append((fc.Card(sample,(1,2,3)),base64.b64encode(raw).decode('ascii')))
    return tuple(rows)


class StoryFactsTests(unittest.TestCase):
    def ask(self, change=None, duplicate=False):
        calls=[]
        def ask(prompt,images,schema,accept,timeout):
            self.assertLessEqual(timeout,story_facts.MAX_REQUEST_SECONDS)
            self.assertTrue(story_facts.is_prompt(prompt))
            # Exact mock receipt; never assert actual inference occurred.
            receipt=digest(json.dumps([prompt,images,schema],sort_keys=True).encode())
            if duplicate:receipt='f'*64
            calls.append((prompt,images,receipt))
            if not images:
                answer={'verdict':'complete'}
            else:
                self.assertEqual(len(images),1)
                self.assertNotIn('actual dominant color',prompt)
                image=cv2.imdecode(np.frombuffer(base64.b64decode(images[0]),np.uint8),cv2.IMREAD_COLOR)
                means=image.mean(axis=(0,1)); order='bgr'; rgb=order[int(np.argmax(means))]
                color={'b':'blue','g':'green','r':'red'}[rgb] if max(means)-min(means)>100 else 'unknown'
                fields=json.loads(prompt.split('Conditions: ')[1])
                self.assertNotIn('card_id',fields);self.assertNotIn('source_frame',fields)
                answer={k:{'verdict':'uncertain' if color=='unknown' else 'visible' if color in v else 'contradicted',
                           'cue':f'actual dominant color {color}'} for k,v in fields.items()}
                if change:answer=change(prompt,color,answer)
            self.assertTrue(accept(answer))
            return answer,receipt
        return ask,calls

    def test_literal_exact_family_and_regular_three_stage(self):
        self.assertEqual([x.quote for x in story_facts.literal_stages(FAMILY)],
            ['early pregnancy','the growing belly','the two parents holding their newborn baby'])
        self.assertEqual([x.quote for x in story_facts.literal_stages(BRIEF)],
            ['a red panel','a green panel','a blue panel'])
        self.assertTrue(director.explicit_chronology(FAMILY))
        self.assertIsNone(story_facts.literal_stages('Create a jaw-dropping montage. Keep chronological order.'))
        self.assertIsNone(story_facts.literal_stages('Go from red to blue.'))
        self.assertFalse(director.explicit_chronology('Show a red panel, then a green panel, finally a blue panel. Use a flashback.'))

    def test_blind_exact_requests_and_swapped_card_order(self):
        for cards in (fixture(),tuple(reversed(fixture()))):
            ask,calls=self.ask();audit={}
            answer=story_facts.assemble_story(BRIEF,cards,PIN,ask,audit)
            self.assertEqual(answer.status,'unique',audit)
            self.assertEqual([s.card_id for s in answer.arc],[3,1,2])
            self.assertEqual(len(calls),8)
            self.assertEqual(len(set(x[2] for x in calls)),8)
            self.assertEqual(audit['corroborated_facts'],9)
            self.assertEqual(audit['model_sha256'],PIN[2])
            self.assertIn('same weights',audit['verification_scope'])
            self.assertNotIn('actual dominant color',json.dumps(audit))
            self.assertEqual([x['source_frame'] for x in audit['selected_samples']],[0,1,2])
            self.assertEqual(list(json.loads(calls[2][0].split('Conditions: ')[1])),
                             list(reversed(list(json.loads(calls[3][0].split('Conditions: ')[1])))))

    def test_unknown_equal_reversed_and_disagreement_do_not_choose(self):
        specs=[((3,0,'red'),(1,1,'unknown'),(2,2,'blue')),
               ((3,0,'red'),(1,1,'green'),(2,2,'blue'),(4,3,'blue')),
               ((3,2,'red'),(1,1,'green'),(2,0,'blue'))]
        for spec in specs:
            ask,_=self.ask();audit={}
            self.assertEqual(story_facts.assemble_story(BRIEF,fixture(spec),PIN,ask,audit).status,'abstain',audit)
        def disagree(prompt,color,a):
            if color=='green' and prompt.startswith('Independently re-observe'):
                return {k:{'verdict':'uncertain','cue':''} for k in a}
            return a
        ask,_=self.ask(disagree);audit={}
        self.assertEqual(story_facts.assemble_story(BRIEF,fixture(),PIN,ask,audit).status,'abstain',audit)
        self.assertIn(audit['reason'],('unconfirmed_required_fact','ambiguous_possible_arcs'))

    def test_duplicate_request_receipt_tampered_images_and_model(self):
        ask,calls=self.ask(duplicate=True);audit={}
        self.assertEqual(story_facts.assemble_story(BRIEF,fixture(),PIN,ask,audit).status,'abstain')
        self.assertEqual(len(calls),2)
        cards=list(fixture());cards[0]=(cards[0][0],cards[1][1])
        ask,calls=self.ask();audit={}
        self.assertEqual(story_facts.assemble_story(BRIEF,tuple(cards),PIN,ask,audit).reason,'image_receipt_mismatch')
        self.assertFalse(calls)
        self.assertEqual(story_facts.assemble_story(BRIEF,fixture(),None,ask,audit).reason,'unverified_model')
        self.assertFalse(calls)

    def test_nonobservational_cues_cannot_eliminate_other_possible_cards(self):
        keys=['one']
        for cue in ('.','unknown','not visible','not shown','no newborn present','no evidence of a star','not seen','cannot see the inside','without a visible baby'):
            for verdict in ('visible','contradicted'):
                self.assertFalse(story_facts._facts_valid({'one':{'verdict':verdict,'cue':cue}},keys),cue)
        self.assertTrue(story_facts._facts_valid({'one':{'verdict':'contradicted','cue':'bright red panel'}},keys))
        self.assertTrue(story_facts._facts_valid({'one':{'verdict':'uncertain','cue':''}},keys))
        cards=fixture();dup=cards+(cards[0],)
        ask,calls=self.ask();audit={}
        self.assertEqual(story_facts.assemble_story(BRIEF,dup,PIN,ask,audit).reason,'duplicate_or_invalid_card')
        self.assertFalse(calls)

    def test_actual_absence_cues_downgrade_only_their_own_fields(self):
        # Literal actual public silent fixture model cues from bounded CPU
        # replay run 51775968362/job160064058146; this is an offline
        # validation regression, not another model call or semantic oracle.
        absent=(
            "There is no newborn baby visible in the image; only two adults are present.",
            "There is no newborn baby visible in the image. The two adults are holding hands and standing, with no child present.",
            "The woman's belly is not visibly enlarged or pregnant; her posture and clothing do not suggest pregnancy.",
            "There is no newborn baby visible in the image. The couple is standing, not holding a baby.",
            "The woman is holding a baby, not visibly pregnant with a growing belly.",
            "The woman is holding a baby, not visibly pregnant in early pregnancy.",
            "There is no newborn baby visible in the image. The two adults are present, but no infant is visible.",
        )
        for cue in absent:
            row={"verdict":"contradicted","cue":cue}
            self.assertTrue(story_facts._facts_shape_valid({"x":row},["x"]),cue)
            self.assertFalse(story_facts._facts_valid({"x":row},["x"]),cue)
            self.assertEqual(story_facts._effective_fact(row)[0],"uncertain",cue)
        # Keep concrete compatible/incompatible visible states; this is
        # only a cue floor, not actual proof of identity or parent relation.
        for verdict,cue in (
            ("visible","The man and woman are holding a baby between them, standing close together."),
            ("visible","The woman has a visibly large, rounded belly, consistent with late-stage pregnancy, not early pregnancy."),
            ("contradicted","A fully visible empty interior of an open blue box"),
            ("contradicted","Bright red panel fills the image"),
            ("contradicted","The lid is closed, not open"),
        ):
            row={"verdict":verdict,"cue":cue}
            self.assertEqual(story_facts._effective_fact(row),(verdict,None))
            self.assertTrue(story_facts._facts_valid({"x":row},["x"]))
        for row in ({"verdict":"hallucinated","cue":"Bright panel"},{"verdict":"visible","cue":"a"*121},
                    {"verdict":"visible"},{"verdict":"visible","cue":3}):
            self.assertFalse(story_facts._facts_shape_valid({"x":row},["x"]))

    def test_mixed_typed_reply_preserves_positive_and_ambiguous_alternatives(self):
        keys={stage.quote:stage.required[0].field for stage in story_facts.literal_stages(BRIEF)}
        def mixed(prompt,color,answer):
            if color=="red":
                answer[keys["a green panel"]]={"verdict":"contradicted",
                    "cue":"There is no green panel visible in the image; only red is present."}
            return answer
        ask,calls=self.ask(mixed);audit={}
        answer=story_facts.assemble_story(BRIEF,fixture(),PIN,ask,audit)
        self.assertEqual(answer.status,"unique",audit)
        self.assertEqual([x.card_id for x in answer.arc],[3,1,2])
        self.assertEqual(len(calls),8)
        row=next(x for x in audit["fact_receipts"] if x["card_id"]==3)
        k=keys["a green panel"]
        self.assertEqual(row["reported_fields"][k],("contradicted","contradicted"))
        self.assertEqual(row["fields"][k],("uncertain","uncertain"))
        self.assertTrue(all(row["cue_normalization"][k]))
        self.assertEqual(row["fields"][keys["a red panel"]],("visible","visible"))
        self.assertEqual(audit["corroborated_facts"],8)
        self.assertNotIn("There is no green panel",json.dumps(audit))
        self.assertEqual(row["cue_sha256"][k],(digest(b"There is no green panel visible in the image; only red is present."),)*2)
        # A fourth uncertain eligible card cannot be eliminated by two
        # repeated absence guesses. It remains a possible resolution.
        def ambiguous(prompt,color,answer):
            if color=="unknown":
                return {k:{"verdict":"contradicted","cue":"There is no requested panel visible in the image."} for k in answer}
            return answer
        ask,calls=self.ask(ambiguous);audit={}
        more=fixture(((3,0,"red"),(1,1,"green"),(2,2,"blue"),(4,3,"unknown")))
        result=story_facts.assemble_story(BRIEF,more,PIN,ask,audit)
        self.assertEqual(result.status,"abstain",audit)
        self.assertEqual(audit["reason"],"ambiguous_possible_arcs")
        row=next(x for x in audit["fact_receipts"] if x["card_id"]==4)
        self.assertEqual(row["rounds"],1)
        self.assertTrue(all(x==("uncertain","not_requested") for x in row["fields"].values()))
        self.assertTrue(all(x==("contradicted","not_requested") for x in row["reported_fields"].values()))
        self.assertEqual(len(calls),9)
        self.assertEqual(audit["corroborated_facts"],9)

    def test_request_budget_stops_additional_calls(self):
        ask,calls=self.ask();ticks=iter((0.,1.,story_facts.MAX_SECONDS+1))
        result=story_facts.assemble_story(BRIEF,fixture(),PIN,ask,{},clock=lambda:next(ticks))
        self.assertEqual(result.status,'abstain');self.assertEqual(len(calls),1)

    def test_exact_vfr_source_frame_pts_and_real_jpeg(self):
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'silent-vfr.mp4'
            proc=e.sh([e.FFMPEG,'-v','error','-f','lavfi','-i','testsrc2=s=160x96:r=10:d=1',
                '-vf',"setpts=if(lt(N\\,5)\\,N\\,5+(N-5)*2)/(10*TB)",'-fps_mode','vfr','-an',
                '-c:v','libx264','-threads','1','-y',str(path)],timeout=30)
            self.assertEqual(proc.returncode,0,proc.stderr)
            index=e._story_frame_index(path,1.4);self.assertIsNotNone(index)
            tb,pts=index
            observed=[round(float(tb*x),2) for x in pts]
            self.assertEqual(observed[:8],[0.,.1,.2,.3,.4,.5,.7,.9])
            frames=[]
            cardrows=[dict(n=i+1,source=0,at=t,fits=["hook"],temporal=None)
                      for i,t in enumerate((.11,.69,.91))]
            checked=[]
            def fits(n,phase,at):
                checked.append((n,phase,at));return not(n==1 and phase=='resolution')
            decoded=e._decode_story_cards(cardrows,[path],[1.4],fits)
            self.assertIsNotNone(decoded)
            cards,actual,hashes=decoded
            self.assertEqual([c.sample.source_frame for c,_ in cards],[1,6,7])
            self.assertEqual([c.sample.source_time_us for c,_ in cards],[100000,700000,900000])
            self.assertEqual([c['at'] for c in actual],[.1,.7,.9])
            self.assertEqual(cards[0][0].fits,(1,2));self.assertEqual(len(checked),9)
            self.assertEqual(hashes[0],digest(path.read_bytes()))
            for card,jpeg in cards:
                raw=base64.b64decode(jpeg);self.assertEqual(digest(raw),card.sample.image_sha256)
                image=cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR)
                self.assertEqual(image.shape[:2],(192,320))
            # Mismatched actual decoded PTS must not be certified.
            self.assertIsNone(e._story_exact_jpeg(path,7,pts[6],tb))
            self.assertIsNone(e._decode_story_cards(cardrows+[dict(cardrows[0],n=4,at=7.)],[path],[1.4],fits))


    def test_actual_positive_origin_cfr_vfr_and_renderer_relative_clock(self):
        import editor_ai as e
        from fractions import Fraction
        with tempfile.TemporaryDirectory() as td:
            for variable in (False,True):
                path=Path(td)/('offset-vfr.mp4' if variable else 'offset-cfr.mp4')
                vf="setpts=if(lt(N\\,5)\\,N\\,5+(N-5)*2)/(10*TB)+0.4/TB" if variable else 'setpts=PTS+0.4/TB'
                proc=e.sh([e.FFMPEG,'-v','error','-f','lavfi','-i','testsrc2=s=160x96:r=10:d=1',
                           '-vf',vf,'-fps_mode','vfr','-an','-c:v','libx264','-threads','1','-y',str(path)],timeout=30)
                self.assertEqual(proc.returncode,0,proc.stderr)
                idx=e._story_frame_index(path,e.media_info(path)['duration']);self.assertIsNotNone(idx)
                tb,ticks=idx;origin=ticks[0]
                self.assertGreater(origin,0);self.assertEqual(float(tb*origin),.4)
                relative=[round(float(tb*(x-origin)),2) for x in ticks]
                if variable:self.assertEqual(relative[:8],[0.,.1,.2,.3,.4,.5,.7,.9])
                else:self.assertEqual(relative[:8],[0.,.1,.2,.3,.4,.5,.6,.7])
                times=(.1,.5,.7);cards=[dict(n=i+1,source=0,at=t,fits=list(director.STORY_PHASES),temporal=None)
                                             for i,t in enumerate(times)]
                diag={}
                with mock.patch.object(e,'sh',wraps=e.sh) as native:
                    decoded=e._decode_story_cards(cards,[path],[e.media_info(path)['duration']],lambda *a:True,diag)
                probes=[c.args[0] for c in native.call_args_list if c.args and '-ss' in c.args[0] and '-vf' in c.args[0]]
                self.assertEqual(len(probes),3)
                self.assertTrue(all(cmd[cmd.index('-vf')+1].startswith('trim=end_frame=1,showinfo,') for cmd in probes))
                self.assertEqual(diag['reason'],'exact_source_clocks_verified');self.assertIsNotNone(decoded)
                samples,actual,_=decoded
                self.assertEqual([x['source_time_us'] for x in actual],[100000,500000,700000])
                self.assertTrue(all(x['source_clock_verified']=='indexed_and_relative_seek' and x['source_origin_pts']==origin for x in actual))
                for x,(card,jpeg) in zip(actual,samples):
                    self.assertEqual(x['source_pts'],ticks[x['source_frame']]);self.assertEqual(round(tb*(x['source_pts']-origin)*1e6),card.sample.source_time_us)
                    self.assertEqual(card.sample.image_sha256,digest(base64.b64decode(jpeg)))
                # Actual relative seek path used by render reader, not nominal
                # FPS: at 0.7s VFR frame ordinal 6, CFR ordinal 7.
                a=actual[-1];self.assertEqual(a['source_frame'],6 if variable else 7)
                image=cv2.imdecode(np.frombuffer(base64.b64decode(samples[-1][1]),np.uint8),cv2.IMREAD_COLOR)
                reader=e.ShotReader(path,320,192,.7,.2,10)
                try:
                    frame=reader.get(0.,False)
                    self.assertLess(float(np.abs(frame.astype(float)-image.astype(float)).mean()),5.)
                finally:reader.gen.close()
                # Deliberately wrong origin would shift a whole visible frame;
                # matching indexed PTS alone may not certify relative seek.
                wrong=origin+int(Fraction(1,5)/tb);diag={}
                self.assertIsNone(e._story_exact_jpeg(path,a['source_frame'],a['source_pts'],tb,wrong,diag))
                self.assertEqual(diag['reason'],'relative_seek_pts_mismatch')

    def test_actual_container_stream_origin_disagreement_fails_closed(self):
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'two-video-clocks.mp4'
            proc=e.sh([e.FFMPEG,'-v','error','-f','lavfi','-i','testsrc2=s=160x96:r=10:d=1',
                       '-f','lavfi','-i','color=blue:s=160x96:r=10:d=1',
                       '-filter_complex','[0:v]setpts=PTS+0.4/TB[v]','-map','[v]','-map','1:v:0',
                       '-fps_mode','passthrough','-an','-c:v','libx264','-threads','1','-y',str(p)],timeout=30)
            self.assertEqual(proc.returncode,0,proc.stderr)
            diag={};self.assertIsNone(e._story_frame_index(p,e.media_info(p)['duration'],diag))
            self.assertEqual(diag['reason'],'container_stream_origin_disagreement')

    def test_production_role_seam_uses_exact_anchors_and_preserves_ordinary_route(self):
        import editor_ai as e
        import os, random
        with tempfile.TemporaryDirectory() as td:
            paths=[]
            # File and source index order deliberately differ from the literal
            # story order; the oracle reads the actual decoded JPEG, never names.
            for i,color in enumerate(('blue','red','green')):
                path=Path(td)/f'opaque-{i}.mp4'
                proc=e.sh([e.FFMPEG,'-v','error','-f','lavfi','-i',f'color={color}:s=160x96:r=10:d=4',
                           '-an','-c:v','libx264','-threads','1','-y',str(path)],timeout=30)
                self.assertEqual(proc.returncode,0,proc.stderr);paths.append(path)
            analyses=[dict(dur=4.,motion=np.linspace(.2,1.,16),facesize=np.full(16,.1),
                           scene=np.zeros(16),score=np.ones(16)) for _ in paths]
            cands=[dict(si=i,t=1.53,v=float(5-i),inten=.5,face=.2) for i in range(3)]
            def run(brief,enabled,disagree=False,change_source=False):
                def change(prompt,color,a):
                    if disagree and color=='green':return {k:{'verdict':'uncertain','cue':''} for k in a}
                    return a
                oracle,calls=self.ask(change)
                def local(prompt,images=None,timeout=300,schema=None,accept=None,optional=False,_request_evidence=None,**_):
                    answer,digest_=oracle(prompt,images,schema,accept,timeout)
                    self.assertTrue(optional)
                    _request_evidence['accepted_request']=digest_
                    if change_source and len(calls)==8:
                        with paths[0].open('ab') as stream:stream.write(b'changed')
                    return answer
                story={}
                with mock.patch.dict(os.environ,{'EDITORAI_EXPLICIT_FACTUAL_STORY':str(int(enabled))}), \
                     mock.patch.object(e,'ai_json',side_effect=local), \
                     mock.patch.object(e,'_verified_observation_model',return_value=PIN), \
                     mock.patch.object(e,'vision_describe',return_value=None), \
                     mock.patch.object(e,'aesthetic_scores',return_value=None), \
                     mock.patch.object(e,'window_penalty',return_value=0.), \
                     mock.patch.object(e,'shot_desc',return_value=None), \
                     mock.patch.object(director,'story_treatment',return_value=None) as legacy:
                    order=e.plan_by_roles(analyses,cands,[0.,1.,2.,3.],[1.]*3,None,3.,'hype',None,1.,[],
                                          random.Random(1),paths,story=story,story_context={'brief':brief},ask_story=e.ai_json)
                    self.assertIsNotNone(order)
                    return story,order,len(calls),legacy.call_count
            story,order,n,legacy=run(BRIEF,True)
            self.assertEqual(story['status'],'directed',story)
            self.assertEqual((n,legacy),(8,0))
            self.assertEqual(story['factual_audit']['decoder']['reason'],'exact_source_clocks_verified')
            self.assertEqual(len(story['factual_audit']['source_clocks']),3)
            self.assertTrue(all(x['source_origin_pts']==0 for x in story['factual_audit']['source_clocks']))
            self.assertEqual([story['anchors'][p]['source'] for p in director.STORY_PHASES],[1,2,0])
            for phase,slot in story['slots'].items():
                a=story['anchors'][phase]
                self.assertEqual(order[slot][1:],(a['source'],1.5))
                self.assertEqual(a['source_frame'],15)
            for brief,enabled in ((BRIEF,False),('Create a nonlinear montage.',True),('Cinematic geometry.',True)):
                st,_,n,legacy=run(brief,enabled)
                self.assertEqual((n,legacy),(0,1));self.assertNotIn('factual_audit',st)
            st,_,n,legacy=run(BRIEF,True,disagree=True)
            self.assertNotEqual(st['status'],'directed');self.assertEqual(legacy,0)
            self.assertNotIn('anchors',st)
            st,_,n,legacy=run(BRIEF,True,change_source=True)
            self.assertNotEqual(st['status'],'directed');self.assertEqual(legacy,0)
            self.assertEqual(st['factual_audit']['reason'],'source_changed_after_observation')


if __name__=='__main__':unittest.main()


class LiteralMetadataIsolationControls(unittest.TestCase):
    def test_factual_literal_stages_cannot_come_from_quoted_or_title_metadata(self):
        for brief in (
                'Keep chronological order. song: "from red through green to blue"',
                'Keep chronological order. subject:"from red through green to blue"',
                'Keep chronological order. song: from red through green to blue',
                'Keep chronological order. "from red through green to blue"'):
            with self.subTest(brief=brief):
                self.assertIsNone(story_facts.literal_stages(brief))
        literal='Create a sequence from RED panel through Green Panel to blue badge. Keep chronological order. song: "from birds through trees to stars"'
        self.assertEqual([x.quote for x in story_facts.literal_stages(literal)],["RED panel","Green Panel","blue badge"])
        self.assertTrue(director.explicit_chronology(literal))
        self.assertEqual([x.quote for x in story_facts.literal_stages(FAMILY)],
                         ["early pregnancy","the growing belly","the two parents holding their newborn baby"])
        self.assertEqual([x.quote for x in story_facts.literal_stages(BRIEF)],["a red panel","a green panel","a blue panel"])
