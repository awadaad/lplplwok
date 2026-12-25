from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

from studio import checkpoints, competition, creative_status, director


class CreativeStatusTests(unittest.TestCase):
    def setUp(self):
        self.cards=[dict(n=i+1,source=i,at=1.,fits=list(director.STORY_PHASES)) for i in range(3)]
        self.reply=dict(hook=1,payoff=2,resolution=3,intent="A deliberate beginning, payoff and closing picture")

    def capture(self,result,requested=True,ready=True,paused=False,expected=True,**kw):
        result['creative_evidence']=creative_status.capture(result,model_requested=requested,model_ready=ready,
                        model_paused=paused,story_expected=expected,**kw)
        return result['creative_evidence']

    def story_result(self,reply=None,observed=3):
        treatment=director.story_treatment(self.cards,{},dict(brief='emotional'),
                        mock.Mock(return_value=reply),'numbered evidence')
        if treatment is None:
            return dict(ai='qwen3-vl:8b',story=dict(status='fallback: no valid grounded model treatment'),story_alignment=None)
        story=dict(status='directed',**treatment)
        plan=[dict(src=i,s=.5,span=1.,story_phase=phase,story_target=story['anchors'][phase])
              for i,phase in enumerate(director.STORY_PHASES)]
        for i,p in enumerate(plan[:observed]):
            director.observe_rendered_anchor(p,.99,30*i+15,30,30)
        return dict(ai='qwen3-vl:8b',story=story,story_alignment=director.story_alignment(plan,story,rendered=True))

    def test_installed_paused_model_is_not_creative_success(self):
        for reply in (None,dict(self.reply,hook=9),dict(self.reply,resolution=1)):
            result=self.story_result(reply)
            status=self.capture(result,paused=True)
            self.assertEqual(status['status'],'fallback')
            self.assertEqual(status['story']['retained'],0)
            self.assertEqual(status['validated_advice'],[])
            self.assertEqual(creative_status.message(result),
                'Creative direction fallback: local model paused after failed requests; built-in planning used.')
            self.assertEqual(result['ai'],'qwen3-vl:8b')  # readiness tag unchanged

    def test_validated_advice_is_partial_not_story_direction(self):
        result=self.story_result()
        proposal=dict(preset=sorted(director.PRESETS)[0],pace='slow',palette=sorted(director.PALETTES)[0])
        result['creative_direction']=director.suggest({},mock.Mock(return_value=proposal))
        status=self.capture(result)
        self.assertEqual(status['validated_advice'],['style_proposal'])
        self.assertEqual(status['status'],'partial')
        self.assertIn('no validated story treatment',creative_status.message(result))
        result['creative_direction']=director.suggest({},mock.Mock(return_value=dict(proposal,command='invalid')))
        self.assertEqual(self.capture(result)['status'],'fallback')
        valid_pace=competition.direction(dict(pace=.5,qc=dict(notes=[])),{},mock.Mock(return_value=dict(pace='slow',intent='Contrast')))
        paced=creative_status.update(result,proposal=valid_pace)
        self.assertEqual(paced['status'],'partial')
        self.assertEqual(paced['validated_advice'],['alternative_pace'])
        fallback_pace=competition.direction(dict(pace=.5,qc=dict(notes=[])),{},mock.Mock(return_value=None))
        self.assertEqual(creative_status.update(result,proposal=fallback_pace)['status'],'fallback')

    def test_complete_source_reader_evidence_vs_partial_and_nominal(self):
        complete=self.story_result(self.reply)
        status=self.capture(complete)
        self.assertEqual(status['status'],'directed')
        self.assertEqual(status['story']['retained'],3)
        self.assertIn('3/3 selected story anchors',creative_status.message(complete))
        self.assertIn('Quality is not certified',creative_status.message(complete))
        partial=self.story_result(self.reply,observed=2)
        self.assertEqual(self.capture(partial)['status'],'partial')
        self.assertIn('2/3 selected story anchors',creative_status.message(partial))
        nominal=dict(complete,story_alignment=[dict(phase=p,retained=True) for p in director.STORY_PHASES])
        self.assertEqual(self.capture(nominal)['story']['retained'],0)
        self.assertEqual(nominal['creative_evidence']['status'],'partial')
        # The retained candidate is re-measured after repair, not credited
        # with old source-reader evidence or a merely planned anchor.
        changed=dict(complete,story_alignment=partial['story_alignment'])
        self.assertEqual(creative_status.update(changed)['status'],'partial')
        self.assertEqual(creative_status.update(changed)['story']['retained'],2)
        reversed_=dict(complete,story_alignment=list(complete['story_alignment']))
        reversed_['story_alignment'][0]=dict(reversed_['story_alignment'][0],output_frame=100)
        self.assertEqual(creative_status.update(reversed_)['status'],'partial')

    def test_nonstory_disabled_and_legacy_results_are_usable_not_success_claims(self):
        result=self.story_result()
        self.assertEqual(self.capture(result,requested=False,ready=False)['status'],'no_ai')
        self.assertIn('off or unavailable',creative_status.message(result))
        # Short/talk/template jobs intentionally have no three-beat constraint.
        self.assertFalse(creative_status.expects_story("talk",None,5,None))
        self.assertFalse(creative_status.expects_story("montage",{"template":True},5,None))
        self.assertFalse(creative_status.expects_story("montage",None,2,None))
        self.assertTrue(creative_status.expects_story("montage",None,2,{"status":"fallback: no valid grounded model treatment"}))
        self.assertEqual(self.capture(result,requested=False,ready=False,expected=False)['status'],'not_applicable')
        self.assertEqual(creative_status.message(result),'Three-beat story direction not required for this edit.')
        old=self.story_result(self.reply)
        self.assertEqual(creative_status.update(old),dict(status='unverified'))
        self.assertIn('evidence unavailable',creative_status.message(old))
        saved=checkpoints.result_summary(result)
        recovered=json.loads(json.dumps(saved))
        self.assertEqual(creative_status.update(recovered)['status'],'not_applicable')
        self.assertIn('creative_evidence',checkpoints.CANDIDATE_FIELDS)

    def test_competition_retains_technical_silent_fallback_with_journal_evidence(self):
        metrics=dict(soundtrack=dict(verified=False),watch=dict(joins=[],weak=None,mean_cost=.1),
                    faults_s={k:[] for k in ('black','frozen','flashcut','soft','repeat')},frames=270,
                    silent=True,intentional_silence=True,av_length_gap_s=0,video_error_s=0,
                    over_full_scale=0,near_static_s=[])
        def render(srcs,settings,progress,work,**kw):
            work.mkdir();path=kw['out_path'];path.write_bytes(b'isolated placeholder master')
            sheet=work/'shots.jpg';sheet.write_bytes(b'fixture sheet')
            result=self.story_result()
            result.update(path=path,sheet=sheet,mode='montage',timeline=[dict(dur=3.) for _ in range(3)],
                          excerpt=None,music=False,pace=3.,intentional_silence=True)
            self.capture(result,paused=True)
            return result
        with tempfile.TemporaryDirectory() as d, mock.patch.dict('os.environ',{'EDITOR_AI':'auto','EDITOR_CANDIDATES':'2'}), \
             mock.patch.object(competition,'inspect_render',return_value=metrics), mock.patch.object(competition,'refresh'):
            root=Path(d)
            result=competition.compete(render,mock.Mock(return_value=None),root,root,[],
                dict(ai=True,pace='normal',automusic=False,original=True,preview=False),None,root)
            self.assertFalse(result['degraded'])
            self.assertEqual(result['ai'],'qwen3-vl:8b')
            self.assertEqual(result['creative_evidence']['status'],'fallback')
            self.assertEqual(result['competition']['visual_review_evidence'],'no_validated_pairwise_votes')
            with closing(sqlite3.connect(root/'trials.sqlite3')) as db:
                rows=db.execute('SELECT report,chosen FROM trials ORDER BY trial').fetchall()
            self.assertEqual(len(rows),2)
            self.assertEqual(sum(r[1] for r in rows),1)
            for report,_ in rows:
                report=json.loads(report)
                self.assertFalse(report['degraded'])
                self.assertEqual(report['creative_evidence']['status'],'fallback')
