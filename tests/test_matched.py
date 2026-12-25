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

    def frozen(self, *, actual_sources=False):
        if actual_sources:
            token = m.freeze(self.study, self.tuning)
        else:
            # Synthetic fixture bytes test the protocol only. Real source
            # identity decoding is exercised separately below.
            with patch.object(m,"visual_source_identity",side_effect=lambda p,_:
                    dict(status="visual",visual=m.filehash(p))):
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
            if "ballot_schema" in key:
                data["packet_code"] = code
            m.write_new(self.ballots / (code + ".json"), data)
        return key

    def make_source(self, path, color):
        subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i",f"color={color}:s=360x640:r=60:d=2",
                        "-an","-c:v","libx264","-pix_fmt","yuv420p",str(path)],check=True)
        return path

    def remux_source(self, source, dest, tag):
        subprocess.run(["ffmpeg","-v","error","-y","-i",str(source),"-map","0:v:0","-c","copy",
                        "-metadata",f"title={tag}",str(dest)],check=True)
        self.assertNotEqual(m.filehash(source),m.filehash(dest))

    def test_native_source_metadata_remux_of_tuning_footage_is_rejected(self):
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("FFmpeg/ffprobe unavailable")
        self.prepare()
        tuning=self.make_source(self.tuning/"source.mp4","blue")
        held=self.study/"cases"/"case0"/"assets"/"source.mp4"
        self.remux_source(tuning,held,"different container tag, same footage")
        with self.assertRaisesRegex(ValueError,"Decoded visual source overlaps tuning"):
            self.frozen(actual_sources=True)
        self.assertFalse((self.study/"frozen-study.json").exists())

    def test_native_source_metadata_remux_across_heldout_groups_is_rejected(self):
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("FFmpeg/ffprobe unavailable")
        self.prepare(2)
        self.make_source(self.tuning/"source.mp4","blue")
        first=self.make_source(self.study/"cases"/"case0"/"assets"/"source.mp4","red")
        second=self.study/"cases"/"case1"/"assets"/"source.mp4"
        self.remux_source(first,second,"different heldout group tag")
        with self.assertRaisesRegex(ValueError,"Decoded visual source overlaps tuning or another held-out case"):
            self.frozen(actual_sources=True)
        self.assertFalse((self.study/"frozen-study.json").exists())

    def test_distinct_actual_sources_seal_full_identity_and_do_not_need_audio(self):
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("FFmpeg/ffprobe unavailable")
        self.prepare()
        tuning=self.make_source(self.tuning/"source.mp4","blue")
        held=self.make_source(self.study/"cases"/"case0"/"assets"/"source.mp4","red")
        token,frozen=self.frozen(actual_sources=True)
        self.assertEqual(token,m.digest(frozen))
        self.assertTrue(m.recorded_source_identity(frozen))
        ids=frozen["source_identity"]
        a=ids["tuning"][m.filehash(tuning)]
        b=ids["cases"]["case0"]["source.mp4"]
        self.assertEqual(a["status"],"visual")
        self.assertEqual(b["status"],"visual")
        self.assertNotEqual(a["visual"],b["visual"])
        self.assertEqual(b["sha256"],m.filehash(held))
        self.assertEqual(ids["tuning"][m.filehash(self.tuning/"old")]["status"],"nonvisual")
        b["sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"does not match frozen file"):
            m.recorded_source_identity(frozen)

    def test_native_decode_budget_abstains_rather_than_accepting_prefix_hash(self):
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("FFmpeg/ffprobe unavailable")
        self.prepare()
        self.make_source(self.tuning/"source.mp4","blue")
        self.make_source(self.study/"cases"/"case0"/"assets"/"source.mp4","red")
        with patch.object(m,"SOURCE_MAX_FRAMES",2):
            _,frozen=self.frozen(actual_sources=True)
        self.assertFalse(m.recorded_source_identity(frozen))
        r=frozen["source_identity"]["cases"]["case0"]["source.mp4"]
        self.assertEqual(r["status"],"unverified")
        self.assertNotIn("visual",r)
        self.assertIn("over-budget",r["reason"])

    def test_source_changed_during_inventory_and_unverified_panel_fail_closed(self):
        self.crossed(m.PANEL)
        with patch.object(m,"visual_source_identity",return_value=dict(status="unverified",reason="controlled")):
            with self.assertRaisesRegex(ValueError,"Human panel requires complete bounded visual source identity"):
                self.frozen(actual_sources=True)
        self.assertFalse((self.study/"frozen-study.json").exists())
        target=self.study/"cases"/"case0"/"assets"/"source.mp4"
        def mutate(path,_):
            result=dict(status="visual",visual=m.filehash(path))
            if path==target:
                path.write_bytes(b"changed during decode")
            return result
        with patch.object(m,"visual_source_identity",side_effect=mutate):
            with self.assertRaisesRegex(ValueError,"Source bytes changed during visual identity audit"):
                self.frozen(actual_sources=True)
        self.assertFalse((self.study/"frozen-study.json").exists())

    def test_earlier_case_cannot_change_while_a_later_identity_is_decoded(self):
        self.prepare(2)
        earlier=self.study/"cases"/"case0"/"assets"/"source.mp4"
        later=self.study/"cases"/"case1"/"assets"/"source.mp4"
        def mutate(path,_):
            if path==later:
                earlier.write_bytes(b"changed after first case audit")
            return dict(status="visual",visual=m.filehash(path))
        with patch.object(m,"visual_source_identity",side_effect=mutate):
            with self.assertRaisesRegex(ValueError,"Held-out inputs changed during source identity audit"):
                self.frozen(actual_sources=True)
        self.assertFalse((self.study/"frozen-study.json").exists())

    def test_exact_framehash_modern_option_and_only_explicit_legacy_fallback(self):
        from types import SimpleNamespace
        head=["ffmpeg","-i","fixture.mp4"]
        tail=["-f","framehash","-hash","sha256","-"]
        good=SimpleNamespace(stdout="complete decoded hashes")
        with patch.object(subprocess,"run",return_value=good) as run:
            self.assertEqual(m.exact_framehash(head,tail,10),good.stdout)
            self.assertEqual(run.call_args.args[0],head+["-fps_mode","passthrough"]+tail)
            run.assert_called_once()
        unsupported=subprocess.CalledProcessError(1,head,stderr="Unrecognized option 'fps_mode'.\nError splitting the argument list: Option not found")
        with patch.object(subprocess,"run",side_effect=[unsupported,good]) as run:
            self.assertEqual(m.exact_framehash(head,tail,10),good.stdout)
            self.assertEqual([x.args[0] for x in run.call_args_list],
                [head+["-fps_mode","passthrough"]+tail,head+["-vsync","0"]+tail])
            self.assertLessEqual(run.call_args_list[1].kwargs["timeout"],run.call_args_list[0].kwargs["timeout"])
        for stderr in ("Invalid data found when processing input", "Unrecognized option 'noautoscale'.", "Option not found"):
            with patch.object(subprocess,"run",side_effect=subprocess.CalledProcessError(1,head,stderr=stderr)) as run:
                with self.assertRaises(subprocess.CalledProcessError):m.exact_framehash(head,tail,10)
                run.assert_called_once()
        with patch.object(subprocess,"run",side_effect=subprocess.TimeoutExpired(head,10)) as run:
            with self.assertRaises(subprocess.TimeoutExpired):m.exact_framehash(head,tail,10)
            run.assert_called_once()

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

    def test_null_build_and_exact_role_identifier_collisions_reject_before_freezing(self):
        plan=self.crossed(m.PANEL)
        self.assertEqual(m.validate(plan),plan)
        self.assertTrue(m.panel_design(plan["cases"])["eligible"])
        for defect,reason in (
                ("null","Null Git object"),
                ("ai_human","AI build identifier"),
                ("ai_viewer","AI build identifier"),
                ("human_viewer","Editors cannot be reviewers")):
            with self.subTest(defect=defect):
                bad=json.loads(json.dumps(plan))
                if defect=="null":
                    bad["build"]="0"*40
                elif defect=="ai_human":
                    for c in bad["cases"]:
                        if c["human_editor"]=="editor0":c["human_editor"]=bad["build"]
                elif defect=="ai_viewer":
                    bad["cases"][0]["reviewers"][0]=bad["build"]
                else:
                    bad["cases"][0]["reviewers"][0]=bad["cases"][0]["human_editor"]
                (self.study/"protocol.json").write_text(json.dumps(bad),encoding="utf-8")
                with self.assertRaisesRegex(ValueError,reason):
                    self.frozen()
                self.assertFalse((self.study/"frozen-study.json").exists())
        # Exact distinct identifiers remain usable without guessing aliases
        # or claiming a real Git object or human has been authenticated.
        (self.study/"protocol.json").write_text(json.dumps(plan),encoding="utf-8")
        token,frozen=self.frozen();self.masters(frozen)
        self.assertEqual(token,m.digest(frozen))
        for c in frozen["protocol"]["cases"]:
            folder=self.study/"cases"/c["id"]
            self.assertEqual(m.read(folder/"ai.json")["author"],plan["build"])
            human=m.read(folder/"human.json")["author"]
            self.assertEqual(human,c["human_editor"])
            self.assertNotEqual(human,plan["build"])
            self.assertNotIn(human,c["reviewers"])
            self.assertNotIn(plan["build"],c["reviewers"])

    def test_invalid_frozen_role_declarations_cannot_authorize_synthetic_panel(self):
        # A recorded digest alone cannot turn impossible role declarations
        # into valid evidence. Simulate historically sealed invalid keys,
        # not actual revised ballots or an authentic human panel.
        self.crossed(m.PANEL)
        token,frozen=self.frozen();self.masters(frozen)
        kd=self.simulated_pack(token)
        key=self.vote("ai")
        keypath=self.out/"private.json"
        report=m.tally(keypath,self.ballots,kd)
        self.assertTrue(report["human_panel_preference_threshold_passed"])
        for defect,reason in (("null","Null Git object"),
                              ("ai_human","AI build identifier"),
                              ("ai_viewer","AI build identifier")):
            with self.subTest(defect=defect):
                bad=json.loads(json.dumps(key));plan=bad["frozen"]["protocol"]
                if defect=="null":
                    plan["build"]="0"*40
                elif defect=="ai_human":
                    for c in plan["cases"]:
                        if c["human_editor"]=="editor0":c["human_editor"]=plan["build"]
                else:
                    plan["cases"][0]["reviewers"][0]=plan["build"]
                bad["preregistered"]=m.digest(bad["frozen"])
                keypath.write_text(json.dumps(bad),encoding="utf-8")
                with self.assertRaisesRegex(ValueError,reason):
                    m.tally(keypath,self.ballots,m.digest(bad))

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
            self.assertIn(f'data.packet_code="{code}"', page)
            self.assertEqual(key["packet_pages"]["schema"],m.PAGE_SCHEMA)
            self.assertEqual(key["packet_pages"]["hashes"][code],m.filehash(self.out/code/"index.html"))
        report = m.tally(self.out / "private.json", self.ballots, key_digest)
        self.assertTrue(report["anonymous_ballot_binding_recorded"])
        self.assertTrue(report["retained_packet_pages_verified"])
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

    def test_anonymous_binding_rejects_copied_ballot_filling_missing_assignment(self):
        # Arithmetic/provenance fixtures only, not a panel of real people.
        self.crossed(m.PANEL)
        token,frozen=self.frozen();self.masters(frozen)
        kd=self.simulated_pack(token)
        key=m.read(self.out/"private.json")
        self.assertEqual(key["ballot_schema"], m.BALLOT_SCHEMA)
        rows=key["assignments"]
        missing=next(iter(rows))
        donors=[code for code,a in rows.items() if code!=missing and a["order"]==rows[missing]["order"]]
        opposite=next(code for code,a in rows.items() if a["order"]!=rows[missing]["order"])
        self.vote("ai",skip=missing)
        report=m.tally(self.out/"private.json",self.ballots,kd)
        self.assertFalse(report["complete"])
        self.assertEqual(report["case_wins"],11)
        self.assertFalse(report["human_panel_preference_threshold_passed"])
        # A same-order duplicate used to give a false complete 12/12
        # result. An opposite-order copy could also invert the author vote.
        target=self.ballots/(missing+".json")
        for donor in (donors[0],opposite):
            shutil.copyfile(self.ballots/(donor+".json"),target)
            with self.assertRaisesRegex(ValueError,"mismatched anonymous ballot packet code"):
                m.tally(self.out/"private.json",self.ballots,kd)
        data=m.read(self.ballots/(donors[0]+".json"))
        del data["packet_code"]
        target.write_text(json.dumps(data),encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"Missing or mismatched anonymous ballot packet code"):
            m.tally(self.out/"private.json",self.ballots,kd)
        # Identical genuine answers from distinct assigned packets are
        # admissible; the binding is not deduplication by preference pattern.
        data["packet_code"]=missing
        target.write_text(json.dumps(data),encoding="utf-8")
        r=m.tally(self.out/"private.json",self.ballots,kd)
        self.assertTrue(r["complete"])
        self.assertEqual(r["case_wins"],12)
        self.assertTrue(r["anonymous_ballot_binding_recorded"])
        self.assertTrue(r["human_panel_preference_threshold_passed"])
        self.assertEqual(r["presentation_choice_counts"],{"A":36,"B":36,"tie":0})

    def test_old_unbound_keys_can_reproduce_arithmetic_but_not_human_authorization(self):
        self.crossed(m.PANEL)
        token,frozen=self.frozen();self.masters(frozen)
        self.simulated_pack(token)
        key=self.vote()  # Synthetic votes, never actual evidence.
        # Reconstruct the historical packet format, not a real study.
        del key["ballot_schema"]
        for path in self.ballots.glob("*.json"):
            old=m.read(path);del old["packet_code"]
            path.write_text(json.dumps(old),encoding="utf-8")
        keypath=self.out/"private.json"
        keypath.write_text(json.dumps(key),encoding="utf-8")
        r=m.tally(keypath,self.ballots,m.digest(key))
        self.assertTrue(r["complete"])
        self.assertEqual(r["case_wins"],12)
        self.assertTrue(r["panel_numerical_threshold"])
        self.assertFalse(r["anonymous_ballot_binding_recorded"])
        self.assertFalse(r["human_panel_preference_threshold_passed"])
        self.assertFalse(r["preference_threshold_passed"])
        # The older three-genre case-mix result is still available under
        # its explicit numerical field, not as an authorized panel claim.
        del key["frozen"]["protocol"]["study_mode"]
        key["preregistered"]=m.digest(key["frozen"])
        keypath.write_text(json.dumps(key),encoding="utf-8")
        r=m.tally(keypath,self.ballots,m.digest(key))
        self.assertEqual(r["study_mode"],m.LEGACY)
        self.assertTrue(r["case_mix_numerical_threshold"])
        self.assertFalse(r["preference_threshold_passed"])

    def test_retained_packet_mutation_blocks_panel_but_preserves_numeric_arithmetic(self):
        # Synthetic panel bookkeeping only: no real people or audio.
        self.crossed(m.PANEL)
        token,frozen=self.frozen();self.masters(frozen)
        kd=self.simulated_pack(token)
        key=self.vote("ai")
        keypath=self.out/"private.json"
        clean=m.tally(keypath,self.ballots,kd)
        self.assertTrue(clean["retained_packet_hashes_verified"])
        self.assertEqual(clean["retained_packet_hashes"]["matching_files"],144)
        self.assertTrue(clean["human_panel_preference_threshold_passed"])
        code=next(iter(key["assignments"]));a=self.out/code/"A.mp4"
        original=a.read_bytes()
        a.write_bytes(b"changed retained fixture contents")
        changed=m.tally(keypath,self.ballots,kd)
        self.assertTrue(changed["complete"])
        self.assertEqual(changed["case_wins"],12)
        self.assertTrue(changed["panel_numerical_threshold"])
        self.assertFalse(changed["retained_packet_hashes_verified"])
        self.assertEqual(changed["retained_packet_hashes"]["matching_files"],143)
        self.assertEqual(changed["retained_packet_hashes"]["mismatched_files"],1)
        self.assertFalse(changed["human_panel_preference_threshold_passed"])
        self.assertFalse(changed["preference_threshold_passed"])
        a.unlink()
        missing=m.tally(keypath,self.ballots,kd)
        self.assertTrue(missing["panel_numerical_threshold"])
        self.assertEqual(missing["retained_packet_hashes"]["missing_or_unreadable"],1)
        self.assertFalse(missing["human_panel_preference_threshold_passed"])
        a.write_bytes(original)
        self.assertTrue(m.tally(keypath,self.ballots,kd)["human_panel_preference_threshold_passed"])
        # Historical seal lacking exact playback map can retain arithmetic
        # but cannot provide new evidence of the files actually assigned.
        del key["playback"]
        keypath.write_text(json.dumps(key),encoding="utf-8")
        legacy=m.tally(keypath,self.ballots,m.digest(key))
        self.assertTrue(legacy["panel_numerical_threshold"])
        self.assertFalse(legacy["retained_packet_hashes_verified"])
        self.assertEqual(legacy["retained_packet_hashes"]["status"],
                         "sealed playback hash inventory missing or invalid")
        self.assertFalse(legacy["human_panel_preference_threshold_passed"])

    def test_retained_page_mutation_blocks_blind_claim_with_valid_media_and_ballots(self):
        # Synthetic panel bookkeeping and actual generated HTML pages;
        # no actual reviewer or media used.
        self.crossed(m.PANEL)
        token,frozen=self.frozen();self.masters(frozen)
        kd=self.simulated_pack(token)
        key=self.vote("ai")
        keypath=self.out/"private.json"
        clean=m.tally(keypath,self.ballots,kd)
        self.assertTrue(clean["retained_packet_pages_verified"])
        self.assertEqual(clean["retained_packet_page_hashes"]["matching_pages"],72)
        self.assertTrue(clean["human_panel_preference_threshold_passed"])
        code,other=tuple(key["assignments"])[:2]
        a=key["assignments"][code]
        page=self.out/code/"index.html"
        contents=page.read_bytes()
        self.assertEqual(m.filehash(page),key["packet_pages"]["hashes"][code])
        self.assertNotIn(a["reviewer"].encode(),contents)
        # Keep the correct code and all A/B bytes, but reveal an author
        # or replace the frozen brief in the actual retained page.
        for change in (contents+f'<p>Entry A is {a["order"]["A"]}</p>'.encode(),
                       contents.replace(f'Brief {int(a["case"][4:])}'.encode(),b'Unrelated task')):
            self.assertNotEqual(change,contents)
            page.write_bytes(change)
            report=m.tally(keypath,self.ballots,kd)
            self.assertTrue(report["complete"])
            self.assertTrue(report["retained_packet_hashes_verified"])
            self.assertTrue(report["anonymous_ballot_binding_recorded"])
            self.assertEqual(report["case_wins"],12)
            self.assertTrue(report["panel_numerical_threshold"])
            self.assertFalse(report["retained_packet_pages_verified"])
            self.assertEqual(report["retained_packet_page_hashes"]["matching_pages"],71)
            self.assertEqual(report["retained_packet_page_hashes"]["mismatched_pages"],1)
            self.assertFalse(report["human_panel_preference_threshold_passed"])
            self.assertFalse(report["preference_threshold_passed"])
        # A wrong packet page is not the right assigned brief/code merely
        # because its filename is index.html and A/B media still match.
        shutil.copyfile(self.out/other/"index.html",page)
        self.assertFalse(m.tally(keypath,self.ballots,kd)["retained_packet_pages_verified"])
        page.unlink()
        missing=m.tally(keypath,self.ballots,kd)
        self.assertEqual(missing["retained_packet_page_hashes"]["missing_or_unreadable"],1)
        self.assertTrue(missing["panel_numerical_threshold"])
        self.assertFalse(missing["human_panel_preference_threshold_passed"])
        page.write_bytes(contents)
        restored=m.tally(keypath,self.ballots,kd)
        self.assertTrue(restored["retained_packet_pages_verified"])
        self.assertTrue(restored["human_panel_preference_threshold_passed"])
        # Historical inventory absence cannot authorize a new claim even
        # though the original numerical results remain reproducible.
        pages=key.pop("packet_pages")
        keypath.write_text(json.dumps(key),encoding="utf-8")
        legacy=m.tally(keypath,self.ballots,m.digest(key))
        self.assertTrue(legacy["panel_numerical_threshold"])
        self.assertFalse(legacy["retained_packet_pages_verified"])
        self.assertFalse(legacy["human_panel_preference_threshold_passed"])
        key["packet_pages"]=pages
        pages["hashes"][code]=pages["hashes"][other]
        keypath.write_text(json.dumps(key),encoding="utf-8")
        duplicate=m.tally(keypath,self.ballots,m.digest(key))
        self.assertEqual(duplicate["retained_packet_page_hashes"]["status"],
                         "sealed presentation page inventory repeats a page")
        self.assertFalse(duplicate["human_panel_preference_threshold_passed"])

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

    def test_real_retained_silent_packet_copies_detect_mutation_rename_and_swap(self):
        if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
            self.skipTest("FFmpeg/ffprobe unavailable")
        self.prepare()
        token,frozen=self.frozen()
        self.masters(frozen,real=True)
        kd=m.pack(self.study,self.out,token)
        key=self.vote("tie")
        cases=key["frozen"]["protocol"]["cases"]
        self.assertEqual(len(cases),1)
        keypath=self.out/"private.json"
        report=m.tally(keypath,self.ballots,kd)
        self.assertTrue(report["retained_packet_hashes_verified"])
        self.assertEqual(report["retained_packet_hashes"]["matching_files"],4)
        code,other=tuple(key["assignments"])
        a=self.out/code/"A.mp4";b=self.out/code/"B.mp4"
        m.media_check(a,cases[0]);m.media_check(b,cases[0])
        label=key["assignments"][code]["order"]["A"]
        donor_side=next(side for side,l in key["assignments"][other]["order"].items() if l==label)
        donor=self.out/other/(donor_side+".mp4")
        # A legitimate separate copy from the correct counterpart is valid.
        self.assertEqual(m.filehash(a),m.filehash(donor))
        a.unlink();shutil.copyfile(donor,a)
        self.assertTrue(m.tally(keypath,self.ballots,kd)["retained_packet_hashes_verified"])
        # A real silent file's bytes are changed; no need to re-encode or
        # decode audio again to detect the sealed byte-hash mismatch.
        with a.open("ab") as out:out.write(b"changed fixture trailing bytes")
        report=m.tally(keypath,self.ballots,kd)
        self.assertFalse(report["retained_packet_hashes_verified"])
        self.assertEqual(report["retained_packet_hashes"]["mismatched_files"],1)
        shutil.copyfile(donor,a)
        renamed=a.with_name("old-A.mp4")
        a.rename(renamed)
        report=m.tally(keypath,self.ballots,kd)
        self.assertEqual(report["retained_packet_hashes"]["missing_or_unreadable"],1)
        self.assertFalse(report["retained_packet_hashes_verified"])
        renamed.rename(a)
        a.rename(renamed);b.rename(a);renamed.rename(b)
        report=m.tally(keypath,self.ballots,kd)
        self.assertEqual(report["retained_packet_hashes"]["mismatched_files"],2)
        self.assertFalse(report["retained_packet_hashes_verified"])
        b.rename(renamed);a.rename(b);renamed.rename(a)
        report=m.tally(keypath,self.ballots,kd)
        self.assertTrue(report["retained_packet_hashes_verified"])
        self.assertEqual(report["retained_packet_hashes"]["matching_files"],4)
        self.assertEqual(report["presentation_choice_counts"],{"A":0,"B":0,"tie":2})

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
        self.assertTrue(report["decoded_source_identity_recorded"])
        # Reconstruct a synthetic earlier protocol with no source inventory.
        original_source=key["frozen"].pop("source_identity")
        key["preregistered"]=m.digest(key["frozen"])
        (self.out/"private.json").write_text(json.dumps(key),encoding="utf-8")
        legacy=m.tally(self.out/"private.json",self.ballots,m.digest(key))
        self.assertTrue(legacy["panel_numerical_threshold"])
        self.assertFalse(legacy["decoded_source_identity_recorded"])
        self.assertFalse(legacy["human_panel_preference_threshold_passed"])
        key["frozen"]["source_identity"]=original_source
        key["preregistered"]=m.digest(key["frozen"])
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
