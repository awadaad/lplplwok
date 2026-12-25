"""Actual silent render/decoder controls; only replacement availability is bounded."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, Mock

import cv2
import numpy as np

import editor_ai as editor
from studio import competition, critic


class RepairPreflightBudgetTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        self.root = Path(self.home.name)
        self.paths = []
        # Five genuinely static, visibly distinct authored source pictures.
        # Distinct geometric textures avoid a trivial same-picture duplicate.
        for i in range(5):
            rng = np.random.default_rng(907+i)
            image = rng.integers(30, 210, (72,128,3), dtype=np.uint8)
            cv2.circle(image,(18+20*i,18+i*5),9+i,(240,240,240),-1)
            still=self.root/f"still-{i}.png"
            self.assertTrue(cv2.imwrite(str(still),image))
            path=self.root/f"static-{i}.mp4"
            subprocess.check_call([editor.FFMPEG,"-v","error","-nostdin","-y","-loop","1",
                "-framerate","30","-i",str(still),"-t","6","-an","-c:v","libx264",
                "-threads","1","-pix_fmt","yuv420p",str(path)])
            self.paths.append(str(path))
        path=self.root/"moving.mp4"
        subprocess.check_call([editor.FFMPEG,"-v","error","-nostdin","-y","-f","lavfi","-i",
            "testsrc2=size=128x72:rate=30","-t","6","-an","-c:v","libx264",
            "-threads","1","-pix_fmt","yuv420p",str(path)])
        self.paths.append(str(path))
        self.assertTrue(all(not editor.media_info(p)["has_audio"] for p in self.paths))

    def run_render(self, label):
        actual_style=editor.make_style
        actual_replace=editor.replace_moment
        actual_render=editor.render
        actual_qc=editor.qc_render
        replacements=[]
        rendered_qc=[]
        decoded_checks=[]
        messages=[]
        def style(*args,**kw):
            result=actual_style(*args,**kw)
            result.update(looks=False,grade=False,sharpen=0.,contrast=1.,sat=1.,
                          grain=0.,vignette=False,glow=0.,end_card=False,loop=True)
            return result
        def planner(ans,style,length,music,rng,dialogue):
            self.assertIsNone(music)
            if label=="all-unavailable":
                # Fifteen actual static shots; no overlap of each source's
                # three 1.5s windows. Exercise proposal ceiling with no renders.
                plan=[editor.shot(i%5,.2+1.7*(i//5),1.5,t0=i*1.5,
                                  look="none",zoom="static",zi=0.0,no_track=True) for i in range(15)]
            else:
                plan=[editor.shot(i,.5 if i<5 else 3.2,1.5,t0=i*1.5,
                                  look="none",zoom="static",zi=0.0,no_track=True) for i in range(6)]
            if label=="later":
                style["_story"]=dict(status="directed",anchors=dict(
                    hook=dict(source=0,at=.95),resolution=dict(source=5,at=3.85)))
                plan[0].update(story_phase="hook",story_target=dict(source=0,at=.95))
                plan[5].update(story_phase="resolution",story_target=dict(source=5,at=3.85))
            return plan,[]
        def replacement(p,ans,plan,*args,**kw):
            si=p["src"]
            if label=="later":
                # Controlled eligible-source restrictions, but actual source
                # window search, analysis, render and QC stay in production.
                kw["avoid_src"]=tuple(range(len(ans))) if si<4 else tuple(range(5))
            elif label=="all-unavailable":
                kw["avoid_src"]=tuple(range(len(ans)))
            else:
                # A different static window can pass input eligibility but
                # must fail actual decoded improvement. Exercise four real trials.
                kw["avoid_src"]=tuple(i for i in range(len(ans)) if i!=si)
            found=actual_replace(p,ans,plan,*args,**kw)
            replacements.append((si,found,p["src"],p["s"]))
            return found
        def checked(*args,**kw):
            q=actual_qc(*args,**kw)
            rendered_qc.append(q)
            path=args[0]
            audio=competition.decode_audio(path)
            frames=competition.decode_video(str(path))
            decoded_checks.append(dict(master_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                audio_hash=hashlib.sha256(audio).hexdigest(),
                frames=len(frames)//(96*54),silent=bool(np.all(np.abs(np.frombuffer(audio,"<f4"))<1e-5))))
            return q
        with patch.multiple(editor,W=128,H=72,FPS=30,_ENC="libx264",AI_MODE="off",
                set_format=Mock(),CACHE=self.root,DATA=self.root,OUT_DIR=self.root,
                face_detector=Mock(return_value=None),person_segmenter=Mock(return_value=None),
                person_size=Mock(return_value=None),vision_describe=Mock(return_value=None),
                aesthetic_scores=Mock(return_value=None),transcribe=Mock(return_value=([],[],None)),
                automatic_music=Mock(side_effect=AssertionError("unexpected soundtrack")),
                choose_edit_style=Mock(return_value="fixture"),make_style=Mock(side_effect=style),
                plan_montage=Mock(side_effect=planner),review_edit=Mock(return_value={}),
                enforce_identity=Mock(),WATERMARK=""), \
             patch.dict(editor.AI,{"ok":False}),patch.dict(editor.AUDIO_EXTRAS), \
             patch.dict(os.environ,EDITOR_SCENES="off",EDITOR_RIFE="off",EDITOR_REPAIR="1",
                        EDITOR_AI="off",EDITOR_VISION="off",EDITOR_POSE="off",EDITOR_MATTE="off"), \
             patch.object(editor.director,"trim_static_tail",return_value=None), \
             patch.object(editor,"replace_moment",side_effect=replacement), \
             patch.object(editor,"render",wraps=actual_render) as renders, \
             patch.object(editor,"qc_render",side_effect=checked):
            result=editor.render_candidate(self.paths,dict(ai=False,original=True,automusic=False,
                inspire=False,mode="montage",length=22.5 if label=="all-unavailable" else 9.,pace="normal",sfx=False,
                captions=False,preview=False),lambda text,*a,**kw:messages.append(str(text)),
                self.root/f"work-{label}",out_path=self.root/f"{label}.mp4")
            metrics=competition.inspect_render(result)
        actual_messages=[m for m in messages if "Testing repair render " in m]
        self.assertEqual(len(actual_messages),renders.call_count-1)
        return result,metrics,replacements,rendered_qc,renders.call_count,decoded_checks

    def test_later_viable_repair_still_gets_one_real_render(self):
        result,metrics,proposed,qcs,calls,decoded=self.run_render("later")
        print("PREFLIGHT LATER",dict(proposed=proposed,before=qcs[0]["frozen"],
             after=result["qc"]["frozen"],calls=calls,history=result["shot_repairs"],story=result["story_alignment"]))
        self.assertEqual(qcs[0]["frozen"],[0,1,2,3,4])
        self.assertEqual([x[:2] for x in proposed[:5]],[(0,False),(1,False),(2,False),(3,False),(4,True)])
        self.assertEqual(calls,2)   # initial + only one actual repair render
        self.assertEqual(result["qc"]["frozen"],[0,1,2,3])
        self.assertLess(sum(critic.freeze_lengths(result["qc"]).values()),
                        sum(critic.freeze_lengths(qcs[0]).values()))
        self.assertEqual(result["timeline"][4]["src"],5)
        self.assertLessEqual(result["timeline"][4]["s"]+result["timeline"][4]["span"],
                             result["timeline"][5]["s"])
        self.assertEqual(metrics["frames"],270)
        self.assertTrue(metrics["silent"] and result["intentional_silence"])
        self.assertEqual(len(decoded),2)
        self.assertTrue(all(x["frames"]==270 and x["silent"] and x["audio_hash"]==metrics["audio_hash"]
                            for x in decoded))
        self.assertNotEqual(decoded[0]["master_sha256"],decoded[1]["master_sha256"])
        self.assertEqual(hashlib.sha256(Path(result["path"]).read_bytes()).hexdigest(),decoded[1]["master_sha256"])
        self.assertTrue(all(x["retained"] and x["source_time_retained"] for x in result["story_alignment"]))
        self.assertEqual([(x["output_frame"],x["source_sample_s"]) for x in result["story_before_repair"]],
                         [(x["output_frame"],x["source_sample_s"]) for x in result["story_alignment"]])
        self.assertTrue(editor.director.preserves_story(result["story_before_repair"],result["story_alignment"]))
        self.assertEqual(sum(r["render_attempted"] for r in result["shot_repairs"]),1)
        self.assertTrue(result["shot_repairs"][-1]["accepted"])
        self.assertFalse(any(result["qc"].get(k,[]) for k in ("black","flashcut","repeat","soft")))

    def test_four_actual_failed_repairs_still_hard_cap(self):
        result,metrics,proposed,qcs,calls,decoded=self.run_render("cap")
        print("PREFLIGHT CAP",dict(proposed=proposed,before=qcs[0]["frozen"],
             after=result["qc"]["frozen"],calls=calls,history=result["shot_repairs"]))
        self.assertEqual(qcs[0]["frozen"],[0,1,2,3,4])
        self.assertEqual(calls,5)  # initial master + four actual attempted repairs
        self.assertEqual(sum(r["render_attempted"] for r in result["shot_repairs"]),4)
        self.assertFalse(any(r["accepted"] for r in result["shot_repairs"]))
        self.assertEqual(result["qc"]["frozen"],qcs[0]["frozen"])
        self.assertEqual(metrics["frames"],270)
        self.assertTrue(metrics["silent"] and result["intentional_silence"])
        self.assertEqual(len(decoded),5)
        self.assertTrue(all(x["frames"]==270 and x["silent"] and x["audio_hash"]==metrics["audio_hash"]
                            for x in decoded))
        self.assertEqual(hashlib.sha256(Path(result["path"]).read_bytes()).hexdigest(),decoded[0]["master_sha256"])

    def test_twelve_preflights_hard_cap_when_more_defects_and_no_viable_window(self):
        result,metrics,proposed,qcs,calls,decoded=self.run_render("all-unavailable")
        print("PREFLIGHT PROPOSAL CAP",dict(frozen=qcs[0]["frozen"],calls=calls,
              proposals=len(proposed),history=len(result["shot_repairs"])))
        self.assertGreater(len(qcs[0]["frozen"]),12)
        self.assertEqual(len(proposed),12)
        self.assertEqual(len(result["shot_repairs"]),12)
        self.assertTrue(all(not r["render_attempted"] for r in result["shot_repairs"]))
        self.assertEqual(calls,1)
        self.assertEqual(result["qc"]["frozen"],qcs[0]["frozen"])
        self.assertEqual(len(decoded),1)
        self.assertEqual(hashlib.sha256(Path(result["path"]).read_bytes()).hexdigest(),decoded[0]["master_sha256"])
        self.assertTrue(metrics["silent"] and result["intentional_silence"])


if __name__=="__main__":unittest.main()
