import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from evaluation import matched as m


class MatchedStudyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.tuning = self.root / "tuning"
        self.tuning.mkdir()
        (self.tuning / "old").write_bytes(b"old tuning")
        self.study = self.root / "study"
        self.study.mkdir()
        self.out = self.root / "pack"
        self.ballots = self.root / "ballots"
        self.ballots.mkdir()

    def prepare(self, n=1, viewers=2):
        cases = []
        for i in range(n):
            c = dict(id=f"case{i}", genre=f"genre{i % 3}", source_group=f"session{i}",
                     width=360, height=640, fps=60, frames=120, human_editor=f"editor{i % 3}",
                     reviewers=[f"reviewer{i}-{j}" for j in range(viewers)], audio="silent")
            cases.append(c)
            folder = self.study / "cases" / c["id"]
            (folder / "assets").mkdir(parents=True)
            (folder / "brief.txt").write_text(f"Brief {i}", encoding="utf-8")
            (folder / "assets" / "source.mp4").write_bytes(f"original {i}".encode())
        plan = dict(build="a" * 40, cases=cases)
        m.write_new(self.study / "protocol.json", plan)
        return plan

    def crossed(self, mode=m.REHEARSAL):
        # A reproducible fixture design, NOT an experiment with real people.
        plan = self.prepare(12, 6)
        plan["study_mode"] = mode
        for i, c in enumerate(plan["cases"]):
            g, within = divmod(i, 4)
            c["genre"] = f"genre{g}"
            c["human_editor"] = f"editor{(g + within//2) % 3}"
        (self.study / "protocol.json").write_text(json.dumps(plan), encoding="utf-8")
        return plan

    def masters(self, frozen, *, real=False):
        for c in frozen["protocol"]["cases"]:
            folder = self.study / "cases" / c["id"]
            for label, color in zip(m.LABELS, ("blue", "red")):
                path = folder / (label + ".mp4")
                if real:
                    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                                    f"color={color}:s={c['width']}x{c['height']}:r={c['fps']}:d=2",
                                    "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                                    "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                                    "-c:a", "aac", str(path)], check=True)
                else:
                    path.write_bytes((c["id"] + label).encode())
                m.write_new(folder / (label + ".json"),
                            dict(input_digest=m.case_token(frozen, c), media_sha256=m.filehash(path),
                                 author=frozen["protocol"]["build"] if label == "ai" else c["human_editor"],
                                 same_inputs=True, authorized=True))

    def frozen(self):
        token = m.freeze(self.study, self.tuning)
        frozen = m.read(self.study / "frozen-study.json")
        return token, frozen

    def simulated_pack(self, token):
        # Fake private fixture bytes test only the protocol arithmetic. Real
        # decoded identity is independently tested on silent FFmpeg controls.
        with patch.object(m, "media_check"), patch.object(m, "neutralize",
                    side_effect=lambda src, dst, _: shutil.copyfile(src, dst)), \
             patch.object(m, "playback_essence", side_effect=lambda p, _: m.filehash(p)):
            return m.pack(self.study, self.out, token)

    def vote(self, mode="ai", skip=None):
        key = m.read(self.out / "private.json")
        for code, a in key["assignments"].items():
            if code == skip:
                continue
            author = mode(a["case"]) if callable(mode) else mode
            choice = author if author in ("A", "B", "tie") else next(k for k, v in a["order"].items() if v == author)
            c = next(c for c in key["frozen"]["protocol"]["cases"] if c["id"] == a["case"])
            data = {field: choice for field in m.FIELDS if field != "sync" or c["audio"] == "sound"}
            data["independent"] = "yes"
            m.write_new(self.ballots / (code + ".json"), data)
        return key

    def test_exact_input_and_master_integrity(self):
        self.prepare()
        folder = self.study / "cases" / "case0"
        (self.tuning / "duplicate").write_bytes((folder / "assets" / "source.mp4").read_bytes())
        with self.assertRaisesRegex(ValueError, "overlaps"):
            self.frozen()
        (self.tuning / "duplicate").unlink()
        token, frozen = self.frozen()
        self.masters(frozen)
        with self.assertRaisesRegex(ValueError, "externally recorded"):
            self.simulated_pack("0"*64)
        (folder / "ai.mp4").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "attestation"):
            self.simulated_pack(token)
        self.assertFalse(self.out.exists())

    def test_freeze_rejects_repeated_viewers_and_preexisting_edits(self):
        plan = self.prepare(2)
        plan["cases"][1]["reviewers"] = plan["cases"][0]["reviewers"]
        with self.assertRaisesRegex(ValueError, "fresh independent"):
            m.validate(plan)
        (self.study / "cases" / "case0" / "human.mp4").write_bytes(b"preexisting")
        with self.assertRaisesRegex(ValueError, "Freeze before"):
            self.frozen()

    def test_small_pilot_cannot_pass_even_all_ai_votes(self):
        self.prepare()
        token, frozen = self.frozen()
        self.masters(frozen)
        key_digest = self.simulated_pack(token)
        key = self.vote()
        for code, a in key["assignments"].items():
            self.assertEqual(set((self.out / code).iterdir()),
                             {self.out / code / f for f in ("index.html", "A.mp4", "B.mp4")})
            page = (self.out / code / "index.html").read_text(encoding="utf-8")
            self.assertNotIn(a["reviewer"], page)
            self.assertNotIn("human_editor", page)
            self.assertNotIn("AI-versus", page)
        report = m.tally(self.out / "private.json", self.ballots, key_digest)
        self.assertEqual(report["case_wins"], 1)
        self.assertTrue(report["complete"])
        self.assertFalse(report["preference_threshold_passed"])

    def test_preregistered_threshold_and_missing_ballots(self):
        self.crossed()
        token, frozen = self.frozen()
        self.masters(frozen)
        key_digest = self.simulated_pack(token)
        key = self.vote()  # Deliberately fake unit-test ballots, never real evidence.
        report = m.tally(self.out / "private.json", self.ballots, key_digest)
        self.assertEqual(report["case_wins"], 12)
        self.assertEqual(report["one_sided_case_sign_test_p"], 1/4096)
        self.assertEqual(report["audio_condition_case_wins"], {"silent": [12, 12]})
        self.assertTrue(report["panel_numerical_threshold"])
        self.assertFalse(report["human_panel_preference_threshold_passed"])
        self.assertFalse(report["preference_threshold_passed"])
        self.assertEqual(report["study_mode"], m.REHEARSAL)
        first = next(iter(key["assignments"]))
        (self.ballots / (first + ".json")).unlink()
        report = m.tally(self.out / "private.json", self.ballots, key_digest)
        self.assertFalse(report["complete"])
        self.assertFalse(report["preference_threshold_passed"])
        self.assertIsNone(report["one_sided_case_sign_test_p"])
        with self.assertRaisesRegex(ValueError, "key differs"):
            m.tally(self.out / "private.json", self.ballots, "0"*64)

    def test_ties_count_against_gate(self):
        self.prepare(12, 6)
        token, frozen = self.frozen()
        self.masters(frozen)
        key_digest = self.simulated_pack(token)
        self.vote("tie")
        report = m.tally(self.out / "private.json", self.ballots, key_digest)
        self.assertEqual(report["case_wins"], 0)
        self.assertEqual(report["one_sided_case_sign_test_p"], 1)
        self.assertFalse(report["preference_threshold_passed"])

    def test_preflight_rejects_dominant_comparator_and_genre_confound(self):
        plan = self.prepare(12, 6)
        plan["study_mode"] = m.PANEL
        # Ten comparisons against one editor and a single comparison each
        # against two others meet the historical size rule.
        for i, c in enumerate(plan["cases"]):
            c["human_editor"] = "editor0" if i < 10 else f"editor{i}"
        self.assertFalse(m.panel_design(plan["cases"])["eligible"])
        (self.study / "protocol.json").write_text(json.dumps(plan), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Unbalanced preregistered human panel"):
            self.frozen()
        self.assertFalse((self.study / "frozen-study.json").exists())
        # Equal *total* editor counts aren't enough when each genre has just
        # one editor: editor skill and genre difficulty are confounded.
        for i, c in enumerate(plan["cases"]):
            c["human_editor"] = f"editor{i % 3}"
        self.assertTrue(any("two editors" in reason for reason in m.panel_design(plan["cases"])["issues"]))

    def test_crossed_rehearsal_exposes_weaker_editor_slice(self):
        self.crossed()
        token, frozen = self.frozen()
        self.masters(frozen)
        kd = self.simulated_pack(token)
        self.vote(lambda case: "human" if case in {"case6", "case8"} else "ai")
        r = m.tally(self.out / "private.json", self.ballots, kd)
        self.assertTrue(r["case_mix_numerical_threshold"])  # 10 of 12, every genre majority
        self.assertEqual(r["one_sided_case_sign_test_p"], 79/4096)
        self.assertEqual(r["human_editor_case_wins"]["editor2"], [2, 4])
        self.assertTrue(r["panel_design"]["eligible"])
        self.assertFalse(r["panel_numerical_threshold"])  # no strict majority for editor2
        self.assertFalse(r["human_panel_preference_threshold_passed"])
        self.assertFalse(r["preference_threshold_passed"])

    def test_blind_side_preference_and_agreement_diagnostics(self):
        self.crossed()
        token, frozen = self.frozen()
        self.masters(frozen)
        kd = self.simulated_pack(token)
        self.vote("A")
        r = m.tally(self.out / "private.json", self.ballots, kd)
        self.assertEqual(r["presentation_choice_counts"], {"A": 72, "B": 0, "tie": 0})
        self.assertEqual(r["case_wins"], 0)
        self.assertEqual(r["cases"]["case0"]["overall_agreement"],
                         {"agreeing_pairs": 6, "pairs": 15, "fraction": .4})
        self.assertEqual(m.agreement({"ai": 0, "human": 1, "tie": 0})["fraction"], None)

    def test_new_studies_default_to_rehearsal_legacy_keys_preserve_old_gate(self):
        self.prepare(12, 6)
        _, frozen = self.frozen()
        self.assertEqual(frozen["protocol"]["study_mode"], m.REHEARSAL)
        # Reconstruct the historical, unversioned schema only as a regression
        # fixture. No historical key or actual human ballot is altered.
        del frozen["protocol"]["study_mode"]
        (self.study / "frozen-study.json").write_text(json.dumps(frozen), encoding="utf-8")
        self.masters(frozen)
        kd = self.simulated_pack(m.digest(frozen))
        self.vote()
        r = m.tally(self.out / "private.json", self.ballots, kd)
        self.assertEqual(r["study_mode"], m.LEGACY)
        self.assertTrue(r["preference_threshold_passed"])
        self.assertFalse(r["human_panel_preference_threshold_passed"])

    def test_panel_mode_must_be_sealed_before_editing(self):
        plan = self.crossed(m.PANEL)
        token, frozen = self.frozen()
        self.assertTrue(m.panel_design(plan["cases"])["eligible"])
        self.assertEqual(frozen["protocol"]["study_mode"], m.PANEL)
        self.masters(frozen)
        self.assertEqual(m.digest(frozen), token)
        # A change in the registered claim isn't a harmless display preference.
        frozen["protocol"]["study_mode"] = m.REHEARSAL
        (self.study / "frozen-study.json").write_text(json.dumps(frozen), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "externally recorded"):
            self.simulated_pack(token)

    def test_real_portrait_60fps_silent_pack(self):
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("FFmpeg/ffprobe unavailable")
        self.prepare()
        token, frozen = self.frozen()
        self.masters(frozen, real=True)
        key_digest = m.pack(self.study, self.out, token)
        key = m.read(self.out / "private.json")
        self.assertEqual(key_digest, m.digest(key))
        case=frozen["protocol"]["cases"][0]
        identity=key["playback_essence"]["cases"][case["id"]]
        self.assertNotEqual(identity["ai"],identity["human"])
        for code, assignment in key["assignments"].items():
            for side,label in assignment["order"].items():
                path=self.out / code / (side+".mp4")
                m.media_check(path,case)
                self.assertEqual(m.playback_essence(path,case),identity[label])

    def rewrite_master(self, case, label, source, tag, *, distinct=False):
        folder=self.study/"cases"/case["id"]
        path=folder/(label+".mp4")
        temporary=folder/"rewritten.mp4"
        args=["ffmpeg","-v","error","-i",str(source),"-map","0:v:0","-map","0:a:0"]
        if distinct:
            # Less than one per cent of the image changes on one frame. A
            # strict exact decoded-identity gate must not reject close edits.
            args += ["-vf","drawbox=x=20:y=20:w=24:h=24:color=white:t=fill:enable='eq(n,60)'",
                     "-c:v","libx264","-pix_fmt","yuv420p","-c:a","copy"]
        else:
            args += ["-c","copy"]
        subprocess.run(args+["-metadata",f"title={tag}",str(temporary)],check=True)
        temporary.replace(path)
        attestation=m.read(folder/(label+".json"))
        attestation["media_sha256"]=m.filehash(path)
        (folder/(label+".json")).write_text(json.dumps(attestation),encoding="utf-8")
        return path

    def test_distinct_container_hash_same_decoded_cut_fails_closed(self):
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("FFmpeg/ffprobe unavailable")
        self.prepare()
        token,frozen=self.frozen();self.masters(frozen,real=True)
        case=frozen["protocol"]["cases"][0];folder=self.study/"cases"/case["id"]
        ai=folder/"ai.mp4"
        human=self.rewrite_master(case,"human",ai,"Different container tag, same cut")
        self.assertNotEqual(m.filehash(ai),m.filehash(human))
        # The old exact-byte attestation check genuinely accepts these masters.
        self.assertEqual(len(set(m.attestations(folder,frozen,case).values())),2)
        with self.assertRaisesRegex(ValueError,"Duplicate decoded playback"):
            m.pack(self.study,self.out,token)
        self.assertFalse(self.out.exists())

    def test_repeated_decoded_master_across_holdout_cases_fails_closed(self):
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("FFmpeg/ffprobe unavailable")
        self.prepare(2)
        token,frozen=self.frozen();self.masters(frozen,real=True)
        cases=frozen["protocol"]["cases"]
        hashes=[]
        for case in cases:
            folder=self.study/"cases"/case["id"]
            for label in m.LABELS:
                path=self.rewrite_master(case,label,folder/(label+".mp4"),case["id"]+label)
                hashes.append(m.filehash(path))
        self.assertEqual(len(set(hashes)),4)
        with self.assertRaisesRegex(ValueError,"Duplicate decoded playback"):
            m.pack(self.study,self.out,token)
        self.assertFalse(self.out.exists())

    def test_small_real_visual_change_is_not_fuzzy_duplicate(self):
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("FFmpeg/ffprobe unavailable")
        self.prepare()
        token,frozen=self.frozen();self.masters(frozen,real=True)
        case=frozen["protocol"]["cases"][0];folder=self.study/"cases"/case["id"]
        ai=folder/"ai.mp4"
        self.rewrite_master(case,"human",ai,"One small visual change",distinct=True)
        key_digest=m.pack(self.study,self.out,token)
        key=m.read(self.out/"private.json")
        self.assertEqual(m.digest(key),key_digest)
        identity=key["playback_essence"]["cases"][case["id"]]
        self.assertNotEqual(identity["ai"],identity["human"])
        self.assertTrue(m.recorded_essence(key,{case["id"]:case}))

    def test_sealed_identity_missing_or_duplicate_cannot_pass_human_panel_gate(self):
        self.crossed(m.PANEL)
        token,frozen=self.frozen();self.masters(frozen)
        kd=self.simulated_pack(token)
        key=self.vote()  # Synthetic arithmetic control, never actual viewers.
        report=m.tally(self.out/"private.json",self.ballots,kd)
        self.assertTrue(report["panel_numerical_threshold"])
        self.assertTrue(report["decoded_playback_identity_recorded"])
        entries=key.pop("playback_essence")
        # Simulate an older sealed key without decoded identity evidence;
        # it can reproduce arithmetic but cannot authorize a new human claim.
        (self.out/"private.json").write_text(json.dumps(key),encoding="utf-8")
        report=m.tally(self.out/"private.json",self.ballots,m.digest(key))
        self.assertTrue(report["panel_numerical_threshold"])
        self.assertFalse(report["decoded_playback_identity_recorded"])
        self.assertFalse(report["human_panel_preference_threshold_passed"])
        self.assertFalse(report["preference_threshold_passed"])
        key["playback_essence"]=entries
        pair=entries["cases"]["case0"]
        pair["human"]=pair["ai"]
        (self.out/"private.json").write_text(json.dumps(key),encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"Repeated decoded playback identity"):
            m.tally(self.out/"private.json",self.ballots,m.digest(key))

    def test_format_mismatch(self):
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("FFmpeg/ffprobe unavailable")
        self.prepare()
        _, frozen = self.frozen()
        self.masters(frozen, real=True)
        path = self.study / "cases" / "case0" / "ai.mp4"
        with self.assertRaisesRegex(ValueError, "non-silent decoded audio"):
            m.media_check(path, dict(frozen["protocol"]["cases"][0], audio="sound"))
        c = dict(frozen["protocol"]["cases"][0], fps=30)
        with self.assertRaisesRegex(ValueError, "cadence"):
            m.media_check(path, c)


if __name__ == "__main__":
    unittest.main()
