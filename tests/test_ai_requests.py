"""Offline replay of observed local 8B completion failures; no model/network."""
import json
import unittest
from unittest.mock import Mock, patch

import requests

import editor_ai as editor
from studio import director


def response(content='', thinking='', done='stop', prompt=1201, tokens=3000, status=200):
    r=Mock(status_code=status)
    r.json.return_value=dict(message=dict(content=content,thinking=thinking),done_reason=done,
                             prompt_eval_count=prompt,eval_count=tokens)
    return r


def tile(n):
    return dict(n=n,type='other',hype=5,subject=True,size='big',bad=False)


class LocalRequestTests(unittest.TestCase):
    def setUp(self):
        self.state=patch.object(editor,'AI',dict(ok=True,model='qwen3-vl:8b',way=2,fails=0))
        self.state.start();self.addCleanup(self.state.stop)
        self.log=patch.object(editor,'log');self.logs=self.log.start();self.addCleanup(self.log.stop)

    def bodies(self,post):
        return [c.kwargs['json'] for c in post.call_args_list]

    def test_compact_tile_prompt_preserves_identity_and_every_observation(self):
        who=" The edit is about Subject X."
        ref=(" The FIRST image is a reference photo of Subject X; the SECOND image has the numbered tiles."
             ' "subject" is true ONLY if the tile shows that same person: compare face, hair, skin, '
             "tattoos, build; if their face is covered (mask, balaclava) compare build, clothing and "
             "style. A different person is false even if they look similar.")
        prompt=director.tile_prompt(9,who,ref)
        self.assertIn(who+ref,prompt)
        self.assertIn("every one of the 9 numbered",prompt)
        for field in ("n,type,hype,subject,size,bad","0-10","big=","medium=","small=","none=",
                      "text screen,logo,end card,ad,blur,black,mostly watermark"):
            self.assertIn(field,prompt)
        self.assertTrue(director.is_tile_prompt(prompt))
        self.assertTrue(director.is_tile_prompt("These 9 numbered tiles are frames"))
        self.assertFalse(director.is_tile_prompt("Other visual request"))
        self.assertEqual(len(director.tile_prompt(9," The edit is about geometric shape study.")),578)
        wanted=dict(tiles=[tile(n) for n in range(1,10)])
        with patch.object(requests,'post',return_value=response(json.dumps(wanted))) as post:
            self.assertEqual(editor.ai_json(prompt,['reference','tiles'],schema=director.tile_schema(9),
                accept=lambda j:director.complete_tiles(j,9)),wanted)
        self.assertEqual(self.bodies(post)[0]['format'],director.tile_schema(9))
        self.assertEqual(self.bodies(post)[0]['messages'][0]['images'],['reference','tiles'])

    def test_length_retry_uses_same_schema_and_ignores_draft_and_old_mode(self):
        schema=director.tile_schema(2)
        wanted=dict(tiles=[tile(1),tile(2)])
        # The old parser could treat this tentative hidden JSON as a final
        # answer; only actual final content from the next response is valid.
        hidden=json.dumps(dict(tiles=[dict(tile(1),subject=False),tile(2)]))
        with patch.object(requests,'post',side_effect=[response(thinking=hidden,done='length'),
                                                     response(json.dumps(wanted),tokens=1601)]) as post:
            out=editor.ai_json('synthetic tiles',['synthetic-image'],schema=schema,
                               accept=lambda j:director.complete_tiles(j,2))
        self.assertEqual(out,wanted)
        first,second=self.bodies(post)
        self.assertEqual([x['format'] for x in (first,second)],[schema,schema])
        self.assertEqual([x['think'] for x in (first,second)],[False,False])
        self.assertEqual([x['options']['num_predict'] for x in (first,second)],[3000,5800])
        self.assertEqual(first['messages'],second['messages'])
        self.assertEqual(first['options']['num_ctx'],8192)
        self.assertEqual(editor.AI['fails'],0)
        self.assertNotIn(hidden,str(self.logs.call_args_list))
        self.assertNotIn('synthetic-image',str(self.logs.call_args_list))

    def test_accepted_request_evidence_matches_actual_body_only(self):
        proof={"old":"must clear"}
        good={"main_subject":"A rectangle in motion","category":"other","people":"none"}
        with patch.object(requests,'post',side_effect=[response(done='length'),response(json.dumps(good))]) as post:
            self.assertEqual(editor.ai_json('describe',['image'],_request_evidence=proof),good)
        first,second=self.bodies(post)
        self.assertEqual(proof,{"accepted_request":editor._payload_digest(second)})
        self.assertNotEqual(proof["accepted_request"],editor._payload_digest(first))
        with patch.object(requests,'post',return_value=response(thinking=json.dumps(good))) as post:
            self.assertIsNone(editor.ai_json('describe',['image'],_request_evidence=proof,optional=True))
        self.assertEqual(proof,{})
        with patch.object(requests,'post',return_value=response(json.dumps(good))) as post:
            self.assertEqual(editor.ai_json('describe',['image'],_request_evidence=proof),good)
        self.assertEqual(proof,{"accepted_request":editor._payload_digest(self.bodies(post)[0])})

    def test_preserve_partial_valid_final_observations(self):
        partial=dict(tiles=[tile(1),dict(tile(1),subject=False)])
        schema=director.tile_schema(2)
        with patch.object(requests,'post',side_effect=[response(json.dumps(partial)),response('not JSON')]) as post:
            got=editor.ai_json('synthetic tiles',schema=schema,
                               accept=lambda x:director.complete_tiles(x,2),
                               partial_score=lambda x:sum(len(r)-1 for r in director.valid_tiles(x,2)))
        self.assertEqual(post.call_count,2)
        self.assertEqual(director.valid_tiles(got,2),[tile(1)])
        self.assertFalse(director.complete_tiles(got,2))
        self.assertEqual(editor.AI['fails'],0)
        self.assertNotIn('pause_until',editor.AI)

    def test_optional_unfinished_answer_cannot_disable_next_critical_call(self):
        hidden=json.dumps(dict(title='DRAFT_SENTINEL'))
        good=dict(preset='cinematic',pace='slow',palette='film')
        editor.AI['fails']=1
        with patch.object(requests,'post',side_effect=[response(thinking=hidden,done='length'),
                                                     response(json.dumps(good))]) as post:
            self.assertIsNone(editor.ai_json('optional title',optional=True))
            self.assertEqual(post.call_count,1)
            self.assertEqual(editor.ai_json('critical style',schema=director.style_schema(),
                                            accept=lambda value:director.validate(value) is not None),good)
        self.assertEqual(post.call_count,2)
        self.assertEqual(editor.AI['fails'],0)
        self.assertNotIn('pause_until',editor.AI)
        self.assertNotIn('DRAFT_SENTINEL',str(self.logs.call_args_list))

    def test_context_limit_does_not_evict_original_prompt(self):
        with patch.object(requests,'post',return_value=response(done='length',prompt=5500)) as post:
            self.assertIsNone(editor.ai_json('long prompt',['image']))
        post.assert_called_once()
        self.assertEqual(self.bodies(post)[0]['options']['num_predict'],3000)
        self.assertNotIn('pause_until',editor.AI)

    def test_schema_incompatibility_keeps_external_validation(self):
        wrong=dict(preset='not-a-preset',pace='slow',palette='film')
        with patch.object(requests,'post',side_effect=[response(status=400),response(json.dumps(wrong))]) as post:
            self.assertIsNone(editor.ai_json('style',schema=director.style_schema(),
                                            accept=lambda x:director.validate(x) is not None))
        first,second=self.bodies(post)
        self.assertEqual(first['format'],director.style_schema())
        self.assertEqual(second['format'],'json')
        self.assertNotIn('think',second)
        self.assertEqual(editor.AI['fails'],0)

    def test_actual_service_failure_only_trips_existing_pause(self):
        with patch.object(requests,'post',side_effect=requests.exceptions.Timeout('UNTRUSTED_BODY')) as post:
            self.assertIsNone(editor.ai_json('first'))
            self.assertIsNone(editor.ai_json('second'))
            self.assertIsNone(editor.ai_json('paused'))
        self.assertEqual(post.call_count,2)
        self.assertGreater(editor.AI['pause_until'],0)
        self.assertNotIn('UNTRUSTED_BODY',str(self.logs.call_args_list))

    def test_parser_never_extracts_truncated_or_reasoning_only_fragment(self):
        valid={'tiles':[tile(1)]}
        payload=json.dumps(valid)
        for malformed in ('prefix '+payload,payload[:-1],'<think>'+payload,'{"x":NaN}',
                          '<think>'+payload+'</think>', 'null', 'true'):
            self.assertIsNone(editor._json_from(malformed),repr(malformed))
        self.assertEqual(editor._json_from(payload),valid)
        self.assertEqual(editor._json_from('```json\n'+payload+'\n```'),valid)
        self.assertEqual(editor._json_from('<think>{"draft":1}</think>'+payload),valid)

    def test_effect_schema_and_prompt_distinguish_tile_label_from_plan_index(self):
        cards=[dict(index=0,tile=1,options=["gentle_push","gentle_pull"]),
               dict(index=2,tile=2,options=["clean_join"])]
        context={"brief":"Synthetic visual detail"}
        prompt=director.effect_prompt(cards,context)
        self.assertIn("Image label is card.tile, NOT card.index. Return exact card.index.",prompt)
        self.assertIn("one per distinct index; empty is valid",prompt)
        self.assertIn("At most one layer_reveal and one foreground treatment",prompt)
        self.assertEqual(json.loads(prompt.split("Data: ",1)[1]),{"context":context,"cards":cards})
        self.assertTrue(director.is_effect_prompt(prompt))
        self.assertTrue(director.is_effect_prompt("Direct the visual effects of this edit"))
        schema=director.effect_schema(cards)
        array=schema["properties"]["adjustments"]
        self.assertEqual((array["minItems"],array["maxItems"]),(0,3))
        rows=array["items"]["anyOf"]
        self.assertEqual(rows[0]["properties"]["index"]["enum"],[0])
        self.assertEqual(rows[0]["properties"]["operation"]["enum"],["gentle_push","gentle_pull"])
        self.assertEqual(rows[1]["properties"]["index"]["enum"],[2])
        self.assertEqual(rows[1]["properties"]["operation"]["enum"],["clean_join"])
        # Exact native eligible plan index distinct from visual tile number.
        wrong=dict(adjustments=[dict(index=1,operation="gentle_push",reason="Wrong tile ID")])
        valid=dict(adjustments=[dict(index=0,operation="gentle_push",reason="Draw attention gently")])
        invalid=[wrong,dict(adjustments=valid["adjustments"]*2),
                 dict(adjustments=[dict(index=2,operation="gentle_push",reason="Operation not eligible")])]
        for reply in invalid:
            self.assertIsNone(director.validate_effects(reply,cards))
        with patch.object(requests,'post',side_effect=[response(json.dumps(wrong)),response(json.dumps(valid))]) as post:
            out=editor.ai_json(prompt,['sheet'],schema=schema,
                              accept=lambda r:director.validate_effects(r,cards) is not None)
        self.assertEqual(out,valid)
        self.assertEqual([body["format"] for body in self.bodies(post)],[schema,schema])
        self.assertEqual(director.validate_effects({"adjustments":[]},cards),[])

    def test_story_schema_only_displayed_eligible_cards(self):
        cards=[dict(n=1,source=0,at=.2,fits=['hook']),dict(n=2,source=0,at=.4,fits=['payoff']),
               dict(n=3,source=1,at=.3,fits=['resolution']),dict(n=4,source=0,at=.1,fits=['payoff'])]
        schema=director.story_schema(cards)
        self.assertEqual(schema['properties']['hook']['enum'],[1])
        self.assertEqual(schema['properties']['payoff']['enum'],[2,4])
        self.assertEqual(schema['properties']['resolution']['enum'],[3])
        valid=dict(hook=1,payoff=2,resolution=3,intent='Establish, contrast, resolve.')
        invalid=dict(valid,payoff=4)
        with patch.object(requests,'post',side_effect=[response(json.dumps(invalid)),response(json.dumps(valid))]) as post:
            got=editor.ai_json('story',['image'],schema=schema,
                               accept=lambda x:director.story_cards_reply(x,cards) is not None)
        self.assertEqual(got,valid)
        self.assertEqual(post.call_count,2)
        self.assertEqual(self.bodies(post)[1]['format'],schema)


    def test_explicit_coverage_retries_repeated_response_and_accepts_explicit_abstention(self):
        cards=[dict(n=n,source=si,at=at,fits=fits) for n,si,at,fits in (
            (1,1,4.125,['hook','payoff','resolution']), (2,0,.875,['hook','payoff','resolution']),
            (5,2,.375,['payoff','resolution']), (6,0,8.625,['resolution']))]
        coverage=director.chronological_coverage(cards,3,True)
        schema=director.story_schema(cards,coverage)
        repeated=dict(hook=1,payoff=2,resolution=6,intent='Repeat an earlier source.')
        supported=dict(repeated,payoff=5)
        abstain=dict(hook=0,payoff=0,resolution=0,intent='insufficient visual evidence')
        for valid in (supported,abstain):
            with patch.object(requests,'post',side_effect=[response(json.dumps(repeated)),
                                                          response(json.dumps(valid))]) as post:
                got=editor.ai_json('chronological story',['image'],schema=schema,
                                   retry_hint=lambda: director.story_retry_hint(cards,coverage),
                                   accept=lambda x:director.story_response_valid(x,cards,coverage))
            self.assertEqual(got,valid)
            self.assertEqual(post.call_count,2)
            self.assertEqual([body['format'] for body in self.bodies(post)],[schema,schema])
            first,second=[b["messages"][0]["content"] for b in self.bodies(post)]
            self.assertNotIn("triples",first)
            self.assertIn("[1,5,6]",second)
            self.assertNotIn("[1,2,6]",second)
            self.assertIn("insufficient visual evidence",second)
            self.assertNotIn(repeated["intent"],second)
        self.assertIsNone(director.story_cards_reply(abstain,cards,coverage))

    def test_story_retry_respects_brief_and_never_truncates_choices(self):
        cards=[dict(n=i,source=0,at=float(i),fits=list(director.STORY_PHASES)) for i in range(1,6)]
        self.assertNotIn('[3,1,2]',director.story_retry_hint(cards[:3]))
        self.assertIn('[3,1,2]',director.story_retry_hint(cards[:3],nonlinear=True))
        self.assertEqual(director.story_retry_hint(cards,nonlinear=True),'')


    def test_explicit_nonlinear_transport_accepts_reverse_only_in_requested_mode(self):
        cards=[dict(n=i+1,source=0,at=float(i+1),fits=list(director.STORY_PHASES)) for i in range(3)]
        backwards=dict(hook=3,payoff=1,resolution=2,intent='End first, then flash back.')
        chronological=dict(backwards,hook=1,payoff=2,resolution=3)
        schema=director.story_schema(cards)
        for nonlinear in (False,True):
            with patch.object(requests,'post',side_effect=[response(json.dumps(backwards)),
                                                          response(json.dumps(chronological))]) as post:
                got=editor.ai_json('original story',['image'],schema=schema,
                                   accept=lambda x:director.story_response_valid(x,cards,nonlinear=nonlinear))
            self.assertEqual(got,backwards if nonlinear else chronological)
            self.assertEqual(post.call_count,1 if nonlinear else 2)


if __name__=='__main__':
    unittest.main()
