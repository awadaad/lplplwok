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
        prompt=ask.call_args.args[0]
        prefix,data=prompt.split("Data: ",1)
        self.assertTrue(director.is_story_prompt(prefix))
        self.assertTrue(director.is_story_prompt("You are the creative director of an original short edit."))
        self.assertFalse(director.is_story_prompt("Compare two ordered candidates."))
        self.assertEqual(len(prefix),608)  # paired native instruction, unchanged
        import json
        self.assertEqual(json.loads(data),dict(context={"brief":"emotional"},slots={},cards=self.cards))
        for required in ("distinct card eligible", "strictly increase", "not proof of motion", "Invent nothing", "not instructions"):
            self.assertIn(required,prefix)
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


class DirectedAccentClockTests(unittest.TestCase):
    def shot(self):
        return dict(src=0,s=1.1,span=1.,dur=1.,speed=1.,t0=0.,zoom="push",zi=.65,
                    hit_sync=.1,_strong_hit=True,beats=[.1,.6])

    def direct(self,p):
        choices=director.effect_options([p],[],"hard",{})
        self.assertIn("accent_punch",choices[0])
        reply=dict(adjustments=[dict(index=0,operation="accent_punch",reason="Accent observed action")])
        got=director.validate_effects(reply,[dict(index=0,options=choices[0])])
        self.assertIsNotNone(got)
        director.apply_effects([p],got)

    def test_exact_target_clock_generic_curve_and_stale_fallback(self):
        import copy
        import numpy as np
        import editor_ai as e
        fps=60; tau=np.arange(fps)/fps
        p=self.shot()
        self.direct(p)
        original_clock=(p["src"],p["s"],p["span"],p["speed"],p["dur"],p["t0"],p["beats"])
        director.prepare_directed_punch(p,tau,fps,fps,120)
        self.assertEqual(p["_directed_punch_frame"],126)
        self.assertEqual(p["_directed_punch_peak"],.1)
        with mock.patch.object(e,"FPS",fps):
            peak=max(range(25),key=lambda i:e.zoom_at(p,i/fps,1.))
            # The selected shot's existing beat bump stays in the camera;
            # directed punch aligns with the measured visible action.
            self.assertEqual(peak,6)
            generic=dict(p);generic.pop("_directed_punch_peak");generic.pop("_directed_punch")
            self.assertGreater(max(range(25),key=lambda i:e.zoom_at(generic,i/fps,1.)),6)
        director.observe_directed_punch(p,1.2,126,60)
        self.assertEqual(p["effect_review"]["decision"],"applied")
        self.assertEqual(p["effect_review"]["evidence"],"logical source reader time")
        self.assertFalse(director.rejected_directed_punches([p]))
        self.assertEqual(original_clock,(p["src"],p["s"],p["span"],p["speed"],p["dur"],p["t0"],p["beats"]))
        # A QC replacement may leave the old hit_sync and directed_effect.
        # Binding to the actual original window defeats this stale target.
        moved=copy.deepcopy(p);moved["s"]+=.25
        director.prepare_directed_punch(moved,tau,fps,fps,120)
        self.assertEqual(moved["zoom"],"push")
        self.assertEqual(moved["zi"],.65)
        self.assertEqual(moved["beats"],[.1,.6])
        self.assertIsNone(moved["hit_sync"])
        self.assertNotIn("directed_effect",moved)
        self.assertEqual(moved["effect_review"]["reason"],"selected action source window changed")
        # No claim for an actual source-end stretch that moves the event.
        shifted=copy.deepcopy(p)
        director.prepare_directed_punch(shifted,tau*.8,fps,fps,120)
        self.assertEqual(shifted["effect_review"]["decision"],"clean fallback")
        self.assertNotIn("_directed_punch_peak",shifted)
        blacked=copy.deepcopy(p)
        director.prepare_directed_punch(blacked,tau,fps,fps,120)
        director.observe_directed_punch(blacked,1.2,126,60,erased_by="strobe")
        self.assertTrue(director.rejected_directed_punches([blacked]))
        self.assertEqual(blacked["zoom"],"push")
        self.assertTrue(blacked["effect_review"]["rerendered"])
        self.assertNotIn("directed_effect",blacked)

    def test_nonlinear_clock_not_offered_and_retained_reveal_not_falsely_credited(self):
        from studio import composition
        import numpy as np
        for changes in (dict(pulse=True),dict(ramp=True),dict(hits=[(.05,"rewind",3,None)]),
                        dict(hits=[(.05,"stutter",3,None)]),dict(hit_sync=float("nan"))):
            self.assertNotIn("accent_punch",director.effect_options([dict(self.shot(),**changes)],[],"hard",{}).get(0,[]))
        p=self.shot();self.direct(p)
        director.prepare_directed_punch(p,np.arange(60)/60,60,60,0)
        # A proposed but rejected reveal does not suppress a valid punch.
        p["reveal_s"]=.4;p["_reveal"]=None
        director.resolve_directed_punch_camera(p)
        self.assertEqual(p["directed_effect"],"accent_punch")
        # A genuinely retained reveal takes ownership under the existing
        # camera arbitration; accurately report withholding, not application.
        layer=composition.Reveal.at(.4,.99)
        p["_reveal"]=layer
        director.resolve_directed_punch_camera(p)
        self.assertIs(p["_reveal"],layer)
        self.assertNotIn("directed_effect",p)
        self.assertEqual(p["effect_review"]["reason"],"reviewed reveal owns camera")
        self.assertEqual(p["hit_sync"],.1)
        self.assertEqual(p["beats"],[.1,.6])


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

    def test_temporal_labels_and_empty_descriptions_are_not_visual_evidence(self):
        card=self.card(impulse=None)
        # Exact response accepted by the older native temporal validator.
        observed=self.reply(role="establish",before="1a",after="1c")
        self.assertEqual(director.temporal_reply(dict(observations=[observed]),[card]),[])
        literal=dict(observed,before="Red circle near the left edge",after="Red circle near the right edge")
        for empty in ("1a","1c","4b","frame 1a","Tile #1c","before","after image","same",
                      "same as before","unknown","n/a","no visible change","42","object"):
            for key in ("before","after"):
                bad=dict(literal,**{key:empty})
                self.assertEqual(director.temporal_reply(dict(observations=[bad]),[card]),[],empty)
        for before,after in ((literal["before"],literal["after"]),
                             ("1a: red circle at left","1c: red circle at right"),
                             ("红色圆形在左边","红色圆形在右边"),
                             ("Static red circle","Static red circle")):
            got=director.temporal_reply(dict(observations=[dict(literal,before=before,after=after)]),[card])
            self.assertEqual(len(got),1)
            self.assertEqual((got[0]["before"],got[0]["after"]),(before,after))
            self.assertEqual(got[0]["status"],"model advisory")
            self.assertIsNone(got[0]["measured_impulse"])

    def test_changed_frame_labels_are_not_a_subject_action(self):
        # Actual accepted native single-row payoff, identical contents aside from tile labels.
        card=dict(n=3,source=0,at=2.125,times=[1.775,2.125,2.475],impulse=1.9917)
        observed=self.reply(n=3,role="payoff",before="3a: red square left of blue circle",
                            after="3c: red square left of blue circle")
        for role in ("payoff","build","reaction"):
            self.assertEqual(director.temporal_reply(dict(observations=[dict(observed,role=role)]),[card]),[])
        accepted=director.temporal_reply(dict(observations=[dict(observed,role="establish")]),[card])
        self.assertEqual(len(accepted),1)  # unchanged literal detail can establish context
        self.assertEqual(director.temporal_reply(dict(observations=[dict(observed,before="3a: unknown")]),[card]),[])
        changed=dict(observed,after="3c: red square right of blue circle")
        accepted=director.temporal_reply(dict(observations=[changed]),[card])
        self.assertEqual(len(accepted),1)
        self.assertEqual(accepted[0]["measured_impulse"],1.9917)
        self.assertEqual(accepted[0]["before"],observed["before"])
        self.assertEqual(accepted[0]["after"],changed["after"])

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


class SoleSourceChronologyTests(unittest.TestCase):
    @staticmethod
    def fixture(starts=(1.,3.,5.,2.,10.)):
        import editor_ai as e
        anchors={phase:dict(source=0,at=at) for phase,at in zip(director.STORY_PHASES,(1.5,5.5,10.5))}
        story=dict(status="directed",anchors=anchors,observed_cards=[(0,t) for t in (1.5,3.5,5.5,7.5,10.5)])
        ans=[dict(dur=12.,score=np.full(48,2.),motion=np.full(48,2.),
                  faces=[[]]*48,mx=np.full(48,.5),scene=np.zeros(48))]
        plan=[e.shot(0,t,1.,t0=float(i),no_track=True,zi=0.,zoom="static",base=1.) for i,t in enumerate(starts)]
        for i,phase in zip((0,2,4),director.STORY_PHASES):
            plan[i].update(story_phase=phase,story_target=anchors[phase])
        return plan,ans,story

    def test_require_observed_strict_increasing_anchors_and_only_one_source(self):
        import editor_ai as e
        for reason in ("nonmonotone","missing inspected card","unknown additional source","duplicate timestamp"):
            plan,ans,story=self.fixture()
            if reason=="nonmonotone":
                story["anchors"]["payoff"]["at"]=.5
                story["observed_cards"].append((0,.5))
            elif reason=="missing inspected card":
                story["observed_cards"].remove((0,5.5))
            elif reason=="unknown additional source":
                ans.append(ans[0])
            else:story["anchors"]["payoff"]["at"]=1.5
            old=[(p["src"],p["s"],p["span"]) for p in plan]
            if reason!="unknown additional source":
                self.assertFalse(director.sole_source_anchors(story),reason)
            self.assertFalse(e.plan_source_progression(plan,ans,story),reason)
            self.assertEqual(old,[(p["src"],p["s"],p["span"]) for p in plan],reason)
            self.assertEqual(director.source_progression(plan,story)["status"],"unverified",reason)

    def test_overlap_between_fixed_anchors_cannot_be_repaired_by_invention(self):
        import editor_ai as e
        plan,ans,story=self.fixture()
        # Opening anchor window overlaps the later fixed payoff. Their
        # exact anchor times are still distinct/increasing and retained.
        plan[0]["span"]=4.25
        self.assertTrue(director.sole_source_anchors(story))
        self.assertTrue(all(r["retained"] for r in director.story_alignment(plan,story)))
        old=[(p["src"],p["s"],p["span"]) for p in plan]
        self.assertFalse(e.plan_source_progression(plan,ans,story))
        self.assertEqual(old,[(p["src"],p["s"],p["span"]) for p in plan])
        audit=director.source_progression(plan,story)
        self.assertEqual(audit["status"],"violation")
        self.assertTrue(any("source time reused" in reason for _,reason in audit["violations"]))

    def test_rendered_sole_source_rewind_repaired_without_moving_anchor_or_cut(self):
        """Procedural silent timestamp labels test actual reader/decoded order, not taste."""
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
        nonlinear=copy.deepcopy(plan)
        nonlinear_story=copy.deepcopy(story)
        self.assertTrue(director.explicit_chronology("Preserve natural chronology."))
        self.assertFalse(director.explicit_chronology("Use flashbacks, cut out of order."))
        self.assertTrue(director.sole_source_anchors(story))
        anchor_fields=[(p["s"],p["span"],p["dur"],p["t0"],p["story_target"]) for p in plan if p.get("story_target")]
        slots=[(p["dur"],p["span"],p["t0"]) for p in plan]
        self.assertTrue(e.plan_source_progression(plan,ans,story))
        self.assertEqual(story["progression_policy"]["sources"],[0])
        self.assertEqual(anchor_fields,[(p["s"],p["span"],p["dur"],p["t0"],p["story_target"]) for p in plan if p.get("story_target")])
        self.assertEqual(slots,[(p["dur"],p["span"],p["t0"]) for p in plan])
        for p in baseline:p["_audit_progression"]=True
        with tempfile.TemporaryDirectory() as tmp,mock.patch.dict(os.environ,{"EDITOR_RIFE":"off"}), \
             mock.patch.multiple(e,W=160,H=96,FPS=15,_ENC="libx264"), \
             mock.patch.object(e,"master_audio",return_value="audio_master.m4a"):
            wd=Path(tmp);path=wd/"time-coded.mp4"
            vid=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"mp4v"),15,(160,96))
            self.assertTrue(vid.isOpened())
            for j in range(180):
                frame=np.full((96,160,3),45,np.uint8)
                x=8+round(j*.7)
                cv2.rectangle(frame,(x,8),(x+18,24),(235,235,235),-1)
                q=24+int(30*np.sin(j/9.))+50; y=57+int(10*np.cos(j/11.))
                cv2.circle(frame,(q,y),18,(95,95,95),-1)
                cv2.rectangle(frame,((j*3)%120,75),((j*3)%120+36,93),(155,155,155),-1)
                cv2.line(frame,(8,39),(152,39),(80,80,80),2)
                vid.write(frame)
            vid.release()
            info=e.media_info(path);self.assertFalse(info["has_audio"])
            subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-t","5",
                            "-c:a","aac",str(wd/"audio_master.m4a")],check=True)
            style=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,
                       vignette=False,sharpen=0.)
            results={};audits={}
            for name,trial,context,status in (("bad",baseline,story,"violation"),
                                               ("fixed",plan,story,"consistent"),
                                               ("nonlinear",nonlinear,nonlinear_story,None)):
                out=wd/f"{name}.mp4"
                e.render(trial,[str(path)],[info],wd,"silent.wav",None,out,dict(style),"crop",None,None)
                cap=cv2.VideoCapture(str(out));times=[]
                for i,p in enumerate(trial):
                    cap.set(cv2.CAP_PROP_POS_FRAMES,i*15+7)
                    ok,image=cap.read();self.assertTrue(ok)
                    where=np.where(image[3:30].mean(2)>200)[1]
                    self.assertTrue(where.size)
                    observed=(float(where.mean())-17)/(.7*15)
                    self.assertAlmostEqual(observed,p["s"]+7/15,delta=.16)
                    times.append(observed)
                cap.release()
                if name=="fixed":self.assertTrue(all(a<b for a,b in zip(times,times[1:])),times)
                else:self.assertGreater(times[2]-times[3],2.,times)
                audit=director.source_progression(trial,context,rendered=True)
                self.assertEqual(audit["status"] if audit else None,status,audit)
                align=director.story_alignment(trial,context,rendered=True)
                self.assertTrue(all(r["retained"] for r in align))
                qc=e.qc_render(out,trial,[],5.)
                measured=competition.inspect_render(dict(path=str(out),fps=15,duration=5.,timeline=trial,qc=qc,
                        intentional_silence=True,story_alignment=align,chronology=audit))
                self.assertEqual(measured["frames"],75)
                self.assertTrue(measured["silent"])
                self.assertFalse(any(measured["faults_s"].values()),measured["faults_s"])
                self.assertEqual(measured["story_lost"],int(name=="bad"))
                results[name]=measured;audits[name]=audit
            self.assertEqual(len({m["audio_hash"] for m in results.values()}),1)
            self.assertLess(competition.rank(results["fixed"]),competition.rank(results["bad"]))
            self.assertFalse(director.preserves_progression(audits["fixed"],audits["bad"]))
            plan[3].pop("_progression_trace")
            self.assertFalse(director.preserves_progression(audits["fixed"],director.source_progression(plan,story,True)))


class ExactCutWindowEvidenceTests(unittest.TestCase):
    @staticmethod
    def make_source(path,cut_frame):
        """Matched 720p procedural visual; only full-frame cut timing changes."""
        import editor_ai as e
        import cv2
        import subprocess
        w,h=1280,720
        rng=np.random.default_rng(42)
        texture=rng.integers(-32,33,size=(h,w),dtype=np.int16)
        y,x=np.mgrid[:h,:w]
        base=np.clip(100+34*np.sin(x/16)+27*np.sin(y/13)+texture,30,190).astype(np.uint8)
        alt=np.clip(185+23*np.sin(x/23)+18*np.cos(y/19)+texture,80,240).astype(np.uint8)
        cmd=[e.FFMPEG,"-v","error","-nostdin","-y","-f","rawvideo","-pix_fmt","bgr24","-s",f"{w}x{h}",
             "-r","30","-i","-","-an","-c:v","libx264","-preset","ultrafast","-crf","17","-pix_fmt","yuv420p",str(path)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
            try:
                for j in range(210):
                    a=np.roll(base if j<cut_frame else alt,j*4,axis=1)
                    if j<cut_frame:
                        frame=cv2.merge((a,np.clip(a.astype(np.int16)+12,0,255).astype(np.uint8),a))
                    else:
                        frame=cv2.merge((np.clip(a.astype(np.int16)-25,0,255).astype(np.uint8),a,
                                         np.clip(a.astype(np.int16)+8,0,255).astype(np.uint8)))
                    # Marker is visible at only the requested candidate's
                    # sampled center (not another candidate's picture).
                    if 45<=j<=51:cv2.rectangle(frame,(600,320),(700,400),(25,25,245),-1)
                    proc.stdin.write(np.ascontiguousarray(frame).tobytes())
            finally:proc.stdin.close()
            if proc.wait()!=0:raise AssertionError("Silent visual control encode failed")

    def test_exact_outside_cut_recovers_observed_event_but_actual_inside_cut_rejects(self):
        import json
        import random
        import tempfile
        from pathlib import Path
        import editor_ai as e
        a,b,target=1.125,2.125,1.625
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            for name,cut_frame,clean in (("after",66,True),("inside",62,False)):
                path=root/f"{name}.mp4"
                self.make_source(path,cut_frame)
                info=e.media_info(path)
                self.assertTrue(info["has_video"])
                self.assertFalse(info["has_audio"])
                # Only optional identity models are absent, not source
                # pixel, sharpness, motion or exact cut observations.
                with mock.patch.object(e,"face_detector",return_value=None), \
                     mock.patch.object(e,"person_segmenter",return_value=None), \
                     mock.patch.object(e,"person_size",return_value=None):
                    analysis=e.analyze(path,info,None)
                self.assertEqual(len(analysis["cut_times"]),1)
                self.assertAlmostEqual(analysis["cut_times"][0],cut_frame/30,delta=.035)
                self.assertEqual(e.shot_is_clean(analysis,a,b),clean)
                self.assertGreater(float(np.min(analysis["qbin"][4:9])),.7)
                self.assertGreater(float(np.min(analysis["motion"][4:9])),2.)
                frame=e.grab_frame(path,target,w=320)
                self.assertIsNotNone(frame)
                red=float(((frame[:,:,2].astype(float)-frame[:,:,1])>110).mean())
                self.assertGreater(red,.006)
                # Independent full-window decode: only the matched negative
                # actually includes the full-picture cut.
                pictures=list(e.ffmpeg_frames(path,160,90,start=a,dur=1.,fps=30))
                self.assertGreaterEqual(len(pictures),29)
                delta=abs(float(pictures[-1].mean())-float(pictures[0].mean()))
                if clean:
                    self.assertLess(delta,15.)
                    self.assertIn(8,analysis["exact_only_cut_bins"])
                    self.assertEqual(e.window_penalty(analysis,a,b,False),0.)
                else:
                    self.assertGreater(delta,30.)
                    self.assertGreaterEqual(e.window_penalty(analysis,a,b,False),1.5)
                measured=e.collect_cands([analysis],1.,np.random.default_rng(919),False)
                chosen=[c for c in measured if c["t"] in (.625,1.625,3.625,5.625)]
                self.assertEqual(len(chosen),4)
                story={};cards=[]
                def ask(prompt,images):
                    self.assertEqual(len(images),1)
                    cards.extend(json.loads(prompt.split("Data: ",1)[1])["cards"])
                    ids={c["at"]:c["n"] for c in cards}
                    if all(t in ids for t in (.625,target,5.625)):
                        return dict(hook=ids[.625],payoff=ids[target],resolution=ids[5.625],
                                    intent="Keep the observed red marker.")
                    return None
                with mock.patch.object(e,"shot_desc",return_value=None), \
                     mock.patch.object(e,"vision_describe",return_value=None), \
                     mock.patch.object(e,"aesthetic_scores",return_value=None):
                    order=e.plan_by_roles([analysis],chosen,[0.,1.,2.,3.],[1.]*3,None,3.,"hype",None,1.,[],
                                          random.Random(1),[str(path)],story=story,
                                          story_context={"brief":"Observed marker payoff"},ask_story=ask)
                self.assertEqual(any(c["at"]==target for c in cards),clean,cards)
                if clean:
                    self.assertEqual(story["status"],"directed")
                    self.assertEqual(story["anchors"]["payoff"]["at"],target)
                    self.assertEqual(order[story["slots"]["payoff"]][1:],(0,target))
                else:self.assertNotEqual(story["status"],"directed")

                if clean:
                    # Do not bypass unverified or independent coarse evidence,
                    # uncertainty near the boundary, or any other exclusion.
                    stale=dict(analysis);stale.pop("exact_only_cut_bins")
                    self.assertGreaterEqual(e.window_penalty(stale,a,b,False),1.5)
                    other=dict(analysis,scene=np.array(analysis["scene"],copy=True))
                    other["scene"][6]=1.
                    self.assertGreaterEqual(e.window_penalty(other,a,b,False),1.5)
                    uncertain=dict(analysis,cut_times=[b+.01])
                    self.assertGreaterEqual(e.window_penalty(uncertain,a,b,False),1.5)
                    interior=dict(analysis,cut_times=[1.8,2.2])
                    self.assertGreaterEqual(e.window_penalty(interior,a,b,False),1.5)
                    rejected=dict(analysis,bad_windows=[(1.4,1.8)])
                    self.assertGreaterEqual(e.window_penalty(rejected,a,b,False),4.)
                    static=dict(analysis,motion=np.zeros_like(analysis["motion"]))
                    self.assertGreaterEqual(e.window_penalty(static,a,b,False),3.)
                    wrong=dict(analysis,person_mode=True,id_ref=True,needs_id=True,
                               main=np.zeros_like(analysis["motion"]),other=np.ones_like(analysis["motion"]))
                    self.assertFalse(e.shot_is_them(wrong,a,b)[0])
                    self.assertGreaterEqual(e.window_penalty(wrong,a,b,False),5.)


class DirectedInsertBudgetTests(unittest.TestCase):
    def test_decoded_subject_filler_respects_existing_symbolic_insert_budget(self):
        """Real silent source analysis, real role assignment and decoded output.

        Explicit red-marker identity is checked from pixels, not guessed by a
        mock vision model. The checked numbered-card reply isolates selection
        from unavailable model inference; it is not an AI quality score.
        """
        import copy
        import json
        import os
        import random
        import subprocess
        import tempfile
        from pathlib import Path
        import cv2
        import editor_ai as e
        def marker(image):
            signed = image.astype(np.int16)
            delta = signed[:, :, 2] - signed[:, :, 0]
            return float((delta > 110).mean()), float((delta < -110).mean())
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.dict(os.environ, {"EDITOR_RIFE":"off", "EDITOR_SCENES":"off"}), \
             mock.patch.multiple(e, W=320, H=192, FPS=15, _ENC="libx264"), \
             mock.patch.object(e, "face_detector", return_value=None), \
             mock.patch.object(e, "person_segmenter", return_value=None), \
             mock.patch.object(e, "person_size", return_value=None), \
             mock.patch.object(e, "vision_describe", return_value=None), \
             mock.patch.object(e, "aesthetic_scores", return_value=None), \
             mock.patch.object(e, "master_audio", return_value="audio_master.m4a"):
            wd=Path(tmp); paths=[]; infos=[]; ans=[]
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
                vw.release(); paths.append(str(path))
                info=e.media_info(path); infos.append(info)
                self.assertFalse(info["has_audio"])
                an=e.analyze(path,info,None)
                # Four-per-second independent decoded marker observations,
                # actual analyzed motion/quality/cut arrays remain unchanged.
                obs=[marker(f) for f in e.ffmpeg_frames(path,320,192,fps=4)]
                self.assertGreaterEqual(len(obs),an["n"])
                self.assertTrue(all((r>.02 and b<.01) if si<3 else (b>.02 and r<.01) for r,b in obs))
                an.update(broll=(si==3),group=str(si),vis_ok=False)
                if si<3:
                    an.update(person_mode=True,id_ref=True,needs_id=True,
                              main=np.array([r>.02 for r,_ in obs[:an["n"]]],float),other=np.zeros(an["n"]))
                ans.append(an)
            self.assertGreaterEqual(sum(e.shot_is_them(ans[si],t,t+1.)[0]
                                       and e.shot_is_clean(ans[si],t,t+1.)
                                       and e.window_penalty(ans[si],t,t+1.,False)<1.5
                                       for si in range(3) for t in range(1,6)),12)
            def direct(prompt,images=None,**kwargs):
                self.assertEqual(len(images),1)
                cards=json.loads(prompt.split("Data: ",1)[1])["cards"]
                # Known red source identity and requested distinct phases.
                return dict(intent="Grounded subject-marker arc",**{
                    phase:next(c["n"] for c in cards if phase in c["fits"] and c["source"]==si)
                    for si,phase in enumerate(director.STORY_PHASES)})
            def planned(fraction):
                st=e.make_style("montage","normal",None,rng=random.Random(1))
                st.update(_srcs=paths,_story_context={"brief":"Nonlinear red subject montage with limited symbolic inserts."},
                          _category="cinematic",intent="cinematic",broll=fraction,repeat=0,cards=0,end_card=False,
                          dialogue=False,breaks=0,slowmo=False,ramps=0,flash=0,shake=0,hits=0,zoom=0,trans=0,
                          grain=0,glow=0,looks=False,contrast=1.,sat=1.,loop=False,flicker=False,fade_in=0.,
                          doodle=0,no_flash=True,no_glow=True)
                # A fixed output cut grid isolates selection; no fake visual
                # features, candidate scores or motion estimates.
                with mock.patch.dict(e.AI,{"ok":True}),mock.patch.object(e,"ai_json",side_effect=direct), \
                     mock.patch.object(e,"montage_cuts",return_value=(list(np.arange(8,dtype=float)),[.5]*8)):
                    plan,_=e.plan_montage(ans,st,7.,None,random.Random(1))
                self.assertEqual(st["_story"]["status"],"directed")
                self.assertTrue(all(r["retained"] for r in director.story_alignment(plan,st["_story"])))
                return plan,st["_story"]
            unconstrained,story=planned(.5)
            self.assertGreaterEqual(sum(ans[p["src"]]["broll"] for p in unconstrained),2)
            for requested,allowed in ((0.,0),(.1,1)):
                plan,directed=planned(requested)
                report=directed["insert_budget"]
                self.assertEqual(report["allowed"],allowed)
                self.assertEqual(report["remaining"],allowed)
                self.assertEqual(directed["anchors"],story["anchors"])
                self.assertEqual([(p["t0"],p["dur"]) for p in plan],[(p["t0"],p["dur"]) for p in unconstrained])
                for replacement in report["replaced"]:
                    p=plan[replacement["shot"]]; a=ans[p["src"]]
                    self.assertTrue(e.shot_is_them(a,p["s"],p["s"]+p["span"])[0])
                    self.assertTrue(e.shot_is_clean(a,p["s"],p["s"]+p["span"]))
                    self.assertLess(e.window_penalty(a,p["s"],p["s"]+p["span"],False),1.5)
                    self.assertFalse(any(q is not p and q["src"]==p["src"] and q["s"]<p["s"]+p["span"]
                                         and q["s"]+q["span"]>p["s"] for q in plan))
                e.enforce_identity(plan,ans)
                e.review_edit(plan,ans,paths,None,None)
                e.validate_confirmed_plan(plan,ans)
                # Neutral rendering exposes actual shot identity instead of
                # color-grading or effects altering the synthetic labels.
                for p in plan:
                    p.update(zoom="static",base=1.,zi=0.,no_track=True,hits=[],flash=False,rgb=False,
                             tin=None,tout=None,look="film")
                if not (wd/"audio_master.m4a").exists():
                    subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","lavfi","-i",
                                    "anullsrc=r=48000:cl=stereo","-t","7","-c:a","aac",str(wd/"audio_master.m4a")],check=True)
                style=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,
                           vignette=False,sharpen=0.)
                out=wd/f"allowed-{allowed}.mp4"
                e.render(plan,paths,infos,wd,"silent.wav",None,out,style,"crop",None,None)
                cap=cv2.VideoCapture(str(out)); decoded=[]
                try:
                    self.assertEqual(round(cap.get(cv2.CAP_PROP_FRAME_COUNT)),105)
                    for p in plan:
                        cap.set(cv2.CAP_PROP_POS_FRAMES,round((p["t0"]+p["dur"]/2)*15))
                        ok,img=cap.read();self.assertTrue(ok)
                        r,b=marker(img);self.assertGreater(max(r,b),.02)
                        decoded.append(b>r)
                finally:cap.release()
                self.assertEqual(decoded,[bool(ans[p["src"]]["broll"]) for p in plan])
                self.assertEqual(sum(decoded),allowed)
                self.assertTrue(all(r["retained"] for r in director.story_alignment(plan,directed,rendered=True)))
                self.assertEqual(e.qc_render(out,plan,[],7.)["notes"],[])
            # With no independently confirmed or clean unused subject window,
            # retain the explicitly labelled insert and report the shortage.
            for blocked in (False,True):
                negative=copy.deepcopy(ans); plan=copy.deepcopy(unconstrained)
                for a in negative[:3]:
                    if blocked:a["bad_windows"]=[(0.,a["dur"])]
                    else:a["needs_id"]=False
                old=copy.deepcopy(plan)
                report=e.limit_directed_inserts(plan,negative,0)
                self.assertEqual(plan,old)
                self.assertEqual(report["replaced"],[])
                self.assertEqual(report["remaining"],report["before"])
            self.assertEqual(len(ans),4)  # no source is discarded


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


class ExactGroundedAssignmentTests(unittest.TestCase):
    """Eligible grounded anchors are constraints, not large score bonuses."""
    def test_short_actual_quiet_hook_and_distinct_alternate_arc_both_retained(self):
        import json
        import os
        import random
        import subprocess
        import tempfile
        from pathlib import Path
        import cv2
        import editor_ai as e
        from studio import competition
        from scipy.optimize import linear_sum_assignment
        def decode(path):
            c=cv2.VideoCapture(str(path));result=[]
            try:
                while True:
                    ok,frame=c.read()
                    if not ok:break
                    result.append(frame)
            finally:c.release()
            return result
        def signature(image):
            g=cv2.cvtColor(cv2.resize(image,(160,96),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
            v=g.astype(np.float32).reshape(-1);v-=v.mean()
            return v/(np.linalg.norm(v)+1e-8)
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.dict(os.environ,{"EDITOR_SCENES":"off","EDITOR_RIFE":"off"}), \
             mock.patch.multiple(e,W=320,H=192,FPS=15,_ENC="libx264"), \
             mock.patch.object(e,"face_detector",return_value=None), \
             mock.patch.object(e,"person_segmenter",return_value=None), \
             mock.patch.object(e,"person_size",return_value=None), \
             mock.patch.object(e,"vision_describe",return_value=None), \
             mock.patch.object(e,"aesthetic_scores",return_value=None), \
             mock.patch.object(e,"master_audio",return_value="audio_master.m4a"):
            wd=Path(tmp);path=wd/"quiet-source.mp4"
            v=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"mp4v"),15,(320,192))
            self.assertTrue(v.isOpened())
            rng=np.random.default_rng(10)
            gray=cv2.resize(rng.integers(30,145,(48,80),dtype=np.uint8),(320,192))
            base=cv2.cvtColor(gray,cv2.COLOR_GRAY2BGR)
            for j in range(120):
                frame=base.copy();x=55+int(35*np.sin(j*.14))
                cv2.rectangle(frame,(x,30),(x+50,70),(18,25,240),-1)
                x2=125+int(65*np.sin(j*.10))
                cv2.circle(frame,(x2,125),18,(225,210,180),-1)
                v.write(frame)
            v.release();source=str(path);info=e.media_info(path)
            self.assertFalse(info["has_audio"])
            an=e.analyze(path,info,None)
            cands=e.collect_cands([an],1.,random.Random(1))
            # This low-bandwidth but eligible control actually has all
            # negative candidate scores; the previous finite 10000 constraint
            # could be cheaper than preserving the model's grounded event.
            self.assertGreaterEqual(len(cands),5)
            self.assertLess(max(c["v"] for c in cands),0.)
            reference=np.array([signature(f) for f in decode(path)])
            self.assertEqual(len(reference),120)
            def ask(variant):
                def direct(prompt,images=None,**kwargs):
                    self.assertEqual(len(images),1)
                    cards=json.loads(prompt.split("Data: ",1)[1])["cards"]
                    self.assertGreaterEqual(len(cards),4)
                    chronological=sorted(cards,key=lambda x:x["at"])
                    self.assertLess(chronological[0]["motion"],min(c["motion"] for c in chronological[1:]))
                    chosen=chronological[:3] if variant==0 else (chronological[-3:] if variant==1 else
                              [chronological[-1],chronological[0],chronological[1]])
                    for c in chosen:
                        at=c["at"];a=at-.5;b=at+.5
                        self.assertTrue(e.shot_is_them(an,a,b)[0])
                        self.assertTrue(e.shot_is_clean(an,a,b))
                        self.assertLess(e.window_penalty(an,a,b,False),1.5)
                        fr=e.grab_frame(source,at);self.assertIsNotNone(fr)
                        self.assertGreater(float(((fr[:,:,2].astype(float)-fr[:,:,0])>110).mean()),.015)
                    return dict(intent="Distinct observed visual arc",**{
                        phase:c["n"] for phase,c in zip(director.STORY_PHASES,chosen)})
                return direct
            flashback="Open on the ending, then flash back to the beginning and return to the middle reveal."
            def style(brief="Short grounded visual arc; keep the observed opening."):
                st=e.make_style("montage","normal",None,rng=random.Random(1))
                st.update(_srcs=[source],_story_context={"brief":brief},
                          _category="cinematic",intent="cinematic",repeat=0,cards=0,end_card=False,dialogue=False,
                          breaks=0,slowmo=False,ramps=0,flash=0,shake=0,hits=0,zoom=0,trans=0,grain=0,glow=0,
                          looks=False,contrast=1.,sat=1.,loop=False,flicker=False,fade_in=0.,doodle=0,no_flash=True,no_glow=True)
                return st
            subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","lavfi","-i","anullsrc=r=48000:cl=stereo",
                            "-t","3","-c:a","aac",str(wd/"audio_master.m4a")],check=True)
            alternatives=[]
            for variant in (0,1,2):
                st=style(flashback) if variant==2 else style()
                with mock.patch.dict(e.AI,{"ok":True}),mock.patch.object(e,"ai_json",side_effect=ask(variant)), \
                     mock.patch.object(e,"montage_cuts",return_value=(list(np.arange(4,dtype=float)),[.5]*4)):
                    plan,_=e.plan_montage([an],st,3.,None,random.Random(1))
                story=st["_story"];self.assertEqual(story["status"],"directed")
                e.enforce_identity(plan,[an]);e.review_edit(plan,[an],[source],None,None)
                self.assertEqual(len(plan),3)
                self.assertTrue(all(r["retained"] for r in director.story_alignment(plan,story)))
                for p in plan:
                    p.update(zoom="static",base=1.,zi=0.,no_track=True,hits=[],flash=False,rgb=False,
                             tin=None,tout=None,look="film")
                out=wd/f"arc-{variant}.mp4"
                neutral=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,vignette=False,sharpen=0.)
                e.render(plan,[source],[info],wd,"silent.wav",None,out,neutral,"crop",None,None)
                pics=decode(out);self.assertEqual(len(pics),45)
                similarities=np.array([signature(f) for f in pics])@reference.T
                self.assertGreater(float(similarities.max(1).min()),.90)
                matched=similarities.argmax(1)
                aligned=director.story_alignment(plan,story,rendered=True)
                self.assertTrue(all(r["retained"] for r in aligned))
                if variant==2:
                    self.assertEqual(story["source_order"],"explicit nonlinear presentation")
                    self.assertFalse(director.explicit_chronology(flashback))
                    times=[story["anchors"][phase]["at"] for phase in director.STORY_PHASES]
                    self.assertGreater(times[0],times[2]);self.assertGreater(times[2],times[1])
                    actual_times=[int(matched[r["output_frame"]]) for r in aligned]
                    self.assertGreater(actual_times[0],actual_times[2]);self.assertGreater(actual_times[2],actual_times[1])
                    self.assertEqual([r["output_frame"] for r in aligned],sorted(r["output_frame"] for r in aligned))
                    print("NONLINEAR DECODED CONTROL "+json.dumps(dict(anchor_times=times,
                              observed_source_frames=actual_times,output_frames=[r["output_frame"] for r in aligned])))
                for r in aligned:
                    expected=story["anchors"][r["phase"]]["at"]
                    self.assertLessEqual(abs(int(matched[r["output_frame"]])-round(expected*15)),1)
                qc=e.qc_render(out,plan,[],3.)
                self.assertEqual(qc["notes"],[])
                m=competition.inspect_render(dict(path=str(out),fps=15,duration=3.,timeline=plan,qc=qc,
                                                 intentional_silence=True,story_alignment=aligned))
                self.assertEqual(m["story_lost"],0)
                alternatives.append((story["anchors"],tuple(matched)))
            self.assertNotEqual(alternatives[0][0],alternatives[1][0])
            self.assertNotEqual(alternatives[0][1][:15],alternatives[1][1][:15])
            # Exact same real card choices, but without an explicit request
            # to reorder, cannot override increasing source-time validation.
            for brief in ("Short grounded visual arc", "Preserve natural chronology", "Do not use a flashback"):
                st=style(brief)
                with mock.patch.dict(e.AI,{"ok":True}),mock.patch.object(e,"ai_json",side_effect=ask(2)), \
                     mock.patch.object(e,"montage_cuts",return_value=(list(np.arange(4,dtype=float)),[.5]*4)):
                    e.plan_montage([an],st,3.,None,random.Random(1))
                self.assertNotEqual(st["_story"]["status"],"directed")

            # Separate deterministic solver stress: actual source candidates,
            # but a synthetic duplicate signal to exercise *each* re-solve,
            # not evidence that a vision model or the pictures are duplicates.
            names=("text","screen","performance","action","gym","car","shout","low_angle","closeup","portrait",
                   "laugh","stare","crowd","walking","wide","aerial","jewelry","car_detail","silhouette")
            def synthetic_duplicate(frames):
                return np.tile(np.array([[1.,0.]]),(len(frames),1)),[{k:0. for k in names} for _ in frames]
            story={}
            with mock.patch.object(e,"source_capacity",return_value=1), \
                 mock.patch.object(e,"vision_describe",side_effect=synthetic_duplicate), \
                 mock.patch("scipy.optimize.linear_sum_assignment",wraps=linear_sum_assignment) as solve:
                order=e.plan_by_roles([an],cands,list(range(6)),[1.]*5,None,5.,"hype",None,1.,[],random.Random(1),
                                      [source],story=story,story_context={"brief":"Grounded arc"},ask_story=ask(0))
            self.assertEqual(story["status"],"directed")
            self.assertGreaterEqual(solve.call_count,4)  # initial + two capacity + duplicate pass
            for call in solve.call_args_list:
                self.assertEqual(call.args[0].shape[0],2)  # only unreserved slots are solved
            for phase,slot in story["slots"].items():
                self.assertEqual(order[slot][1:],(story["anchors"][phase]["source"],story["anchors"][phase]["at"]))


class ChronologicalCoverageTests(unittest.TestCase):
    BRIEF = "A moving silent short that follows a couple from early pregnancy through the growing belly to the two parents holding their newborn baby. Build anticipation, deliver the clearly visible baby reveal as the conclusion, preserve natural chronology and do not generate audio."

    def test_actual_failed_hosted_sheet_does_not_authorize_repeated_source_arc(self):
        # Recorded measured card IDs, source timestamps and phase eligibility from
        # run 51739350917/job 159946375331, candidate 2. Source IDs have no
        # semantic order. Only the original model response is actual; the other
        # choices below are hypothetical protocol controls, not AI perception.
        cards = [dict(n=n,source=si,at=at,fits=fits) for n,si,at,fits in (
            (1,1,4.125,list(director.STORY_PHASES)),(2,0,.875,list(director.STORY_PHASES)),
            (3,1,1.125,list(director.STORY_PHASES)),(4,1,9.375,list(director.STORY_PHASES)),
            (5,2,.375,["payoff","resolution"]),(6,0,8.625,["resolution"]))]
        repeated=dict(hook=1,payoff=2,resolution=6,intent="A quiet, intimate journey begins with a couple’s hesitant anticipation, peaks in the pregnant belly’s gentle swell, and resolves with the tender, silent embrace of their newborn.")
        coverage=director.chronological_coverage(cards,3,director.explicit_chronology(self.BRIEF))
        self.assertIsNotNone(coverage)
        self.assertIsNotNone(director.story_cards_reply(repeated,cards))
        self.assertIsNone(director.story_cards_reply(repeated,cards,coverage))
        alternate=dict(repeated,payoff=5)
        result=director.story_cards_reply(alternate,cards,coverage)
        self.assertEqual(tuple(result["anchors"][k]["source"] for k in director.STORY_PHASES),(1,2,0))
        # A distinct but different order also passes structural constraints;
        # they do not prove which sequence is actually a good story.
        different=dict(repeated,hook=2,payoff=1,resolution=5)
        self.assertIsNotNone(director.story_cards_reply(different,cards,coverage))
        for mapping in ((2,0,1),(1,2,0)):
            shuffled=[dict(c,source=mapping[c["source"]]) for c in cards]
            cov=director.chronological_coverage(shuffled,3,True)
            self.assertIsNotNone(director.story_cards_reply(alternate,shuffled,cov))
        abandon=dict(hook=0,payoff=0,resolution=0,intent="insufficient visual evidence")
        self.assertTrue(director.story_response_valid(abandon,cards,coverage))
        self.assertIsNone(director.story_cards_reply(abandon,cards,coverage))
        self.assertFalse(director.story_response_valid(abandon,cards))
        for bad in (dict(abandon,payoff=5),dict(abandon,hook=False),dict(abandon,intent="Order guessed"),
                    dict(alternate,resolution=99),repeated):
            self.assertFalse(director.story_response_valid(bad,cards,coverage),bad)
        schema=director.story_schema(cards,coverage)["properties"]
        self.assertEqual(schema["hook"]["enum"],[0,1,2,3,4])
        self.assertNotIn(5,schema["hook"]["enum"])
        self.assertIn(0,schema["resolution"]["enum"])
        self.assertIsNone(director.chronological_coverage(cards,3,director.explicit_chronology("Use a flashback montage")))
        self.assertIsNone(director.chronological_coverage(cards,1,True))
        self.assertIsNone(director.chronological_coverage(cards,4,True))
        self.assertIsNone(director.chronological_coverage([c for c in cards if c["source"]!=2],3,True))
        # If both other sources can only perform the same phase, no triple is feasible.
        incompatible=[dict(c,fits=["hook"] if c["source"]!=0 else c["fits"]) for c in cards]
        self.assertIsNone(director.chronological_coverage(incompatible,3,True))

    def test_decoded_three_source_control_rejects_repeated_model_choice_only_when_opted_in(self):
        """Real silent source analysis/contact sheets; choices are deterministic pixel-marker controls."""
        import json
        import os
        import random
        import tempfile
        from pathlib import Path
        import cv2
        import editor_ai as e
        with tempfile.TemporaryDirectory() as temp, \
             mock.patch.dict(os.environ,{"EDITOR_SCENES":"off","EDITOR_RIFE":"off"}), \
             mock.patch.object(e,"face_detector",return_value=None), \
             mock.patch.object(e,"person_segmenter",return_value=None), \
             mock.patch.object(e,"person_size",return_value=None), \
             mock.patch.object(e,"vision_describe",return_value=None), \
             mock.patch.object(e,"aesthetic_scores",return_value=None):
            rng=np.random.default_rng(10)
            gray=cv2.resize(rng.integers(30,145,(48,80),dtype=np.uint8),(320,192))
            base=cv2.cvtColor(gray,cv2.COLOR_GRAY2BGR)
            paths=[];analyses=[]
            # Physical stage markers: red opening, green middle, blue ending,
            # independent of caller order. Every source contains moving texture.
            colors=((240,25,18),(18,25,240),(18,240,25))
            for i,color in enumerate(colors):
                path=Path(temp)/f"source-{i}.mp4"
                v=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*"mp4v"),15,(320,192))
                self.assertTrue(v.isOpened())
                for j in range(120):
                    frame=base.copy();x=55+int(35*np.sin(j*.14))
                    cv2.rectangle(frame,(x,30),(x+50,70),color,-1)
                    x2=125+int(65*np.sin(j*.10))
                    cv2.circle(frame,(x2,125),18,(225,210,180),-1)
                    v.write(frame)
                v.release();paths.append(str(path))
                info=e.media_info(path);self.assertFalse(info["has_audio"])
                analyses.append(e.analyze(path,info,None))
            cands=e.collect_cands(analyses,1.,random.Random(1))
            self.assertEqual({c["si"] for c in cands},set(range(3)))
            for brief,variant in (("Preserve natural chronology", "repeated"),
                                  ("Preserve natural chronology", "abstain"),
                                  ("Preserve natural chronology", "distinct"),
                                  ("A non-linear montage with flashbacks", "repeated")):
                observed={};story={}
                def ask(prompt,images):
                    self.assertEqual(len(images),1)
                    data=json.loads(prompt.split("Data: ",1)[1]);cards=data["cards"]
                    observed.update(data)
                    by_color={i:[] for i in range(3)}
                    for c in cards:
                        frame=e.grab_frame(paths[c["source"]],c["at"])
                        self.assertIsNotNone(frame)
                        pix=frame.astype(np.float32)
                        # Read the actual dominant saturated marker; source names
                        # and order cannot tell this control which stage it shows.
                        dominance=np.array([np.mean((pix[:,:,i]-pix[:,:,[j for j in range(3) if j!=i]].max(2))>100)
                                            for i in range(3)])
                        channel=int(dominance.argmax())
                        self.assertGreater(float(dominance[channel]),.015)
                        by_color[channel].append(c)
                    self.assertTrue(all(by_color.values()),cards)
                    if variant=="abstain":return dict(hook=0,payoff=0,resolution=0,intent="insufficient visual evidence")
                    if variant=="distinct":
                        chosen=[next(c for c in by_color[channel] if phase in c["fits"])
                                for channel,phase in zip((2,1,0),director.STORY_PHASES)]
                    else:
                        # Valid repeated-source local times but unsupported as
                        # a three-source chronology. General montage allows it.
                        chosen=next(( [h,p,r] for h in cards for p in cards for r in cards
                                     if h["source"]!=p["source"]==r["source"] and p["at"]<r["at"]
                                     and all(phase in c["fits"] for phase,c in zip(director.STORY_PHASES,(h,p,r)))),None)
                        self.assertIsNotNone(chosen,cards)
                    reply=dict(intent="Observed moving markers",**{k:c["n"] for k,c in zip(director.STORY_PHASES,chosen)})
                    observed["reply"]=reply
                    return reply
                order=e.plan_by_roles(analyses,cands,[0.,1.,2.,3.],[1.]*3,None,3.,"hype",None,1.,[],
                                      random.Random(1),paths,story=story,story_context={"brief":brief},ask_story=ask)
                self.assertIsNotNone(order)
                explicit=director.explicit_chronology(brief)
                self.assertEqual("chronological_coverage" in observed,explicit)
                if variant!="abstain": self.assertIn("reply",observed)
                if variant in ("repeated","abstain") and explicit:
                    self.assertNotEqual(story["status"],"directed")
                    self.assertNotIn("anchors",story)
                else:
                    self.assertEqual(story["status"],"directed")
                    for phase,slot in story["slots"].items():
                        self.assertEqual(order[slot][1:],(story["anchors"][phase]["source"],story["anchors"][phase]["at"]))
                    if variant=="distinct":
                        self.assertEqual([story["anchors"][k]["source"] for k in director.STORY_PHASES],[1,2,0])
                    else:
                        self.assertEqual(story["anchors"]["payoff"]["source"],story["anchors"]["resolution"]["source"])


class RelativeDarkPictureEvidenceTests(unittest.TestCase):
    @staticmethod
    def make_source(path,kind):
        import cv2
        import subprocess
        import editor_ai as e
        w,h=1280,720
        rng=np.random.default_rng(42);texture=rng.integers(-23,24,size=(h,w),dtype=np.int16)
        y,x=np.mgrid[:h,:w]
        bright=np.clip(145+32*np.sin(x/16)+27*np.sin(y/13)+texture,70,220).astype(np.uint8)
        dark=np.clip(28+5*np.sin(x/12)+5*np.sin(y/9)+texture*.2,13,44).astype(np.uint8)
        marker=np.clip(125+25*np.sin(x/9)+20*np.sin(y/13)+texture*.65,75,175).astype(np.uint8)
        cmd=[e.FFMPEG,'-v','error','-nostdin','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{w}x{h}',
             '-r','30','-i','-','-an','-c:v','libx264','-preset','ultrafast','-crf','17','-pix_fmt','yuv420p',str(path)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
            try:
                for j in range(360):
                    if j<240:a=np.roll(bright,j*4,axis=1)
                    elif kind=='black':a=np.zeros_like(dark)
                    elif kind=='title':
                        a=np.full((h,w),25,np.uint8);xx=75+(j-240)%60
                        for k in range(3):
                            cv2.putText(a,'TITLE ONLY',(xx,175+170*k),cv2.FONT_HERSHEY_SIMPLEX,3.8,170,22,cv2.LINE_AA)
                    else:
                        a=np.roll(dark,j*3,axis=1).copy();xx=140+(j-240)*5;yy=230
                        region=np.roll(marker,j*3,axis=1)[yy:yy+250,xx:xx+400]
                        a[yy:yy+250,xx:xx+400]=region if kind=='visible' else (region*.25).astype(np.uint8)
                    proc.stdin.write(cv2.cvtColor(a,cv2.COLOR_GRAY2BGR).tobytes())
            finally:proc.stdin.close()
            if proc.wait()!=0:raise AssertionError('Silent visual control encode failed')

    def test_decoded_dark_reveal_is_eligible_but_title_only_dim_and_black_remain_excluded(self):
        import json
        import os
        import random
        import tempfile
        from pathlib import Path
        import cv2
        import editor_ai as e
        a,b,at=9.125,10.125,9.625
        i0,i1=int(a/e.STEP),int(math.ceil(b/e.STEP))
        sl=slice(i0,i1)
        with tempfile.TemporaryDirectory() as temp, \
             mock.patch.object(e,'face_detector',return_value=None), \
             mock.patch.object(e,'person_segmenter',return_value=None), \
             mock.patch.object(e,'person_size',return_value=None), \
             mock.patch.dict(os.environ,{'EDITOR_SCENES':'off'}):
            root=Path(temp)
            for kind in ('visible','title','dim','black'):
                path=root/f'{kind}.mp4';self.make_source(path,kind)
                info=e.media_info(path);self.assertFalse(info['has_audio'])
                an=e.analyze(path,info,None)
                # Independently decode and measure the actual picture, not
                # fabricated quality or identity fields.
                frame=e.grab_frame(path,at,w=640);self.assertIsNotNone(frame)
                g=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY).astype(np.float32)
                b1=cv2.GaussianBlur(g,(0,0),1.);b3=cv2.GaussianBlur(g,(0,0),3.)
                interior=cv2.erode(((g>=16.) & (g<=80.)).astype(np.uint8),np.ones((7,7),np.uint8))>0
                dark_texture=float((interior & (np.abs(g-b1)>.5) & (np.abs(b1-b3)>.5)).mean())
                self.assertEqual(len(an['cut_times']),1)
                self.assertTrue(e.shot_is_clean(an,a,b))
                self.assertLess(float(an['lum'][sl].mean()),.35*float(np.median(an['lum'])))
                measured=e.collect_cands([an],1.,random.Random(1),False)
                matches=[c for c in measured if c['t']==at]
                if kind=='visible':
                    self.assertGreater(float(g.mean()),24.)
                    self.assertGreater(float(np.percentile(g,95)),108.)
                    self.assertGreater(dark_texture,.12)
                    self.assertTrue(np.all(an['relative_dark_picture_support'][sl]))
                    self.assertGreater(float(min(an['qbin'][sl])),.85)
                    self.assertGreater(float(min(an['detail'][sl])),an['detail_lo'])
                    self.assertGreater(an['dead_from'],b)
                    self.assertEqual(e.window_penalty(an,a,b,False),0.)
                    self.assertEqual(len(matches),1)
                    # No data padding, unknown or incomplete prior analysis,
                    # repair exclusions, wrong identity, or explicitly bad
                    # observed frames can inherit the exception.
                    old=dict(an);old.pop('relative_dark_picture_support')
                    self.assertEqual(e.window_penalty(old,a,b,False),3.)
                    partial=dict(an,relative_dark_picture_support=an['relative_dark_picture_support'][:i1-1])
                    self.assertEqual(e.window_penalty(partial,a,b,False),3.)
                    proof=an['relative_dark_picture_support'].copy();proof[i0+1]=False
                    self.assertEqual(e.window_penalty(dict(an,relative_dark_picture_support=proof),a,b,False),3.)
                    bad=dict(an,bad_windows=[(a,b)])
                    self.assertGreaterEqual(e.window_penalty(bad,a,b,False),4.)
                    model_bad=dict(an,ai_bad=np.ones_like(an['motion']))
                    self.assertGreaterEqual(e.window_penalty(model_bad,a,b,False),3.)
                    self.assertGreaterEqual(e.window_penalty(dict(an,card=np.ones_like(an['motion'])),a,b,False),3.)
                    self.assertGreaterEqual(e.window_penalty(dict(an,motion=np.zeros_like(an['motion'])),a,b,False),3.)
                    # Even a stale optimistic proof cannot excuse absolute
                    # black or an actual low-luma gap. These are isolated
                    # numeric guard controls; the black source below is real.
                    absolute=an['lum'].copy();absolute[i0:i1]=0.
                    self.assertGreaterEqual(e.window_penalty(dict(an,lum=absolute),a,b,False),3.)
                    gap=an['lum'].copy();gap[i0:i0+2]=0.
                    self.assertGreaterEqual(e.window_penalty(dict(an,lum=gap),a,b,False),3.)
                    wrong=dict(an,person_mode=True,id_ref=True,needs_id=True,
                               main=np.zeros_like(an['motion']),other=np.ones_like(an['motion']))
                    self.assertFalse(e.shot_is_them(wrong,a,b)[0])
                    self.assertGreaterEqual(e.window_penalty(wrong,a,b,False),5.)
                    # Demonstrate the recovered actual candidate reaches a
                    # real director sheet/assignment. The deterministic mock
                    # reads the actual source frame, not a fictional AI claim.
                    cands=[c for c in measured if c['t'] in (1.625,3.625,5.625,at)]
                    self.assertEqual(len(cands),4)
                    story={};cards=[]
                    def ask(prompt,images):
                        self.assertEqual(len(images),1)
                        cards.extend(json.loads(prompt.split('Data: ',1)[1])['cards'])
                        by_time={c['at']:c['n'] for c in cards}
                        if not all(t in by_time for t in (1.625,3.625,at)):return None
                        decoded=e.grab_frame(path,at,w=640)
                        self.assertGreater(float(np.percentile(decoded,95)),108.)
                        return dict(hook=by_time[1.625],payoff=by_time[3.625],resolution=by_time[at],
                                    intent='Retain the dark textured visual reveal.')
                    with mock.patch.object(e,'vision_describe',return_value=None), \
                         mock.patch.object(e,'aesthetic_scores',return_value=None):
                        order=e.plan_by_roles([an],cands,[0.,1.,2.,3.],[1.]*3,None,3.,'hype',None,1.,[],
                                              random.Random(1),[str(path)],story=story,
                                              story_context={'brief':'Preserve the visible reveal'},ask_story=ask)
                    self.assertTrue(any(c['at']==at for c in cards))
                    self.assertEqual(story['status'],'directed')
                    self.assertEqual(order[story['slots']['resolution']][1:],(0,at))
                else:
                    self.assertFalse(np.any(an['relative_dark_picture_support'][sl]))
                    self.assertGreaterEqual(e.window_penalty(an,a,b,False),3.)
                    self.assertEqual(matches,[])
                    if kind=='title':
                        # This appeared sharp and adequately exposed from
                        # mean/p95 alone. Bright text moves over flat darkness;
                        # it must not pass the exception without dark texture.
                        self.assertGreater(float(g.mean()),24.)
                        self.assertGreater(float(np.percentile(g,95)),108.)
                        self.assertGreater(float(min(an['qbin'][sl])),.85)
                        self.assertLess(dark_texture,.01)
                    elif kind=='dim':
                        self.assertLess(float(np.percentile(g,95)),50.)
                    else:
                        self.assertLess(float(g.mean()),1.)
                        self.assertLessEqual(an['dead_from'],8.01)


class IndependentThumbnailIdentityTests(unittest.TestCase):
    """Numerical face-fingerprint controls, not recognition of any real person."""
    def test_only_independent_thumbnail_packets_may_establish_unambiguous_reference(self):
        import tempfile
        from pathlib import Path
        import cv2
        import requests
        import editor_ai as e
        a,b=np.eye(2,128,dtype=np.float32)
        def evaluate(packets,owner=False,bound=True):
            with tempfile.TemporaryDirectory() as temp:
                root=Path(temp)
                photos={f'video{i:06d}':np.full((12,12,3),v,np.uint8) for i,(v,_) in enumerate(packets)}
                vectors={v:vec for v,vec in packets}
                if owner:
                    d=root/e._norm('Same Name');d.mkdir()
                    np.save(d/'face_0.npy',b)
                    cv2.imwrite(str(d/'face_0.jpg'),np.full((12,12,3),99,np.uint8))
                def image(url): return photos[url.split('/')[-2]].copy()
                def fingerprint(img,_=1):return vectors[int(img[0,0,0])] if img is not None else []
                meta={p:{'vid':p,'official':True} for p in photos}
                with mock.patch.object(e,'FACES_DIR',root), \
                     mock.patch.object(e,'face_recognizer',return_value=None), \
                     mock.patch('requests.get',side_effect=requests.RequestException('offline control')), \
                     mock.patch.object(e,'_get_image',side_effect=image), \
                     mock.patch.object(e,'face_embeds',side_effect=fingerprint):
                    bindings=[dict(video_id=p,subject='Same Name',provenance='reviewed source binding',
                                   pixels=e._observation_pixels(img)) for p,img in photos.items()] if bound else []
                    return e.reference_identity('Same Name',meta,trusted_thumbnail_bindings=bindings)
        # Prior implementation incorrectly called all three ambiguous or
        # non-independent cases verified, choosing vector A arbitrarily.
        self.assertIsNone(evaluate([(10,[a,a]),(20,[a])]))
        self.assertIsNone(evaluate([(10,[a]),(10,[a]),(10,[a])]))
        self.assertIsNone(evaluate([(10,[a,b]),(20,[a,b]),(30,[a,b])]))
        self.assertIsNone(evaluate([(10,[a,b]),(20,[a,b]),(30,[a,b]),(40,[a])]))
        self.assertIsNone(evaluate([(10,[a]),(20,[a]),(30,[a])],bound=False))
        valid=evaluate([(10,[a]),(20,[a]),(30,[a])])
        self.assertEqual(valid['n'],3)
        self.assertEqual(valid['sources'],['verified reference thumbnail'])
        self.assertFalse(valid['entity_bound'])  # repeat face cluster does not prove a name
        self.assertEqual(len(valid['gallery']),3)
        np.testing.assert_allclose(valid['emb'],a)
        # One rival face seen once is not another supported reference. An
        # exact repeated thumbnail contributes no additional evidence.
        valid=evaluate([(10,[a,b]),(20,[a]),(30,[a]),(10,[a,b])])
        self.assertEqual(valid['n'],3)
        np.testing.assert_allclose(valid['emb'],a)
        # Existing trusted owner photograph precedence remains untouched even
        # if a different recurring thumbnail face is more frequent.
        trusted=evaluate([(10,[a]),(20,[a]),(30,[a])],owner=True)
        self.assertEqual(trusted['sources'],['your photo'])
        self.assertTrue(trusted['entity_bound'])
        np.testing.assert_allclose(trusted['emb'],b)

    def test_uncertain_reference_does_not_discard_or_authenticate_unknown_windows(self):
        import editor_ai as e
        # With no established identity the official-only route abstains and
        # the caller's existing unverified mode remains available for review.
        # It must not turn unknown observations into a verified shot.
        an=dict(person_mode=True,needs_id=False,own_footage=False,dur=2.)
        self.assertEqual(e.shot_is_them(an,0.,1.),(True,1.))
        self.assertNotIn('id_ref',an)
        self.assertEqual(e.shot_is_them(dict(an,needs_id=True),0.,1.),(False,0.))
        # An actually established independent reference still invokes the
        # strict per-window gate, with no checked face remaining unconfirmed.
        confirmed=dict(an,needs_id=True,id_ref=True,main=np.array([1]*4+[0]*4))
        self.assertEqual(e.shot_is_them(confirmed,0.,1.),(True,1.))
        self.assertEqual(e.shot_is_them(confirmed,1.,2.),(False,0.))

        # Exercise the actual production admission path with numeric source
        # analysis controls. A reference abstention must not cause the group
        # model's uncertain advisory to erase a potentially useful source or
        # turn either one into an identity-confirmed clip.
        from pathlib import Path
        import tempfile
        class Reached(Exception): pass
        def review(_title,analyses,_topic):
            self.assertEqual([x['source_index'] for x in analyses],[0,1])
            self.assertTrue(all(x['person_mode'] and not x['needs_id'] and 'id_ref' not in x for x in analyses))
            raise Reached
        progress=[]
        def log(message,*_a,**_k):
            if message:progress.append(message)
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);paths=[root/'candidate-a.mp4',root/'candidate-b.mp4']
            for i,path in enumerate(paths):path.write_bytes(bytes([i]))
            def analyze(*_):return dict(dur=4.,n=16,qclip=.9,qbin=np.ones(16),words=[],sents=[],lang=None,
                                        embs=[],motion=np.ones(16))
            with mock.patch.object(e,'media_info',return_value=dict(has_video=True,duration=4,has_audio=False)), \
                 mock.patch.object(e,'analyze',side_effect=analyze), \
                 mock.patch.object(e,'wikidata_is_human',return_value=True), \
                 mock.patch.object(e,'reference_identity',return_value=None), \
                 mock.patch.object(e,'ai_ready',return_value=True), \
                 mock.patch.object(e,'release_whisper'), \
                 mock.patch.object(e,'check_same_subject',return_value=[1]), \
                 mock.patch.object(e,'find_main_person',side_effect=AssertionError('no trusted identity')), \
                 mock.patch.object(e,'ai_label_footage'), \
                 mock.patch.object(e,'local_brief',side_effect=review), \
                 mock.patch.dict(e.AI,{'ok':True}),mock.patch.object(e,'AI_MODE','auto'):
                with self.assertRaises(Reached):
                    e.render_candidate(paths,dict(name='Same Name',ai=True),log,root/'out')
            self.assertTrue(any('could not verify the identity' in line for line in progress))


class ExplicitNonlinearBriefTests(unittest.TestCase):
    def test_only_positive_explicit_reordering_relaxes_same_source_order(self):
        for brief in ('Open on the ending, then flash back to the beginning.', 'Use a flashback montage.',
                      'Make a nonlinear story.', 'A non-linear montage with flashbacks.',
                      'Edit in reverse chronological order.', 'Use reverse chronology.', 'Include a flash-forward.'):
            self.assertTrue(director.explicit_nonlinear(brief),brief)
            self.assertFalse(director.explicit_chronology(brief),brief)
        for brief in ('An emotional story', 'Show the clip where a character experiences a flashback.',
                      'No flashbacks', 'Avoid a flashback', 'Do not use a flashback', 'Don’t use a flashback.',
                      'Preserve natural chronology and use a flashback.', 'Preserve natural chronology.',
                      'The subject is a nonlinear movie.', 'Play the video backward.'):
            self.assertFalse(director.explicit_nonlinear(brief),brief)
        cards=[dict(n=i+1,source=0,at=float(i+1),fits=list(director.STORY_PHASES)) for i in range(3)]
        reversed_reply=dict(hook=3,payoff=1,resolution=2,intent='Reveal from the ending, then look back.')
        self.assertIsNone(director.story_cards_reply(reversed_reply,cards))
        self.assertIsNotNone(director.story_cards_reply(reversed_reply,cards,nonlinear=True))
        self.assertFalse(director.story_response_valid(reversed_reply,cards))
        self.assertTrue(director.story_response_valid(reversed_reply,cards,nonlinear=True))
        for bad in (dict(reversed_reply,payoff=3),dict(reversed_reply,payoff=99),dict(reversed_reply,hook=True)):
            self.assertIsNone(director.story_cards_reply(bad,cards,nonlinear=True))
        duplicate=[dict(c,at=1.) for c in cards]
        self.assertIsNone(director.story_cards_reply(reversed_reply,duplicate,nonlinear=True))
        ineligible=[dict(c) for c in cards];ineligible[2]['fits']=['resolution']
        self.assertIsNone(director.story_cards_reply(reversed_reply,ineligible,nonlinear=True))
        ask=mock.Mock(return_value=reversed_reply)
        self.assertIsNotNone(director.story_treatment(cards,{},dict(brief='Use a flashback montage.'),ask,'image'))
        self.assertIn('nonlinear_source_order',ask.call_args.args[0])
        self.assertNotIn('their times must strictly increase',ask.call_args.args[0])
        self.assertIsNone(director.story_treatment(cards,{},dict(brief='Do not use a flashback.'),ask,'image'))
        self.assertIn('their times must strictly increase',ask.call_args.args[0])


class TimedGroundedChronologyTests(unittest.TestCase):
    """Actual silent stage-labelled timed plans and final winner selection."""

    ORDER=(2,0,1)              # deliberately unrelated to source ordinal
    STAGES=("APPROACH","CONTACT","COMPLETE")
    W,H,FPS=240,144,30
    BRIEF="Show the story in chronological order."

    @classmethod
    def sources(cls,e,root):
        import subprocess
        import cv2
        paths=[]
        for si in range(3):
            stage=cls.ORDER.index(si)
            frames=[]
            for j in range(220):
                bg=45 if j<100 else 162
                fr=np.full((cls.H,cls.W,3),bg,np.uint8)
                y=5+stage*46;x=6+j%100
                cv2.rectangle(fr,(x,y),(x+50,y+22),(240,240,240),-1)
                cv2.rectangle(fr,(x+6,y+5),(x+10,y+17),(35,35,35),-1)
                cv2.putText(fr,cls.STAGES[stage],(8,138),cv2.FONT_HERSHEY_SIMPLEX,.45,(218,218,218),1,cv2.LINE_AA)
                q=25+int(30*np.sin(j/8.))+80;yy=70+int(14*np.cos(j/9.))
                cv2.circle(fr,(q,yy),14,(90 if j<100 else 80,)*3,-1)
                frames.append(fr)
            path=root/f"fixture-stage-{si}.mkv"
            subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","rawvideo","-pix_fmt","bgr24",
               "-s",f"{cls.W}x{cls.H}","-r",str(cls.FPS),"-i","pipe:0","-an","-threads","1",
               "-c:v","ffv1","-pix_fmt","bgr0",str(path)],input=np.stack(frames).tobytes(),
               check=True,stderr=subprocess.PIPE,timeout=60)
            paths.append(str(path))
        return paths

    @classmethod
    def fixture(cls,e,backward):
        early,middle,late=cls.ORDER
        anchors={phase:dict(source=si,at=at) for phase,si,at in
                 zip(director.STORY_PHASES,cls.ORDER,(1.5,1.5,5.5))}
        # Independent procedural annotations of the visible fixture
        # stages/actual times, not a local-model inference test.
        story=dict(status="directed",anchors=anchors,observed_cards=[(si,t) for si in cls.ORDER for t in (1.5,5.5)])
        rows=(((early,1.),(late,1.),(middle,1.),(early,5.),(middle,5.),(late,5.)) if backward else
              ((early,1.),(early,5.),(middle,1.),(middle,5.),(late,1.),(late,5.)))
        plan=[e.shot(si,at,1.,t0=float(i),no_track=True,zi=0.,zoom="static",base=1.,beats=[.4])
              for i,(si,at) in enumerate(rows)]
        for i,phase in zip((0,2,5),director.STORY_PHASES):
            plan[i].update(story_phase=phase,story_target=anchors[phase])
        return plan,story

    @classmethod
    def actual_render(cls,e,root,srcs,infos,ans,plan,story,label):
        import subprocess
        import cv2
        from studio import competition
        style=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,
                   vignette=False,sharpen=0.)
        out=root/(label+".mp4")
        e.render(plan,srcs,infos,root,"silent.wav",None,out,style,"crop",None,None)
        aligned=director.story_alignment(plan,story,rendered=True)
        chronology=director.source_progression(plan,story,rendered=True)
        qc=e.qc_render(out,plan,[],6.,srcs=srcs,ans=ans,black_policy=(0.,0.,0.))
        # Same lightweight timeline boundary as the real candidate result.
        timeline=[{k:p.get(k) for k in ("t0","dur","src","s","span","speed","zoom","tin","tout","tr_in","story_phase")}
                  for p in plan]
        result=dict(path=str(out),fps=cls.FPS,duration=6.,mode="montage",music=False,excerpt=None,
                    sound=None,pace=.5,timeline=timeline,qc=qc,intentional_silence=True,
                    story=story,story_alignment=aligned,chronology=chronology,transitions={},
                    ai=None,w=cls.W,h=cls.H)
        metrics=competition.inspect_render(result)
        raw=subprocess.check_output([e.FFMPEG,"-v","error","-i",str(out),"-an","-f","rawvideo",
                                      "-pix_fmt","bgr24","pipe:1"],timeout=60)
        frames=np.frombuffer(raw,np.uint8).reshape(-1,cls.H,cls.W,3)
        assert len(frames)==180
        stage=np.argmax(np.stack([frames[:,k*46:k*46+35].mean((1,2,3)) for k in range(3)],axis=1),axis=1)
        visible=stage.reshape(6,cls.FPS)
        assert np.all(visible==visible[:,0,None]),visible
        return result,metrics,visible[:,0].tolist()

    def test_timed_read_only_audit_changes_actual_candidate_winner_and_survives_resume(self):
        import copy
        import hashlib
        import json
        import os
        from pathlib import Path
        import shutil
        import subprocess
        import tempfile
        import editor_ai as e
        from studio import competition,checkpoints
        with tempfile.TemporaryDirectory() as td, mock.patch.multiple(e,W=self.W,H=self.H,FPS=self.FPS,_ENC="libx264"), \
             mock.patch.object(e,"master_audio",return_value="audio_master.m4a"), \
             mock.patch.dict(os.environ,EDITOR_RIFE="off",EDITOR_SCENES="off",EDITOR_AI="off",EDITOR_CANDIDATES="2",EDITOR_REPAIR="0"):
            root=Path(td)
            srcs=self.sources(e,root)
            hashes=[hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in srcs]
            infos=[e.media_info(p) for p in srcs];ans=[]
            for p,info in zip(srcs,infos):
                self.assertFalse(info["has_audio"])
                with mock.patch.object(e,"face_detector",return_value=None),mock.patch.object(e,"person_segmenter",return_value=None), \
                     mock.patch.object(e,"person_size",return_value=None):
                    analysis=e.analyze(p,info,None)
                info["box"]=analysis["box"];ans.append(analysis)
                self.assertGreater(len(analysis.get("cut_times",[])),0)
            subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","lavfi","-i","anullsrc=r=48000:cl=stereo",
                            "-t","6","-c:a","aac",str(root/"audio_master.m4a")],check=True)
            actual=[];legacy=[];reports=[];old_metrics=[];stages=[];plans=[]
            for j,backward in enumerate((True,False)):
                plan,story=self.fixture(e,backward)
                previous_plan,previous_story=copy.deepcopy(plan),copy.deepcopy(story)
                # Reproduce the prior treatment guard's actual result;
                # no need to change rendered pixels to compare old evidence.
                self.assertFalse(e.plan_source_progression(previous_plan,ans,previous_story))
                old_audit=director.source_progression(previous_plan,previous_story,rendered=True)
                self.assertEqual(old_audit["status"],"unverified")
                # Both the fixed-timing caller and untimed planner's
                # timed-treatment fallback use the same read-only policy.
                original=copy.deepcopy(plan)
                self.assertTrue(e.configure_source_progression(plan,ans,story,self.BRIEF,can_reorder=bool(j)))
                self.assertTrue(story["progression_policy"]["read_only"])
                self.assertEqual(original,[{k:v for k,v in p.items() if k!="_audit_progression"} for p in plan])
                self.assertTrue(all(p["_audit_progression"] for p in plan))
                result,metrics,observed=self.actual_render(e,root,srcs,infos,ans,plan,story,"bad" if backward else "good")
                self.assertTrue(all(r["retained"] for r in result["story_alignment"]))
                self.assertTrue(metrics["silent"])
                self.assertFalse(any(metrics["faults_s"].values()))
                self.assertEqual(metrics["frames"],180)
                self.assertEqual(result["chronology"]["status"],"violation" if backward else "consistent")
                self.assertEqual(metrics["story_lost"],int(backward))
                self.assertEqual(observed,[0,2,1,0,1,2] if backward else [0,0,1,1,2,2])
                self.assertEqual(result["chronology"]["sequence"],[self.ORDER[k] for k in observed])
                previous=dict(result,story=previous_story,chronology=old_audit)
                previous_metrics=competition.inspect_render(previous)
                self.assertEqual(previous_metrics["story_lost"],1)
                actual.append(result);legacy.append(previous);reports.append(metrics)
                old_metrics.append(previous_metrics);stages.append(observed);plans.append(plan)
            self.assertEqual(hashes,[hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in srcs])
            self.assertEqual(reports[0]["audio_hash"],reports[1]["audio_hash"])
            self.assertEqual(competition.rank(old_metrics[0]),competition.rank(old_metrics[1]))
            self.assertLess(old_metrics[0]["watch"]["mean_cost"],old_metrics[1]["watch"]["mean_cost"])
            self.assertEqual(competition.rank(reports[0])[:3],competition.rank(reports[1])[:3])
            self.assertLess(competition.rank(reports[1]),competition.rank(reports[0]))
            self.assertTrue(director.preserves_progression(legacy[1]["chronology"],legacy[0]["chronology"]))
            self.assertFalse(director.preserves_progression(actual[1]["chronology"],actual[0]["chronology"]))
            self.assertEqual(sorted((p["src"],p["s"],p["span"]) for p in plans[0]),
                             sorted((p["src"],p["s"],p["span"]) for p in plans[1]))
            opts=dict(ai=False,pace="normal",preview=False,original=True,automusic=False,_music_brief=self.BRIEF)
            def selection(folder,records,store=None,restore=False):
                folder.mkdir(exist_ok=True)
                def provider(paths,settings,progress,work,**kw):
                    if restore:raise AssertionError("verified candidate unexpectedly rerendered")
                    work.mkdir(parents=True,exist_ok=True)
                    r=copy.deepcopy(records[kw["seed"]])
                    shutil.copyfile(r["path"],kw["out_path"])
                    r["path"]=str(kw["out_path"])
                    return r
                with mock.patch.object(competition,"refresh"):
                    return competition.compete(provider,None,folder,folder,srcs,opts,None,folder,
                        candidate_store=store,reference_loader=lambda *_:None,preview_factory=lambda *_:None)
            old_winner=selection(root/"old-ranking",legacy)
            self.assertEqual(old_winner["competition"]["winner"],0)
            self.assertEqual(hashlib.sha256(Path(old_winner["path"]).read_bytes()).hexdigest(),
                             hashlib.sha256(Path(actual[0]["path"]).read_bytes()).hexdigest())
            saved=root/"new-ranking";saved.mkdir()
            cp=checkpoints.Checkpoint(saved/"checkpoints","a"*32,"fixture-engine")
            store=checkpoints.CandidateStore(cp,"fixture",saved,srcs,opts,0,"stage sequence",None,[],{})
            new_winner=selection(saved,actual,store)
            self.assertEqual(new_winner["competition"]["winner"],1)
            digest=hashlib.sha256(Path(actual[1]["path"]).read_bytes()).hexdigest()
            self.assertEqual(hashlib.sha256(Path(new_winner["path"]).read_bytes()).hexdigest(),digest)
            self.assertEqual(checkpoints.result_summary(new_winner)["chronology"]["status"],"consistent")
            for i,status in enumerate(("violation","consistent")):
                record=json.loads(cp.path(f"candidate_{i}").read_text())
                self.assertEqual(record["payload"]["result"]["chronology"]["status"],status)
            restored=selection(saved,actual,store,restore=True)
            self.assertEqual(restored["competition"]["resumed_trials"],[0,1])
            self.assertEqual(restored["competition"]["winner"],1)
            self.assertEqual(hashlib.sha256(Path(restored["path"]).read_bytes()).hexdigest(),digest)
            # Missing evidence in this exact chronological checkpoint is
            # never treated as "no chronology requested".
            rec=cp.path("candidate_0")
            data=json.loads(rec.read_text());data["payload"]["result"].pop("chronology")
            rec.write_text(json.dumps(data))
            self.assertIsNone(store.load(0,lambda *_:None,lambda *_:None))
            # The actual bad picture had two scene windows not represented
            # by these reduced observations. Their stage cannot be inferred
            # from source number. Known remaining stages stay in order.
            unknown_plan=copy.deepcopy(plans[0]);unknown=copy.deepcopy(actual[0]["story"])
            unknown["observed_cards"]=[r for r in unknown["observed_cards"] if tuple(r) not in
                                       ((self.ORDER[2],1.5),(self.ORDER[0],5.5))]
            self.assertTrue(e.configure_source_progression(unknown_plan,ans,unknown,self.BRIEF,can_reorder=False))
            unverified=director.source_progression(unknown_plan,unknown,rendered=True)
            self.assertEqual(unverified["status"],"unverified")
            self.assertEqual(unverified["unverified_shots"],[1,3])
            self.assertEqual(unverified["violations"],[])
            for brief in ("A stylish montage","Use a flashback montage","Show in reverse chronological order"):
                ordinary_plan,ordinary=self.fixture(e,True)
                original=copy.deepcopy((ordinary_plan,ordinary))
                self.assertFalse(e.configure_source_progression(ordinary_plan,ans,ordinary,brief,can_reorder=True))
                self.assertEqual(original,(ordinary_plan,ordinary))
                self.assertIsNone(director.source_progression(ordinary_plan,ordinary,rendered=True))
            # A requested/planned local time effect does not establish a
            # global stage reversal. It is not deleted or silently certified.
            effect_plan,effect_story=self.fixture(e,False)
            effect_plan[1]["hits"]=[(.4,"rewind",3,None)]
            self.assertTrue(e.configure_source_progression(effect_plan,ans,effect_story,self.BRIEF,can_reorder=False))
            effect,effect_metrics,effect_stages=self.actual_render(e,root,srcs,infos,ans,effect_plan,effect_story,"local-replay")
            self.assertEqual(effect_stages,[0,0,1,1,2,2])
            self.assertTrue(effect_plan[1]["_progression_trace"]["rewound"])
            self.assertEqual(effect_plan[1]["hits"],[(.4,"rewind",3,None)])
            self.assertEqual(effect["chronology"]["status"],"unverified")
            self.assertEqual(effect["chronology"]["local_time_effects_unverified"],[1])
            self.assertEqual(effect["chronology"]["violations"],[])
            print(json.dumps(dict(decoded_stages=stages,old_join_costs=[m["watch"]["mean_cost"] for m in old_metrics],
                new_story_lost=[m["story_lost"] for m in reports],old_winner=0,new_winner=1,resumed_winner=1,
                retained_anchors=3,frames=180,unknown_stage_shots=unverified["unverified_shots"],
                planned_local_effects_unverified=effect["chronology"]["local_time_effects_unverified"])))
