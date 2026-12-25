"""Pure offline checks of the review gate, never actual model evidence."""
import unittest
from evaluation import hosted_final_landscape as f

class FinalLandscapeGateTests(unittest.TestCase):
    def narrative(self,sequence=(1,1,2,0),closing=8.582):
        timeline=[dict(input=x,t0=float(i),dur=1.) for i,x in enumerate(sequence)]
        phases=[dict(phase=p,output_time_s=t,source_sample_s=v,retained=True,rendered_evidence="source-time")
                for p,t,v in (("hook",.4,1.),("payoff",2.4,2.),("resolution",3.4,closing))]
        return dict(timeline=timeline,story_alignment=phases)
    def test_strict_independent_family_chronology(self):
        self.assertTrue(f.family_narrative(self.narrative())["passed"])
        self.assertFalse(f.family_narrative(self.narrative(sequence=(1,0,2,0)))["passed"])
        self.assertFalse(f.family_narrative(self.narrative(closing=3.0))["passed"])
        self.assertFalse(f.family_narrative(self.narrative(sequence=(1,4,2,0)))["passed"])
    def test_transport_timeout_is_not_semantic_failure(self):
        self.assertEqual(f.call_outcome(None,["local AI service request failed: ReadTimeout"],False),"transport_timeout")
        self.assertEqual(f.call_outcome(None,["local AI: no validated final, length"],False),"incomplete_final")
        self.assertEqual(f.call_outcome(None,["local AI: no validated final, complete/other"],False),"invalid_final")
        self.assertEqual(f.call_outcome(None,[],True),"suppressed_by_service_pause")
        self.assertEqual(f.call_outcome({"genuine":"typed"},[],False),"returned_without_protocol_evidence")
        self.assertEqual(f.call_outcome({"genuine":"typed"},["local AI: validated final, complete/other, tokens=54"],False),"validated_final")
        self.assertEqual(f.call_outcome({"genuine":"typed"},["local AI: validated final, length, tokens=3000"],False),"validated_json_at_length_limit")
        self.assertEqual(f.call_outcome({"genuine":"partial"},["local AI: no validated final, length, tokens=3000",
            "local AI: retaining incomplete validated observations"],False),"validated_partial_observation")
        self.assertEqual(f.call_outcome(None,["local AI request invalid: ValueError"],False),"invalid_local_request")
        row=lambda outcome:dict(story_prompt=True,valid=outcome in ("validated_final","validated_json_at_length_limit",
                     "returned_without_protocol_evidence","validated_partial_observation"),outcome=outcome)
        self.assertTrue(f.actual_valid_story(row("validated_final")))
        self.assertTrue(f.actual_valid_story(row("validated_json_at_length_limit")))
        self.assertFalse(f.actual_valid_story(row("validated_partial_observation")))
        self.assertFalse(f.actual_valid_story(row("returned_without_protocol_evidence")))
        self.assertEqual(f.classify([row("transport_timeout")],False,True),"story_observation_unavailable_service")
        self.assertEqual(f.classify([row("invalid_final")],False,True),"story_observation_unavailable_invalid_final")
        self.assertEqual(f.classify([row("validated_partial_observation")],False,True),"story_observation_unavailable_invalid_final")
        self.assertEqual(f.classify([row("validated_final")],True,True),"actual_direction_or_semantic_gate_failed")
    def test_frozen_sources_geometry_and_default_route(self):
        self.assertEqual((len(f.CASE_FILES["visual"]),len(f.CASE_FILES["family"])),(6,3))
        self.assertTrue(all(len(v)==64 for rows in f.CASE_FILES.values() for v in rows.values()))
        self.assertEqual(f.TEST_GEOMETRY,(854,480))
        self.assertIn("newborn baby",f.BRIEFS["family"][1])
        self.assertEqual(f.boot.MAX_PRODUCTION_SECONDS,4200)

if __name__=="__main__":unittest.main()
