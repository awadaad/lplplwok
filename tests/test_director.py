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

if __name__ == "__main__":
    unittest.main()
