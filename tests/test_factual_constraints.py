"""Semantic fixtures are independently authored oracle records, never model results."""
from dataclasses import replace
import hashlib
import unittest

from studio.factual_constraints import (
    Assembly, BriefConfirmation, BriefProposal, Card, FactConfirmation,
    FactObservation, Requirement, Sample, Stage, assemble, brief_digest,
    choose_alternative, record_digest,
)


def digest(x):
    return hashlib.sha256(str(x).encode()).hexdigest()


TRUST = frozenset({"brief-oracle", "frame-oracle"})
BRIEF = "Show the runner ready, then the runner airborne, finally the runner landing."
STAGES = tuple(Stage("runner " + action,
                     (Requirement("action", action, action),), ("lighting",))
               for action in ("ready", "airborne", "landing"))


def proposal_for(brief=BRIEF, stages=STAGES):
    p = BriefProposal(brief_digest(brief), stages, "brief-extractor", digest("extract"))
    return p, BriefConfirmation(record_digest(p), "brief-oracle", digest("confirm"))


def sample(card_id, source, frame, time=None):
    return Sample(card_id, digest(source), frame, frame * 40000 if time is None else time,
                  digest(("frame", source, frame)))


def cards_for(samples):
    return tuple(Card(s, (1, 2, 3)) for s in samples)


def fact(sample, value, field="action", issuer="perception"):
    o = FactObservation(sample, field, value, issuer, digest((sample.card_id, field, "obs")))
    c = FactConfirmation(record_digest(o), "frame-oracle", digest((sample.card_id, field, "check")))
    return o, c


def facts_for(samples, values, field="action"):
    pairs = [fact(s, v, field) for s, v in zip(samples, values)]
    return tuple(o for o, _ in pairs), tuple(c for _, c in pairs)


class FactualAssemblyTests(unittest.TestCase):
    def setUp(self):
        # IDs/source order are unrelated to brief order. Cross-source times go backwards.
        self.s = (sample(19, "source-C", 160), sample(3, "source-A", 15),
                  sample(8, "source-B", 1))
        self.cards = cards_for(self.s)
        self.obs, self.conf = facts_for(self.s, ("ready", "airborne", "landing"))
        self.p, self.c = proposal_for()

    def run_case(self, **kw):
        default = dict(brief=BRIEF, proposal=self.p, brief_confirmation=self.c,
                       cards=self.cards, observations=self.obs, confirmations=self.conf,
                       trusted_verifiers=TRUST)
        default.update(kw)
        return assemble(**default)

    def test_exact_required_literals_choose_unique_cross_source_arc_regardless_input_order(self):
        result = self.run_case(cards=self.cards[::-1], observations=self.obs[::-1],
                               confirmations=self.conf[::-1])
        self.assertEqual(result.status, "unique")
        self.assertEqual(result.arc, self.s)
        self.assertEqual(choose_alternative(result, ((1, self.s[::-1]), (2, self.s))), 2)
        self.assertEqual(choose_alternative(result, ((1, self.s), (2, self.s[::-1]))), 1)
        self.assertIsNone(choose_alternative(result, ((1, self.s), (2, self.s))))
        self.assertIsNone(choose_alternative(result, ((1, self.s[::-1]), (2, self.s[1:]))))

    def test_second_domain_and_two_actual_required_fields_no_fixture_names(self):
        brief = "Use amber circle, then violet square, finally white triangle."
        stages = tuple(Stage(color + " " + shape,
                             (Requirement("color", color, color),
                              Requirement("geometry", shape, shape)), ("scale",))
                       for color, shape in (("amber", "circle"), ("violet", "square"),
                                            ("white", "triangle")))
        p, c = proposal_for(brief, stages)
        color_obs, color_conf = facts_for(self.s, ("amber", "violet", "white"), "color")
        shape_obs, shape_conf = facts_for(self.s, ("circle", "square", "triangle"), "geometry")
        self.assertEqual(self.run_case(brief=brief, proposal=p, brief_confirmation=c,
                                      observations=color_obs + shape_obs,
                                      confirmations=color_conf + shape_conf).arc, self.s)
        result = self.run_case(brief=brief, proposal=p, brief_confirmation=c,
                               observations=color_obs + shape_obs,
                               confirmations=color_conf + shape_conf[:-1])
        self.assertEqual(result.status, "abstain")

    def test_actual_silent_pixel_fact_and_false_observation_do_not_share_confirmation(self):
        # Three authored 4x4 RGB image samples. Oracle checks actual image bytes,
        # not filenames, row IDs, or the observation's claimed color.
        brief = "Show red panel, then green panel, finally blue panel."
        stages = tuple(Stage(color + " panel", (Requirement("color", color, color),))
                       for color in ("red", "green", "blue"))
        p, c = proposal_for(brief, stages)
        images = [b"P6\n4 4\n255\n" + bytes(rgb) * 16
                  for rgb in ((0, 0, 255), (255, 0, 0), (0, 255, 0))]
        oracle_rgb = {(255, 0, 0): "red", (0, 255, 0): "green", (0, 0, 255): "blue"}
        samples = []
        observations, confirmations = [], []
        for i, image in enumerate(images, 1):
            sha = hashlib.sha256(image).hexdigest()
            s = Sample(i, sha, 0, 0, sha)
            samples.append(s)
            payload = image.split(b"\n", 3)[3]
            self.assertEqual(len(payload), 48)
            self.assertEqual(len({payload[j:j+3] for j in range(0, 48, 3)}), 1)
            truth = oracle_rgb[tuple(payload[:3])]
            o, check = fact(s, truth, "color")
            observations.append(o)
            confirmations.append(check)
        result = self.run_case(brief=brief, proposal=p, brief_confirmation=c,
                               cards=cards_for(tuple(samples)),
                               observations=tuple(observations), confirmations=tuple(confirmations))
        self.assertEqual(tuple(s.card_id for s in result.arc), (2, 3, 1))
        wrong = replace(observations[0], value="red")
        result = self.run_case(brief=brief, proposal=p, brief_confirmation=c,
                               cards=cards_for(tuple(samples)), observations=(wrong,) + tuple(observations[1:]),
                               confirmations=tuple(confirmations))
        self.assertEqual(result.status, "abstain")

    def test_unspecified_is_never_required_or_invented(self):
        # Even conflicting, independently confirmed lighting is irrelevant.
        a, b = fact(self.s[0], "bright", "lighting")
        c, d = fact(self.s[0], "dark", "lighting")
        result = self.run_case(observations=self.obs + (a, c), confirmations=self.conf + (b, d))
        self.assertEqual(result.arc, self.s)

    def test_missing_required_fact_is_abstention_not_invented(self):
        result = self.run_case(observations=self.obs[:-1], confirmations=self.conf[:-1])
        self.assertEqual(result.status, "abstain")
        self.assertEqual(result.arc, ())
        self.assertIsNone(choose_alternative(result, ((1, self.s),)))

    def test_unknown_confirmed_fact_cannot_rule_out_unseen_possible_card(self):
        fourth = sample(33, "source-D", 12)
        for value in ("unknown", "not visible", "uncertain"):
            with self.subTest(value=value):
                obs, conf = fact(fourth, value)
                result = self.run_case(cards=self.cards + (Card(fourth, (3,)),),
                                       observations=self.obs + (obs,), confirmations=self.conf + (conf,))
                self.assertEqual(result.reason, "ambiguous_possible_arcs")

    def test_unconfirmed_extra_card_remains_possible_not_discarded(self):
        fourth = sample(33, "source-D", 12)
        result = self.run_case(cards=self.cards + (Card(fourth, (1, 2, 3)),))
        self.assertEqual(result.reason, "ambiguous_possible_arcs")
        # Confirmed disqualifying evidence can exclude it; mere confidence cannot.
        obs, conf = fact(fourth, "resting")
        self.assertEqual(self.run_case(cards=self.cards + (Card(fourth, (1, 2, 3)),),
                                      observations=self.obs + (obs,),
                                      confirmations=self.conf + (conf,)).arc, self.s)

    def test_two_confirmed_matching_cards_no_first_index_tie_break(self):
        fourth = sample(33, "source-D", 12)
        obs, conf = fact(fourth, "landing")
        cards = self.cards + (Card(fourth, (3,)),)
        for pool in (cards, cards[::-1]):
            result = self.run_case(cards=pool, observations=self.obs + (obs,),
                                   confirmations=self.conf + (conf,))
            self.assertEqual(result.reason, "ambiguous_possible_arcs")

    def test_conflicting_verified_facts_are_unknown(self):
        obs, conf = fact(self.s[0], "landing")
        result = self.run_case(observations=self.obs + (obs,), confirmations=self.conf + (conf,))
        self.assertEqual(result.status, "abstain")

    def test_self_confirmation_replayed_request_raw_model_flag_are_not_trust(self):
        cases = (
            (replace(self.conf[0], verifier="perception"),) + self.conf[1:],
            (replace(self.conf[0], request_sha256=self.obs[0].request_sha256),) + self.conf[1:],
            (replace(self.conf[0], verifier="untrusted"),) + self.conf[1:],
            (replace(self.conf[0], observation_sha256=digest("wrong")),) + self.conf[1:],
            ({"verified": True},) + self.conf[1:],
        )
        for conf in cases:
            self.assertEqual(self.run_case(confirmations=conf).status, "abstain")
        self.assertEqual(self.run_case(brief_confirmation=replace(
            self.c, verifier=self.p.producer)).status, "abstain")
        self.assertEqual(self.run_case(brief_confirmation=replace(
            self.c, request_sha256=self.p.request_sha256)).status, "abstain")
        self.assertEqual(self.run_case(trusted_verifiers=frozenset()).status, "abstain")

    def test_rebound_image_source_frame_timestamp_or_fact_invalidates_attestation(self):
        for changed in (
            replace(self.s[0], image_sha256=digest("other image")),
            replace(self.s[0], source_sha256=digest("other source")),
            replace(self.s[0], source_frame=42),
            replace(self.s[0], source_time_us=42),
            replace(self.s[0], card_id=99),
        ):
            result = self.run_case(observations=(replace(self.obs[0], sample=changed),) + self.obs[1:])
            self.assertEqual(result.reason, "invalid_fact_provenance")
        changed = replace(self.obs[0], value="resting")
        self.assertEqual(self.run_case(observations=(changed,) + self.obs[1:]).status, "abstain")

    def test_missing_or_changed_stage_quote_nonexplicit_and_nonlinear_abstain(self):
        bad = (
            (BRIEF, STAGES[::-1]),
            (BRIEF, (replace(STAGES[0], quote="runner walking"),) + STAGES[1:]),
            (BRIEF, (replace(STAGES[0], required=(Requirement("action", "red", "red"),)),)
             + STAGES[1:]),
            (BRIEF, (replace(STAGES[0], required=(Requirement("action", "ead", "ead"),)),)
             + STAGES[1:]),  # substring, not actual literal
            (BRIEF, (replace(STAGES[0], unspecified=("action",)),) + STAGES[1:]),
            ("runner ready and runner airborne, finally runner landing", STAGES),
            (BRIEF + " Use a flashback.", STAGES),
            (BRIEF + " Any order works.", STAGES),
            (BRIEF + " Also runner ready.", STAGES),  # nonunique repeated literal
        )
        for brief, stages in bad:
            with self.subTest(brief=brief, stages=stages):
                p, c = proposal_for(brief, stages)
                self.assertEqual(self.run_case(brief=brief, proposal=p, brief_confirmation=c).reason,
                                 "brief_not_independently_confirmed")
        self.assertEqual(self.run_case(brief=BRIEF + " More text.").status, "abstain")
        self.assertEqual(self.run_case(proposal=replace(
            self.p, stages=(replace(STAGES[0], unspecified=("caption",)),) + STAGES[1:])).status,
                         "abstain")

    def test_complete_literal_from_through_to_chain_and_negative_ordinary_to(self):
        brief = "Follow from the runner ready through the runner airborne to the runner landing."
        p, c = proposal_for(brief, STAGES)
        self.assertEqual(self.run_case(brief=brief, proposal=p, brief_confirmation=c).arc, self.s)
        negatives = (
            "Show the runner ready through the runner airborne to the runner landing.",
            "Follow from the runner ready to the runner airborne to the runner landing.",
            "Follow from the runner ready through the runner airborne then the runner landing.",
            "Do not from the runner ready through the runner airborne to the runner landing.",
            "Follow from the runner ready through the runner airborne to the runner landing; any order.",
        )
        for text in negatives:
            with self.subTest(text=text):
                p, c = proposal_for(text, STAGES)
                self.assertEqual(self.run_case(brief=text, proposal=p, brief_confirmation=c).reason,
                                 "brief_not_independently_confirmed")
        # No two-stage generic "to" acceptance.
        text = "From the runner ready to the runner airborne."
        p, c = proposal_for(text, STAGES[:2])
        self.assertEqual(self.run_case(brief=text, proposal=p, brief_confirmation=c).reason,
                         "brief_not_independently_confirmed")

    def test_family_literal_chain_lexically_supported_but_no_visual_fact_inferred(self):
        brief = ("Create an edit from early pregnancy through the growing belly "
                 "to the two parents holding their newborn baby.")
        stages = tuple(Stage(span, (Requirement("visible_state", phrase, phrase),))
                       for span, phrase in (
                           ("early pregnancy", "early pregnancy"),
                           ("growing belly", "growing belly"),
                           ("two parents holding their newborn baby", "holding their newborn baby")))
        p, c = proposal_for(brief, stages)
        result = self.run_case(brief=brief, proposal=p, brief_confirmation=c,
                               observations=(), confirmations=())
        # Lexical support only. No pregnancy, relationship, identity or
        # chronology is inferred from appearances or invented facts.
        self.assertEqual(result.status, "abstain")
        self.assertNotEqual(result.reason, "brief_not_independently_confirmed")

    def test_same_source_forward_and_nonadjacent_backward(self):
        s = (sample(29, "source-Z", 5), sample(4, "source-A", 1), sample(2, "source-Z", 10))
        obs, conf = facts_for(s, ("ready", "airborne", "landing"))
        self.assertEqual(self.run_case(cards=cards_for(s), observations=obs, confirmations=conf).arc, s)
        reverse = (s[2], s[1], s[0])
        obs, conf = facts_for(reverse, ("ready", "airborne", "landing"))
        self.assertEqual(self.run_case(cards=cards_for(reverse), observations=obs,
                                       confirmations=conf).reason, "no_legal_arc")

    def test_duplicate_physical_frame_id_and_bad_pts_fail_closed(self):
        duplicate = replace(self.s[0], card_id=31, image_sha256=digest("different crop"))
        for extra in (Card(duplicate, (1,)), Card(replace(self.s[1], card_id=self.s[0].card_id), (1,)),
                      Card(replace(self.s[0], card_id=32, source_frame=200, source_time_us=0), (1,))):
            self.assertEqual(self.run_case(cards=self.cards + (extra,)).reason,
                             "invalid_card_provenance")
        self.assertEqual(self.run_case(cards=(replace(self.cards[0], fits=(True,)),) +
                                       self.cards[1:]).reason, "invalid_card_provenance")

    def test_external_stage_fit_search_budget_and_exact_alternative_provenance(self):
        self.assertEqual(self.run_case(cards=(Card(self.s[0], (2,)),) + self.cards[1:]).reason,
                         "no_legal_arc")
        self.assertEqual(self.run_case(max_nodes=1).reason, "search_budget")
        result = self.run_case()
        rebound = (replace(self.s[0], source_time_us=10),) + self.s[1:]
        self.assertIsNone(choose_alternative(result, ((1, rebound),)))
        self.assertIsNone(choose_alternative(result, ((1, self.s), (1, self.s[::-1]))))
        self.assertIsNone(choose_alternative(Assembly("abstain", "unverified"), ((1, self.s),)))

    def test_bounds_and_wrong_types(self):
        result = self.run_case(cards=self.cards * 17)
        self.assertEqual(result.reason, "invalid_card_provenance")
        result = self.run_case(observations=list(self.obs))
        self.assertEqual(result.reason, "invalid_fact_provenance")
        self.assertEqual(self.run_case(max_nodes=True).status, "abstain")


if __name__ == "__main__":
    unittest.main()
