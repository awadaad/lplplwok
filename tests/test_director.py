"""Model responses are advisory, bounded and do not replace user instructions."""
import math
import unittest
from unittest import mock

import numpy as np

from studio import director
from studio.speech import Cancelled


class DirectorTests(unittest.TestCase):
    def test_select_only_valid_bounded_answers(self):
        proposal = dict(preset="cinematic", pace="slow", palette="cold")
        context = dict(subject="Unknown subject", footage=dict(clips=2))
        seen = []
        self.assertEqual(director.suggest(context, lambda p: seen.append(p) or proposal), proposal)
        self.assertIn("Unknown subject", seen[0])
        for bad in (None, {}, dict(proposal, command="delete"), dict(proposal, preset="../../x"),
                    dict(proposal, pace=True), dict(proposal, palette="rainbow")):
            self.assertIsNone(director.suggest(context, lambda _: bad))
        self.assertIsNone(director.suggest(context, mock.Mock(side_effect=OSError)))
        with self.assertRaises(Cancelled):
            director.suggest(context, mock.Mock(side_effect=Cancelled))

    def test_explicit_and_excluded_settings_take_precedence(self):
        rec = dict(preset="aura", pace="fast", palette="dark")
        options = dict(intent="sad", pace="slow", excluded_presets=["aura"], no_flash=True)
        director.apply(options, rec)
        self.assertNotIn("preset", options)
        self.assertEqual(options["pace"], "slow")
        self.assertTrue(options["no_flash"])
        options = dict(preset="drill", pace="auto")
        director.apply(options, rec)
        self.assertEqual(options, dict(preset="drill", pace="fast"))
        options = dict(pace="auto")
        director.apply(options, dict(rec, preset="unknown"))
        self.assertEqual(options, dict(pace="auto"))
        director.apply(options, rec)
        self.assertEqual(options, dict(preset="aura", pace="fast"))

    def test_invalid_frame_labels_cannot_change_other_observations(self):
        reply = dict(tiles=[
            dict(n=0, type="face", subject=False, bad=True),
            dict(n=-1, bad=True), dict(n=4, bad=True), dict(n=True, bad=True),
            dict(n=1, hype=float("nan"), subject=None, type="face"),
            dict(n=1, subject=False, bad=True),
            dict(n=2, hype=11, subject="false", size="huge"),
            dict(n=3, hype=9, subject=True, bad=False, size="big"),
        ])
        self.assertEqual(director.valid_tiles(reply, 3),
                         [dict(n=1, type="face"), dict(n=3, hype=9., subject=True, bad=False, size="big")])

    def test_real_label_path_preserves_unknown(self):
        import editor_ai as editor
        frames = [np.zeros((20, 20, 3), dtype=np.uint8)] * 3
        an = dict(dur=4.5, n=18, score=np.zeros(18), inten=np.zeros(18),
                  facesize=np.zeros(18), bodysize=None)
        reply = dict(tiles=[dict(n=0, bad=True), dict(n=1, type="face"),
                            dict(n=2, type="action", subject=True, hype=8),
                            dict(n=2, subject=False, bad=True)])
        with mock.patch.dict(editor.AI, dict(ok=True, pause_until=0)), \
             mock.patch.object(editor, "ffmpeg_frames", return_value=iter(frames)), \
             mock.patch.object(editor, "grid_jpeg", return_value="image"), \
             mock.patch.object(editor, "ai_json", return_value=reply):
            self.assertTrue(editor.ai_label_footage(["x"], [dict(w=20, h=20)], [an],
                                                    "Unknown", "Unknown", lambda *a, **k: None))
        self.assertTrue(math.isnan(an["ai_subject"][0]))
        self.assertEqual(an["ai_subject"][7], 1)
        self.assertEqual(an["ai_bad"].sum(), 0)
        self.assertEqual(an["score"][0], 0)
        self.assertGreater(an["score"][7], 0)


class SubjectRefinementTests(unittest.TestCase):
    def test_new_style_words_and_two_matching_answers(self):
        for brief, candidate, expected in (
                ("Mara Vale dreamy edit", "Mara Vale dreamy", ("Mara Vale", "dreamy")),
                ("Vega wistful neon edit", "Vega wistful neon", ("Vega", "wistful neon"))):
            answers = [dict(subject=expected[0], descriptor=expected[1])] * 2
            ask = mock.Mock(side_effect=answers)
            self.assertEqual(director.refine_subject(brief, candidate, ask), expected)
            self.assertEqual(ask.call_count, 2)

    def test_preserves_ambiguous_names_and_literal_subjects(self):
        ask = mock.Mock(return_value=dict(subject="Luna", descriptor="Park"))
        self.assertIsNone(director.refine_subject('subject:"Luna Park" edit', "Luna Park", ask))
        self.assertIsNone(director.refine_subject("Luna Park", "Luna Park", ask))
        ask.assert_not_called()
        for invalid in (None, {}, dict(subject="Other", descriptor="dreamy"),
                        dict(subject="Mara", descriptor="invented"),
                        dict(subject="Mara", descriptor="dreamy", command="open")):
            self.assertIsNone(director.refine_subject("Mara dreamy edit", "Mara dreamy",
                                                      lambda _: invalid))
        disagreement = mock.Mock(side_effect=[dict(subject="Mara",descriptor="dreamy"),
                                               dict(subject="Mara dreamy",descriptor="")])
        self.assertIsNone(director.refine_subject("Mara dreamy edit", "Mara dreamy", disagreement))
        with self.assertRaises(Cancelled):
            director.refine_subject("Mara dreamy edit", "Mara dreamy", mock.Mock(side_effect=Cancelled))


class CandidateReuseTests(unittest.TestCase):
    def test_completed_and_unavailable_directions_are_not_requested_again(self):
        import os
        import tempfile
        from pathlib import Path
        from studio import competition

        proposal = dict(preset="cinematic", pace="slow", palette="cold")
        metrics = dict(soundtrack=dict(verified=True), watch=dict(joins=[], weak=None, mean_cost=.1),
                       faults_s={k: [] for k in ("black", "frozen", "flashcut", "repeat", "soft")},
                       frames=90, silent=False, av_length_gap_s=0, video_error_s=0,
                       over_full_scale=0, near_static_s=[])
        for direction in (proposal, None):
            seen = []
            with tempfile.TemporaryDirectory() as folder, \
                 mock.patch.dict(os.environ, EDITOR_CANDIDATES="2"), \
                 mock.patch.object(competition, "inspect_render", return_value=metrics), \
                 mock.patch.object(competition, "refresh"):
                root = Path(folder)
                def render(srcs, settings, progress, work, **kw):
                    seen.append(settings)
                    work.mkdir()
                    kw["out_path"].write_bytes(b"candidate")
                    return dict(path=kw["out_path"], mode="montage", timeline=[], excerpt={}, music=True,
                                pace=.5, qc=dict(notes=[]), ai=None, _direction_attempted=True,
                                creative_direction=direction, _text_attempted=True,
                                _text_suggestion={"intro_words": "Subject"})
                competition.compete(render, None, root, root, [], dict(ai=False, pace="fast", preview=False),
                                    None, root)
            self.assertNotIn("_direction_attempted", seen[0])
            self.assertTrue(seen[1]["_direction_attempted"])
            self.assertEqual(seen[1]["_creative_direction"], direction)
            self.assertTrue(seen[1]["_text_attempted"])
            self.assertEqual(seen[1]["_text_suggestion"], {"intro_words": "Subject"})


class SubjectRoutingTests(unittest.TestCase):
    def test_wikidata_without_instance_is_unknown(self):
        import editor_ai as editor
        import requests
        for ids, expected in (([], None), (["Q5"], True), (["Q123"], False)):
            entries = [dict(mainsnak=dict(datavalue=dict(value=dict(id=i)))) for i in ids]
            responses = [mock.Mock(json=lambda: dict(wikibase_item="Q42")),
                         mock.Mock(json=lambda: dict(entities={"Q42": dict(claims={"P31": entries})}))]
            with mock.patch.object(editor, "_HUMAN_CACHE", {}), mock.patch.object(
                    requests, "get", side_effect=responses):
                self.assertIs(editor.wikidata_is_human("Unknown"), expected)

    def test_telegram_refines_search_and_preserves_song(self):
        import queue
        import tempfile
        import threading
        from pathlib import Path
        import editor_ai as editor

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(editor, "AI_MODE", "auto"), \
             mock.patch.object(editor, "WORK", Path(folder)), \
             mock.patch.object(editor, "INBOX", Path(folder)), \
             mock.patch.object(editor, "RUNNING_JOB", Path(folder) / "running.json"), \
             mock.patch.object(editor, "save_cfg"), mock.patch.object(editor, "ai_ready", return_value=True), \
             mock.patch.object(editor, "ai_json", return_value=dict(subject="Mara Vale",descriptor="dreamy")), \
             mock.patch.object(editor, "library_load", return_value=[]), \
             mock.patch.object(editor, "gather_footage", side_effect=editor.UserError("controlled stop")) as search:
            bot = editor.Bot.__new__(editor.Bot)
            bot.cfg = {"chats": {"1": {"ai": True}}}
            bot.current = None
            bot.pending_opts = {}
            bot.jobs = queue.Queue()
            bot.journal = editor.JobJournal(Path(folder) / "jobs.sqlite3")
            bot.cancel_flag = threading.Event()
            bot.is_allowed = lambda *args: True
            bot.send = mock.Mock(return_value={"message_id": 1})
            bot.edit = mock.Mock(return_value=True)
            bot.handle(dict(chat=dict(id=1),from_user=dict(id=1),
                            text="Mara Vale dreamy edit 12s song: Artist - Track from 1:05.125"))
            job = bot.jobs.get_nowait()
            bot.run_job(job)
            self.assertEqual(search.call_args.args[0], "Mara Vale")
            options = editor.parse_opts(job["text"])
            self.assertEqual((options["length"], options["song"], options["song_at"]),
                             (12, "Artist - Track", 65.125))
            self.assertIn("dreamy", job["text"])


class SubjectScreeningTests(unittest.TestCase):
    def test_uninspected_source_is_not_rejected_and_response_must_be_a_list(self):
        import editor_ai as editor
        frames = [np.zeros((20, 20, 3), dtype=np.uint8)]
        metadata = {k: dict(vid=k, title=k) for k in ("a", "b", "c")}
        sources = list(metadata)
        infos = [dict(w=20, h=20)] * 3
        analyses = [dict(dur=2)] * 3
        descriptions = [dict(main_subject="a scene", category="other")] * 2

        def run(answer):
            def images(source, *args, **kwargs):
                return iter([] if source == "c" else frames)
            with mock.patch.dict(editor.AI, dict(ok=True)), \
                 mock.patch.object(editor, "ffmpeg_frames", side_effect=images), \
                 mock.patch.object(editor, "grid_jpeg", return_value="image"), \
                 mock.patch.object(editor, "ai_json", side_effect=descriptions + [answer]):
                return editor.check_same_subject(sources, infos, analyses, "Subject", metadata, None)
        self.assertEqual(run(dict(keep=["a"], reason="visible")), [0, 2])
        self.assertEqual(run(dict(keep="a", reason="invalid")), [0, 1, 2])
        self.assertEqual(run(dict(keep=["unknown"], reason="invalid")), [0, 1, 2])



class SourceEvidenceTests(unittest.TestCase):
    def setUp(self):
        import editor_ai
        self.editor = editor_ai

    def track(self, main, **kw):
        n = len(main)
        return dict(dict(dur=n*.25, n=n, main=np.array(main), id_ref=True,
                         person_mode=True, needs_id=True, scene=np.zeros(n),
                         score=np.ones(n), facesize=np.ones(n), motion=np.ones(n)), **kw)

    def test_confirmed_identity_missing_and_out_of_bounds(self):
        e = self.editor
        an = self.track([1, 1, 1, 1], dur=2)
        self.assertTrue(e.shot_is_them(an, 0, 1)[0])
        self.assertFalse(e.shot_is_them(an, 0, 2)[0])
        self.assertFalse(e.shot_is_them(an, 0, 2.5)[0])
        self.assertFalse(e.shot_is_them(an, float("nan"), 1)[0])
        with self.assertRaises(e.UserError):
            e.validate_confirmed_plan([dict(src=0, s=1, span=1)], [an])

    def test_unsafe_neighbor_extension_cannot_bypass_identity(self):
        e = self.editor
        ans = [self.track([1]*4+[0]*8), self.track([0]*12)]
        plan = [dict(src=0, s=0., span=.75, dur=.75, speed=1., t0=0.),
                dict(src=1, s=0., span=1.5, dur=1.5, speed=1., t0=.75)]
        with self.assertRaises(e.UserError):
            e.enforce_identity(plan, ans)
        self.assertEqual(len(plan), 2)
        self.assertEqual(plan[0]["span"], .75)

    def test_group_advice_and_low_clip_quality_do_not_remove_good_windows(self):
        from pathlib import Path
        import tempfile
        e = self.editor
        class Checkpoint(Exception):
            pass
        def analyze(p, *_):
            quality = .2 if Path(p).name == "mixed.mp4" else .9
            return dict(dur=4., n=16, qclip=quality, qbin=np.r_[np.zeros(8), np.ones(8)],
                        words=[], sents=[], lang=None, embs=[], motion=np.ones(16))
        def brief(_title, ans, _topic):
            self.assertEqual(len(ans), 3)  # mixed + two distinct good clips, not exact copy
            self.assertEqual([a["source_index"] for a in ans], [0, 1, 2])
            self.assertEqual(ans[0]["qclip"], .2)
            self.assertTrue(all(a["strict_q"] for a in ans))
            raise Checkpoint
        with tempfile.TemporaryDirectory() as td:
            paths = [Path(td)/p for p in ("mixed.mp4", "good.mp4", "other.mp4", "dup.mp4")]
            for p, payload in zip(paths, (b"mixed", b"good", b"other", b"good")):
                p.write_bytes(payload)
            with mock.patch.object(e, "media_info", return_value=dict(has_video=True, duration=4, has_audio=False)), \
                 mock.patch.object(e, "analyze", side_effect=analyze), \
                 mock.patch.object(e, "ai_ready", return_value=True), \
                 mock.patch.object(e, "release_whisper"), \
                 mock.patch.object(e, "wikidata_is_human", return_value=False), \
                 mock.patch.object(e, "check_same_subject", return_value=[1, 2, 3]), \
                 mock.patch.object(e, "ai_label_footage"), \
                 mock.patch.object(e, "local_brief", side_effect=brief), \
                 mock.patch.dict(e.AI, dict(ok=True)), mock.patch.object(e, "AI_MODE", "auto"):
                with self.assertRaises(Checkpoint):
                    e.render_candidate(paths, dict(name="Test", ai=True), None, Path(td)/"out")


class StoryDirectionTests(unittest.TestCase):
    def setUp(self):
        self.cards = [dict(n=i+1, source=i, at=1., fits=list(director.STORY_PHASES)) for i in range(3)]
        self.reply = dict(hook=1, payoff=2, resolution=3, intent="Reveal, build anticipation, resolve.")

    def test_require_grounded_distinct_moments_and_chronology(self):
        self.assertIsNotNone(director.story_cards_reply(self.reply, self.cards))
        for bad in (dict(self.reply, hook=True), dict(self.reply, payoff=9),
                    dict(self.reply, resolution=2), dict(self.reply, command="delete")):
            self.assertIsNone(director.story_cards_reply(bad, self.cards))
        wrong = [dict(c) for c in self.cards]
        wrong[1]["fits"] = ["hook"]
        self.assertIsNone(director.story_cards_reply(self.reply, wrong))
        reverse = [dict(c, source=1, at=float(3-i)) for i,c in enumerate(self.cards)]
        self.assertIsNone(director.story_cards_reply(self.reply, reverse))

    def test_model_uses_numbered_visual_evidence_and_cancel_propagates(self):
        ask = mock.Mock(return_value=self.reply)
        result = director.story_treatment(self.cards, {}, {"brief":"emotional"}, ask, "sheet")
        self.assertEqual(result["anchors"]["payoff"]["n"], 2)
        self.assertEqual(ask.call_args.kwargs["images"], ["sheet"])
        self.assertIn("emotional", ask.call_args.args[0])
        with self.assertRaises(Cancelled):
            director.story_treatment(self.cards, {}, {}, mock.Mock(side_effect=Cancelled), "sheet")

    def test_story_anchor_alignment_measures_actual_window_not_intention(self):
        story = dict(status="directed", anchors=director.story_cards_reply(self.reply, self.cards)["anchors"])
        plan = [dict(src=0, s=.5, span=1., story_phase="hook"),
                dict(src=1, s=1.5, span=.5, story_phase="payoff"),
                dict(src=2, s=0., span=2., story_phase="resolution", card=True)]
        self.assertEqual(director.story_alignment(plan, story),
                         [dict(phase="hook", retained=True), dict(phase="payoff", retained=False),
                          dict(phase="resolution", retained=False)])

    def test_rendered_anchor_requires_sample_and_order(self):
        story=dict(status="directed",anchors=director.story_cards_reply(self.reply,self.cards)["anchors"])
        plan=[dict(src=i,s=.5,span=1.,story_phase=phase,story_target=story["anchors"][phase])
              for i,phase in enumerate(director.STORY_PHASES)]
        for i,p in enumerate(plan):
            director.observe_rendered_anchor(p,.99,30*i+15,30,30)
        true=director.story_alignment(plan,story,rendered=True)
        self.assertTrue(all(x["retained"] and x["rendered_evidence"]=="source-time" for x in true))
        self.assertEqual([x["output_frame"] for x in true],[15,45,75])
        stale=[dict(x) for x in plan]
        stale[0].pop("_story_sample")
        self.assertFalse(director.story_alignment(stale,story,rendered=True)[0]["retained"])
        self.assertTrue(director.story_alignment(stale,story)[0]["retained"])
        # Correct sources and contained points do not excuse reversed output.
        swapped=[plan[2],plan[1],plan[0]]
        self.assertTrue(all(not r["retained"] for r in director.story_alignment(swapped,story)))
        for i,p in enumerate(swapped):
            p.pop("_story_sample")
            director.observe_rendered_anchor(p,.99,30*i+15,30,30)
        self.assertFalse(director.preserves_story(true,director.story_alignment(swapped,story,rendered=True)))

    def test_actual_assignment_respects_model_anchors_through_capacity_and_swaps(self):
        import json
        import random
        import editor_ai as e
        ans = [dict(dur=6., motion=np.linspace(.2+i*.2, 1+i*.2, 24),
                    facesize=np.full(24,.1+i*.04), scene=np.zeros(24), score=np.ones(24))
               for i in range(5)]
        candidates = [dict(si=i,t=t,v=float(10-i),inten=.5,face=.2)
                      for i in range(5) for t in (1.5,3.5)]
        def direct(prompt, images):
            data=json.loads(prompt.split("Data: ",1)[1])
            self.assertEqual(len(images),1)
            cards=data["cards"]
            selected={}
            used=set()
            for phase in director.STORY_PHASES:
                c = next(c for c in cards if phase in c["fits"] and c["source"] not in used)
                selected[phase] = c["n"]
                used.add(c["source"])
            return dict(selected,intent="A grounded visual arc")
        story={}
        with mock.patch.object(e,"grab_frame",return_value=np.zeros((20,20,3),np.uint8)), \
             mock.patch.object(e,"shot_desc",return_value=None), \
             mock.patch.object(e,"vision_describe",return_value=None), \
             mock.patch.object(e,"aesthetic_scores",return_value=None), \
             mock.patch.object(e,"window_penalty",return_value=0.), \
             mock.patch.object(e,"grid_jpeg",return_value="sheet"):
            order=e.plan_by_roles(ans,candidates,[0.,1.,2.,3.,4.],[1.]*4,None,4.,
                                  "hype",None,1.,[],random.Random(1),["x"]*5,
                                  story=story,story_context={"brief":"test"},ask_story=direct)
        self.assertEqual(story["status"],"directed")
        for phase,slot in story["slots"].items():
            _,si,t=order[slot]
            self.assertEqual((si,t),(story["anchors"][phase]["source"],story["anchors"][phase]["at"]))

    def test_repeat_repair_prefers_nonanchor_but_hard_fault_still_repaired(self):
        plan=[dict(src=0,s=0.,span=1.),dict(src=1,s=0.,span=1.),
              dict(src=2,s=0.,span=1.,story_target=dict(source=2,at=.5))]
        qc=dict(repeat=[2],repeat_pairs=[(0,2)])
        self.assertEqual(director.repair_targets(qc,plan),[0])
        self.assertEqual(director.repair_targets(dict(qc,frozen=[2]),plan),[2])
        plan[0]["story_target"]=dict(source=0,at=.5)
        self.assertEqual(director.repair_targets(qc,plan),[2])

    def test_story_repair_guard_rejects_lost_hook_and_impulse(self):
        before=[dict(phase="hook",retained=True,measured_impulse_retained=True),
                dict(phase="payoff",retained=True),dict(phase="resolution",retained=False)]
        self.assertTrue(director.preserves_story(before,before))
        self.assertFalse(director.preserves_story(before,[dict(before[0],retained=False),*before[1:]]))
        self.assertFalse(director.preserves_story(before,[dict(before[0],measured_impulse_retained=False),*before[1:]]))
        self.assertFalse(director.preserves_story(before,None))

    def test_replacement_retains_anchor_and_prefers_sustained_movement(self):
        import editor_ai as e
        a=dict(dur=12.,motion=np.r_[np.ones(25)*2.,np.zeros(23)],score=np.ones(48))
        b=dict(dur=12.,motion=np.ones(48)*99.,score=np.ones(48)*99.)
        target=dict(source=0,at=6.125,temporal=dict(source=0,measured_impulse=5.8))
        shot=dict(src=0,s=4.48,span=3.28,dur=3.28,story_target=target)
        plan=[shot]
        with mock.patch.object(e,"shot_is_them",return_value=(True,1.)), \
             mock.patch.object(e,"shot_is_clean",return_value=True), \
             mock.patch.object(e,"window_penalty",return_value=0.), \
             mock.patch.object(e,"crop_center",return_value=(.5,.5,False)):
            self.assertTrue(e.replace_moment(shot,[a,b],plan,prefer_motion=True))
        self.assertEqual(shot["src"],0)
        self.assertLess(shot["s"],4.48)
        self.assertTrue(shot["s"]<=5.8<shot["s"]+shot["span"])
        self.assertTrue(shot["s"]<=6.125<shot["s"]+shot["span"])
        original=dict(shot)
        with mock.patch.object(e,"shot_is_them",return_value=(True,1.)), \
             mock.patch.object(e,"shot_is_clean",side_effect=lambda an,*_:an is b):
            self.assertFalse(e.replace_moment(shot,[a,b],plan,prefer_motion=True))
        self.assertEqual(shot,original)



class MotivatedEffectTests(unittest.TestCase):
    def test_only_eligible_actions_and_explicit_exclusions(self):
        plan=[dict(src=0,s=0.,span=1.,dur=1.,zoom="shake",flash=True,rgb=True,
                   hits=[(.1,"glitch",3,0)],t0=0.,zi=1.),
              dict(src=1,s=.2,span=1.,dur=1.,t0=1.,zoom="push",tin="whip",sfx="whoosh",
                   _strong_hit=True,hit_sync=.08),
              dict(src=0,s=2.,span=.8,dur=.8,t0=2.,zoom="push",dialogue=True)]
        opts=director.effect_options(plan,[],"hard",{"flicker":True})
        self.assertIn("gentle_push",opts[0])
        self.assertNotIn("restrain_flash",opts[0])
        self.assertIn("accent_punch",opts[1])
        self.assertNotIn(2,opts)
        plan[1]["hit_sync"]=.6
        self.assertNotIn("accent_punch",director.effect_options(plan,[],"hard",{})[1])

    def test_model_decisions_are_bounded_and_do_not_change_source_clock(self):
        plan=[dict(src=0,s=0.,span=1.,dur=1.,zoom="shake",t0=0.,zi=1.,tout="whip"),
              dict(src=1,s=.2,span=1.,dur=1.,t0=1.,zoom="push",tin="whip",sfx="whoosh")]
        cards=[dict(index=0,options=["gentle_push"]),dict(index=1,options=["clean_join"])]
        raw=dict(adjustments=[dict(index=0,operation="gentle_push",reason="Reveal face"),
                              dict(index=1,operation="clean_join",reason="Match gesture")])
        got=director.choose_effects(cards,{},lambda *a,**k:raw,"sheet")
        self.assertEqual(got,raw["adjustments"])
        old=[[p[k] for k in ("src","s","span","dur","t0")] for p in plan]
        director.apply_effects(plan,got)
        self.assertEqual(old,[[p[k] for k in ("src","s","span","dur","t0")] for p in plan])
        self.assertEqual(plan[0]["zoom"],"push")
        self.assertIsNone(plan[0]["tout"])
        self.assertIsNone(plan[1]["tin"])
        self.assertIsNone(plan[1]["sfx"])
        for bad in ([dict(index=4,operation="gentle_push",reason="invented")],
                    [dict(index=0,operation="glitch",reason="forbidden")],
                    raw["adjustments"]+raw["adjustments"]):
            self.assertIsNone(director.validate_effects(dict(adjustments=bad),cards))


class TemporalEvidenceTests(unittest.TestCase):
    def card(self,n=1,impulse=4.02):
        return dict(n=n,source=n-1,at=4.,times=[3.65,4.,4.35],impulse=impulse)

    def reply(self,n=1,role="payoff",**fields):
        row=dict(n=n,role=role,same_subject=True,clear=True,before="Arm approaching object",
                 after="Arm extended beyond object")
        row.update(fields)
        return row

    def test_payoff_needs_independent_acceleration_and_specific_row(self):
        cards=[self.card(),self.card(2,None)]
        result=director.temporal_reply(dict(observations=[self.reply(),self.reply(2),self.reply(3)]),cards)
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["measured_impulse"],4.02)
        self.assertEqual(result[0]["evidence"],[3.65,4.,4.35])
        self.assertEqual(result[0]["status"],"model advisory")

    def test_ambiguous_malformed_duplicate_and_invented_times_rejected(self):
        for row in (self.reply(clear=False),self.reply(same_subject=False),
                    self.reply(n=0),self.reply(role="victory"),self.reply(time=4.),
                    self.reply(after="Arm approaching object"),self.reply(role=[])):
            self.assertEqual(director.temporal_reply(dict(observations=[row]),[self.card()]),[])
        self.assertEqual(director.temporal_reply(dict(observations=[self.reply(),self.reply(role="build")]),
                                                  [self.card()]),[])

    def test_build_not_a_payoff_and_no_model_fallback(self):
        c=self.card(impulse=None)
        r=director.observe_actions([c],"image",{},mock.Mock(return_value=dict(observations=[self.reply(role="build")])))
        self.assertEqual(r[0]["role"],"build")
        self.assertIsNone(r[0]["measured_impulse"])
        self.assertEqual(director.observe_actions([c],"image",{},mock.Mock(side_effect=RuntimeError)),[])
        with self.assertRaises(Cancelled):
            director.observe_actions([c],"image",{},mock.Mock(side_effect=Cancelled))

    def test_payoff_event_retention_separate_from_still_anchor(self):
        story=dict(status="directed",anchors=dict(payoff=dict(source=0,at=4.,
              temporal=dict(source=0,measured_impulse=4.12))))
        shot=dict(story_phase="payoff",src=0,s=3.8,span=.25)
        self.assertEqual(director.story_alignment([shot],story),
                         [dict(phase="payoff",retained=True,measured_impulse_retained=False)])
        shot["span"]=.4
        self.assertTrue(director.story_alignment([shot],story)[0]["measured_impulse_retained"])


class StaticTailRepairTests(unittest.TestCase):
    def test_tail_trim_keeps_anchor_and_next_source_mapping(self):
        from studio.director import trim_static_tail, retained_story_points
        a=dict(src=0,s=4.48,span=3.28,dur=3.28,t0=0.,speed=1.,
               story_target=dict(source=0,at=6.125))
        b=dict(src=1,s=8.14,span=.8,dur=1.6,t0=3.28,speed=.5,
               story_target=dict(source=1,at=8.5))
        plan=[a,b]
        qc=dict(freeze_causes=[(2.,1.3,0,"static")])
        r=trim_static_tail(plan,0,qc,30)
        self.assertIsNotNone(r)
        self.assertLess(r[0]["dur"],2.05)
        self.assertEqual(retained_story_points(r[0]),(6.125,))
        self.assertEqual(retained_story_points(r[1]),(8.5,))
        self.assertAlmostEqual(r[1]["s"]+r[1]["span"],b["s"]+b["span"])
        self.assertAlmostEqual(r[0]["dur"]+r[1]["dur"],a["dur"]+b["dur"])
        self.assertAlmostEqual(r[1]["s"]+(b["t0"]-r[1]["t0"])*b["speed"],b["s"])
        self.assertEqual(a["dur"],3.28)

    def test_refuse_timed_effect_internal_hold_and_impossible_anchor(self):
        from studio.director import trim_static_tail
        a=dict(src=0,s=4.48,span=3.28,dur=3.28,t0=0.,speed=1.)
        b=dict(src=1,s=8.14,span=.8,dur=1.6,t0=3.28,speed=.5)
        qc=dict(freeze_causes=[(2.,1.3,0,"static")])
        for bad in (dict(a,ramp=True),dict(a,hits=[(1.,"look")]),
                    dict(a,story_target=dict(source=0,at=7.7))):
            self.assertIsNone(trim_static_tail([bad,b],0,qc,30))
        self.assertIsNone(trim_static_tail([a,dict(b,s=.1)],0,qc,30))
        self.assertIsNone(trim_static_tail([a,b],0,dict(freeze_causes=[(1.,.5,0,"static")]),30))

if __name__ == "__main__":
    unittest.main()


class WholeTimelineChronologyTests(unittest.TestCase):
    @staticmethod
    def fixture(ids=(1,2,0)):
        import editor_ai as e
        early,middle,late=ids
        anchors={phase:dict(source=si,at=at) for phase,si,at in
                 zip(director.STORY_PHASES,ids,(1.5,1.5,7.5))}
        story=dict(status="directed",anchors=anchors,observed_cards=[(si,at) for si in ids for at in (1.5,4.,7.5)])
        ans=[dict(dur=10.,score=np.full(40,2+i*.2),motion=np.full(40,2.),
                  faces=[[]]*40,mx=np.full(40,.5),scene=np.zeros(40)) for i in range(3)]
        plan=[e.shot(si,at,1.,t0=float(i),no_track=True,zi=0.)
              for i,(si,at) in enumerate(((early,1.),(middle,1.),(late,3.),(early,1.2),(late,7.)))]
        for i,phase in zip((0,1,4),director.STORY_PHASES):
            plan[i].update(story_phase=phase,story_target=anchors[phase])
        return plan,ans,story

    def test_explicit_intent_only(self):
        for brief in ("Preserve natural chronology.","Show the car rebuild in chronological order.","Tell it chronologically."):
            self.assertTrue(director.explicit_chronology(brief),brief)
        for brief in ("An emotional family story", "Cut out of order", "A rap montage",
                      "Don't preserve chronology.", "In chronological order, except use a flashback.",
                      "Keep a non-linear story", "Use reverse chronology",
                      "Follow chronology in the opening, then intercut the two timelines",
                      "Preserve chronology except for one flash-forward"):
            self.assertFalse(director.explicit_chronology(brief),brief)

    def test_global_path_respects_fixed_future_anchor_and_unknowns(self):
        seq=(2,0,1)
        rows=[[(2,0.,1.,0.)],[(0,1.,3.,100.),(0,0.,1.,1.),(1,0.,1.,99.)],
              [(0,1.2,2.,0.)],[(1,0.,1.,0.)]]
        self.assertEqual(director.ordered_windows(rows,seq)[1],(0,0.,1.,1.))
        rows[1]=[(0,1.,3.,100.),(9,0.,.2,99.)]
        self.assertIsNone(director.ordered_windows(rows,seq))

    def test_repair_filler_for_shuffled_inputs_preserves_anchors_and_output_slots(self):
        import editor_ai as e
        for ids in ((1,2,0),(2,0,1)):
            plan,ans,story=self.fixture(ids)
            original=[(p["t0"],p["dur"],p["span"],p["speed"],p["zoom"]) for p in plan]
            anchors=[(p["src"],p["s"],p["story_target"]) for p in plan if p.get("story_target")]
            self.assertTrue(e.plan_source_progression(plan,ans,story))
            audit=director.source_progression(plan,story)
            self.assertEqual(audit["status"],"consistent",audit)
            self.assertEqual(original,[(p["t0"],p["dur"],p["span"],p["speed"],p["zoom"]) for p in plan])
            self.assertEqual(anchors,[(p["src"],p["s"],p["story_target"]) for p in plan if p.get("story_target")])
            self.assertEqual(sorted(set(audit["sequence"])),[0,1,2])
            self.assertEqual(sorted(set(audit["sequence"]),key=ids.index),list(ids))
            self.assertTrue(all(x["retained"] for x in director.story_alignment(plan,story)))
            self.assertEqual(director.source_progression(plan,story,rendered=True)["status"],"unverified")

    def test_untouched_timed_unknown_or_unobserved_inputs(self):
        import copy
        import editor_ai as e
        for mode in ("fourth unknown source","dialogue","no evidence","missing anchor marker","no directed model"):
            plan,ans,story=self.fixture()
            if mode=="fourth unknown source":ans.append(ans[0])
            elif mode=="dialogue":plan[3]["dialogue"]=True
            elif mode=="no evidence":story["observed_cards"]=[]
            elif mode=="missing anchor marker":plan[1].pop("story_target")
            else:story["status"]="fallback"
            original=copy.deepcopy(plan)
            self.assertFalse(e.plan_source_progression(plan,ans,story))
            self.assertEqual(original,plan)
            self.assertEqual(director.source_progression(plan,story)["status"],"unverified")
        self.assertIsNone(director.source_progression(plan,{}))

    def test_infeasible_clean_window_abstains_rather_than_skip_or_invent(self):
        import editor_ai as e
        plan,ans,story=self.fixture()
        for a in ans:a["bad_windows"]=[(0.,10.)]
        before=[(p["src"],p["s"]) for p in plan]
        self.assertFalse(e.plan_source_progression(plan,ans,story))
        self.assertEqual(before,[(p["src"],p["s"]) for p in plan])
        audit=director.source_progression(plan,story)
        self.assertEqual(audit["status"],"violation")
        self.assertIn((3,"earlier anchor source"),audit["violations"])
        self.assertIn((3,"source time reused or reversed"),audit["violations"])

    def test_reader_all_shots_and_repair_guard_fail_closed(self):
        import editor_ai as e
        plan,ans,story=self.fixture()
        self.assertTrue(e.plan_source_progression(plan,ans,story))
        for p in plan:
            for i in range(3):director.observe_progression(p,p["s"]+.1*i,3,30)
        passed=director.source_progression(plan,story,True)
        self.assertEqual(passed["status"],"consistent")
        plan[2].pop("_progression_trace")
        self.assertFalse(director.preserves_progression(passed,director.source_progression(plan,story,True)))
        for t in (0.,.7,.3):director.observe_progression(plan[2],plan[2]["s"]+t,3,30)
        broken=director.source_progression(plan,story,True)
        self.assertIn((2,"reader rewind"),broken["violations"])
        self.assertFalse(director.preserves_progression(passed,broken))
        self.assertFalse(director.preserves_progression(passed,None))

    def test_decoded_frames_agree_with_realized_five_shot_order(self):
        """Rendered silent moving labels; verifies chronology, not viewer taste."""
        import copy
        import os
        from pathlib import Path
        import subprocess
        import tempfile
        import cv2
        import editor_ai as e
        from studio import competition
        plan,ans,story=self.fixture()
        baseline=copy.deepcopy(plan)
        self.assertTrue(e.plan_source_progression(plan,ans,story))
        for p in baseline:p["_audit_progression"]=True
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ,{"EDITOR_RIFE":"off"}), \
             mock.patch.multiple(e,W=160,H=96,FPS=15,_ENC="libx264"), \
             mock.patch.object(e,"master_audio",return_value="audio_master.m4a"):
            wd=Path(tmp);srcs=[]
            for si in range(3):
                path=wd/f"input-{si}.mp4"
                vid=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"mp4v"),15,(160,96))
                self.assertTrue(vid.isOpened())
                for j in range(150):
                    frame=np.full((96,160,3),45,np.uint8)
                    x=12+(j*2)%90;y=9+si*32
                    cv2.rectangle(frame,(x,y),(x+40,y+14),(235,235,235),-1)
                    vid.write(frame)
                vid.release();srcs.append(str(path))
            infos=[e.media_info(p) for p in srcs]
            self.assertTrue(all(not info["has_audio"] for info in infos))
            subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","lavfi","-i","anullsrc=r=48000:cl=stereo",
                            "-t","5","-c:a","aac",str(wd/"audio_master.m4a")],check=True)
            style=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,
                       vignette=False,sharpen=0.)
            for label,trial,status in (("bad",baseline,"violation"),("ordered",plan,"consistent")):
                out=wd/f"{label}.mp4"
                e.render(trial,srcs,infos,wd,"silent.wav",None,out,dict(style),"crop",None,None)
                actual=director.source_progression(trial,story,rendered=True)
                self.assertEqual(actual["status"],status,actual)
                cap=cv2.VideoCapture(str(out));ids=[]
                for i in range(len(trial)):
                    cap.set(cv2.CAP_PROP_POS_FRAMES,i*15+7)
                    ok,image=cap.read();self.assertTrue(ok)
                    ids.append(int(np.argmax([image[k*32:(k+1)*32].mean() for k in range(3)])))
                cap.release()
                self.assertEqual(ids,actual["sequence"])
                alignment=director.story_alignment(trial,story,rendered=True)
                self.assertTrue(all(x["retained"] for x in alignment))
                qc=e.qc_render(out,trial,[],5.)
                measured=competition.inspect_render(dict(path=str(out),fps=15,duration=5.,timeline=trial,qc=qc,
                        intentional_silence=True,story_alignment=alignment,chronology=actual))
                self.assertEqual(measured["frames"],75)
                self.assertTrue(measured["silent"])
                self.assertEqual(measured["story_lost"],int(label=="bad"))


class DirectedVisualLoopTests(unittest.TestCase):
    def test_conflicting_loop_does_not_partially_relocate_hook(self):
        import copy
        import editor_ai as e
        plan=[e.shot(si,start,1.,look="film",t0=float(j)) for j,(si,start) in enumerate(
            ((0,.1),(1,3.),(1,1.),(0,4.),(1,4.),(1,5.)))]
        anchors={phase:dict(source=plan[j]["src"],at=plan[j]["s"]+.4)
                 for phase,j in zip(director.STORY_PHASES,(0,2,5))}
        story=dict(status="directed",anchors=anchors)
        for phase,j in zip(director.STORY_PHASES,(0,2,5)):
            plan[j].update(story_phase=phase,story_target=anchors[phase])
        ans=[dict(dur=8.),dict(dur=8.)]
        baseline=copy.deepcopy(plan)
        self.assertTrue(all(r["retained"] for r in director.story_alignment(plan,story)))
        self.assertFalse(e.try_visual_loop(plan,ans,story))
        self.assertEqual(plan,baseline)  # both hook AND ending unchanged
        self.assertEqual(story["visual_loop"]["status"],"withheld")
        # The same optional replay remains available when no grounded story
        # constrains it: no arbitrary ban on a nonlinear visual motif.
        self.assertTrue(e.try_visual_loop(plan,ans,None))
        self.assertAlmostEqual(plan[0]["s"],1.1)
        self.assertEqual(plan[-1]["src"],plan[0]["src"])
        self.assertAlmostEqual(plan[-1]["s"]+plan[-1]["span"],plan[0]["s"])
        self.assertTrue(plan[-1]["loop_tail"])

    def test_long_directed_loop_retains_exact_decoded_resolution(self):
        """The longer output must keep the same physically observed ending.

        Pixels establish marker identity and source-frame matching. A fixed
        output grid and known-card reply isolate selection, not fake model
        perception or an artificial subjective-quality score.
        """
        import json
        import os
        import random
        import subprocess
        import tempfile
        from pathlib import Path
        import cv2
        import editor_ai as e
        from studio import competition
        def identify(img):
            signed=img.astype(np.int16)
            red=signed[:,:,2]-signed[:,:,0]>110
            blue=signed[:,:,0]-signed[:,:,2]>110
            if blue.mean()>red.mean():return 3,float(blue.mean())
            yy=np.nonzero(red)[0]
            cy=float(np.mean(yy))*192/img.shape[0] if len(yy) else -1.
            return int(np.argmin([abs(cy-(49.5+si*13)) for si in range(3)])),float(red.mean())
        def signature(image):
            g=cv2.cvtColor(cv2.resize(image,(160,96),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
            v=g.astype(np.float32).reshape(-1);v-=v.mean()
            return v/(np.linalg.norm(v)+1e-8)
        def decode(path):
            cap=cv2.VideoCapture(str(path)); result=[]
            try:
                while True:
                    ok,fr=cap.read()
                    if not ok:break
                    result.append(fr)
            finally:cap.release()
            return result
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.dict(os.environ,{"EDITOR_SCENES":"off","EDITOR_RIFE":"off"}), \
             mock.patch.multiple(e,W=320,H=192,FPS=15,_ENC="libx264"), \
             mock.patch.object(e,"face_detector",return_value=None), \
             mock.patch.object(e,"person_segmenter",return_value=None), \
             mock.patch.object(e,"person_size",return_value=None), \
             mock.patch.object(e,"vision_describe",return_value=None), \
             mock.patch.object(e,"aesthetic_scores",return_value=None):
            wd=Path(tmp);paths=[];infos=[];ans=[]
            y,x=np.mgrid[:384,:640]
            for si in range(4):
                path=wd/f"marker-{si}.mp4"
                vw=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"mp4v"),15,(640,384))
                self.assertTrue(vw.isOpened())
                rng=np.random.default_rng(10+si)
                base=np.clip(100+34*np.sin(x/16)+27*np.sin(y/13)+rng.integers(-32,33,size=(384,640)),
                             30,190).astype(np.uint8)
                base=cv2.cvtColor(base,cv2.COLOR_GRAY2BGR)
                for j in range(120):
                    frame=np.roll(base,j*(2 if si<3 else 4)+int((0 if si<3 else 24)*np.sin(j*.2)),axis=1)
                    x1=110+int(70*np.sin(j*(.14 if si<3 else .46)+si))
                    cv2.rectangle(frame,(x1,60+si*26),(x1+100,140+si*26),
                                  (18,25,240) if si<3 else (240,25,18),-1)
                    x2=250+int(130*np.sin(j*(.10 if si<3 else .60)+si))
                    cv2.circle(frame,(x2,250),36+si*8,(225,210,180),-1)
                    vw.write(frame)
                vw.release();paths.append(str(path))
                info=e.media_info(path);infos.append(info)
                self.assertFalse(info["has_audio"])
                an=e.analyze(path,info,None)
                obs=[identify(f) for f in e.ffmpeg_frames(path,320,192,fps=4)]
                self.assertGreaterEqual(len(obs),an["n"])
                self.assertTrue(all(i==si and share>.02 for i,share in obs))
                an.update(group=str(si),vis_ok=False,broll=si==3)
                if si<3:
                    an.update(person_mode=True,id_ref=True,needs_id=True,
                              main=np.array([i==si and share>.02 for i,share in obs[:an["n"]]],float),
                              other=np.zeros(an["n"]))
                ans.append(an)
            self.assertGreaterEqual(sum(e.shot_is_them(ans[si],t,t+1.)[0]
                                       and e.shot_is_clean(ans[si],t,t+1.)
                                       and e.window_penalty(ans[si],t,t+1.,False)<1.5
                                       for si in range(3) for t in range(1,6)),12)
            reference=np.array([signature(f) for f in decode(paths[2])])
            self.assertEqual(len(reference),120)
            def direct(prompt,images=None,**kwargs):
                self.assertEqual(len(images),1)
                cards=json.loads(prompt.split("Data: ",1)[1])["cards"]
                return dict(intent="Grounded subject-marker arc",**{
                    phase:next(c["n"] for c in cards if phase in c["fits"] and c["source"]==si)
                    for si,phase in enumerate(director.STORY_PHASES)})
            def planned(n,loop,directed=True):
                st=e.make_style("montage","normal",None,rng=random.Random(1))
                st.update(_srcs=paths,_story_context={"brief":"Nonlinear montage: open on marker 0, payoff 1, finish 2."},
                          _category="cinematic",intent="cinematic",broll=.1,repeat=0,cards=0,end_card=False,
                          dialogue=False,breaks=0,slowmo=False,ramps=0,flash=0,shake=0,hits=0,zoom=0,trans=0,
                          grain=0,glow=0,looks=False,contrast=1.,sat=1.,loop=loop,flicker=False,fade_in=0.,
                          doodle=0,no_flash=True,no_glow=True)
                with mock.patch.dict(e.AI,{"ok":directed}),mock.patch.object(e,"ai_json",side_effect=direct), \
                     mock.patch.object(e,"montage_cuts",return_value=(list(np.arange(n+1,dtype=float)),[.5]*(n+1))):
                    plan,_=e.plan_montage(ans,st,float(n),None,random.Random(1))
                self.assertEqual(st["loop"],loop)  # do not change audio/no-fade style
                return plan,st["_story"]
            def rendered(plan,story,n,label):
                for p in plan:
                    p.update(zoom="static",base=1.,zi=0.,no_track=True,hits=[],flash=False,rgb=False,
                             tin=None,tout=None,look="film")
                audio=wd/f"silent-{n}.m4a"
                if not audio.exists():
                    subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","lavfi","-i",
                                    "anullsrc=r=48000:cl=stereo","-t",str(n),"-c:a","aac",str(audio)],check=True)
                style=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,
                           vignette=False,sharpen=0.)
                out=wd/f"{label}.mp4"
                with mock.patch.object(e,"master_audio",return_value=audio.name):
                    e.render(plan,paths,infos,wd,"silent.wav",None,out,style,"crop",None,None)
                pictures=decode(out)
                self.assertEqual(len(pictures),n*15)
                qc=e.qc_render(out,plan,[],float(n))
                self.assertEqual(qc["notes"],[])
                aligned=director.story_alignment(plan,story,rendered=True)
                measure=competition.inspect_render(dict(path=str(out),fps=15,duration=float(n),timeline=plan,qc=qc,
                                                       intentional_silence=True,story_alignment=aligned))
                self.assertEqual(measure["story_lost"],0)
                return pictures,aligned
            controls=[]
            for n,loop in ((5,True),(7,False),(7,True)):
                plan,story=planned(n,loop)
                self.assertEqual(story["status"],"directed")
                self.assertTrue(all(r["retained"] for r in director.story_alignment(plan,story)))
                self.assertEqual(story.get("visual_loop",{}).get("status"),"withheld" if n==7 and loop else None)
                self.assertFalse(any(p.get("loop_tail") for p in plan))
                e.enforce_identity(plan,ans)
                e.review_edit(plan,ans,paths,None,None)
                self.assertEqual(len(plan),n)
                pics,aligned=rendered(plan,story,n,f"{n}-{loop}")
                self.assertTrue(all(r["retained"] for r in aligned))
                target=story["anchors"]["resolution"]["at"]
                resolution=next(r for r in aligned if r["phase"]=="resolution")
                self.assertGreaterEqual(resolution["output_frame"],(n-1)*15)
                self.assertEqual(identify(pics[resolution["output_frame"]])[0],2)
                # Independent full-picture fingerprint matching of the final
                # 15 frames locates the actual source frame, not just its ID.
                similarities=np.array([signature(f) for f in pics[-15:]])@reference.T
                self.assertGreater(float(similarities.max(1).min()),.90)
                matched=similarities.argmax(1)
                nearest=int(matched[resolution["output_frame"]-(n-1)*15])
                self.assertLessEqual(abs(nearest-round(target*15)),1)
                self.assertTrue(any(abs(int(t)-round(target*15))<=1 for t in matched))
                controls.append((story["anchors"],tuple(matched),[(p["src"],p["s"],p["t0"],p["dur"]) for p in plan]))
            self.assertEqual(controls[0][0],controls[1][0])
            self.assertEqual(controls[1],controls[2])  # exact matched 7s non-loop / guarded-loop outputs
            fallback,story=planned(7,True,False)
            self.assertTrue(fallback[-1].get("loop_tail"))
            self.assertEqual(fallback[0]["src"],fallback[-1]["src"])
            self.assertAlmostEqual(fallback[-1]["s"]+fallback[-1]["span"],fallback[0]["s"])
            pics,aligned=rendered(fallback,story,7,"fallback-loop")
            self.assertIsNone(aligned)
            self.assertEqual(identify(pics[7])[0],identify(pics[-8])[0])
