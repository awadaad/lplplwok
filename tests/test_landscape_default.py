"""Private offline format routing; actual silent 1080p writer/decode controls."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch


class FormatPolicyTests(unittest.TestCase):
    def setUp(self):
        import editor_ai as e
        self.e=e
        self.enterContext(patch.multiple(e,W=1920,H=1080))

    def test_explicit_and_auto_template_geometry(self):
        e=self.e
        self.assertEqual(e.DEFAULTS["format"],"landscape")
        self.assertEqual(e.FORMATS,{"landscape":(1920,1080),"vertical":(1080,1920)})
        portrait=dict(w=1080,h=1920,shots=[])
        for options,t,expected in (
                ({},None,"landscape"),
                ({"format":"auto"},None,"landscape"),
                ({"format":"auto"},portrait,"landscape"),
                ({"template":"p"},portrait,"landscape"),
                ({"format":"landscape","template":"p"},portrait,"landscape"),
                ({"format":"vertical","template":"l"},dict(w=1920,h=1080,shots=[]),"vertical"),
                ({"format":"auto","template":"p"},portrait,"vertical"),
                ({"format":"auto","template":"s"},dict(w=600,h=600,shots=[]),"landscape"),
                ({"format":"auto","template":"p"},dict(w=0,h=1920,shots=[]),"landscape"),
                ({"format":"auto","style_profile":"p"},dict(portrait,generated=True),"landscape"),
                ({"format":"auto","template":"p"},dict(portrait,generated=True),"landscape"),
                ({"format":"invalid"},portrait,"landscape")):
            with self.subTest(options=options,template=t):
                e.set_format("vertical" if expected=="landscape" else "landscape")
                self.assertEqual(e.output_format(options,t),expected)
                if t is not None:
                    e.template_look({},t,options)
                else:
                    e.set_format(e.output_format(options))
                self.assertEqual((e.W,e.H),e.FORMATS[expected])

    def test_one_message_options_and_subject(self):
        e=self.e
        for brief,expected in (
                ("Ada cinematic edit 12s",None),
                ("Ada cinematic vertical edit 12s","vertical"),
                ("Ada edit 12s portrait","vertical"),
                ("Ada edit 12s 9:16","vertical"),
                ("Ada edit 12s 16:9","landscape"),
                ("Ada edit 12s format:auto","auto"),
                ("Ada edit 12s format auto","auto"),
                ("Ada edit 12s format:vertical","vertical"),
                ("Ada edit 12s no vertical","landscape"),
                ("Ada edit 12s vertical no portrait","landscape"),
                ("Ada edit 12s vertical cinematic","vertical"),
                ('Ada edit 12s "portrait" song: Artist - Vertical',None)):
            with self.subTest(brief=brief):
                opts=e.parse_opts(brief)
                self.assertEqual(opts.get("format"),expected)
                self.assertEqual(opts.get("topic"),"Ada")
                self.assertEqual(opts["length"],12)
        name,rest=e.person_from_text("make an edit of Ada 12s format:auto")
        self.assertEqual(name,"Ada")
        self.assertEqual(e.parse_opts(rest)["format"],"auto")
        name,rest=e.person_from_text('subject:"Vertical Band" 12s landscape')
        self.assertEqual(name,"Vertical Band")
        self.assertEqual(e.parse_opts(rest)["format"],"landscape")

    def test_saved_settings_command_and_admission_snapshot(self):
        e=self.e
        b=e.Bot.__new__(e.Bot)
        b.cfg={"owner":1,"chats":{"2":{"format":"vertical"},"3":{"format":"auto"}}}
        b.pending_opts={}
        b.send=Mock()
        b.command_addressed_here=lambda *_: True
        b.saved_recording_key=lambda *_: None
        with patch.object(e,"save_cfg"):
            c=b.chat_cfg(1)
            self.assertEqual(c["format"],"landscape")
            self.assertEqual(b.chat_cfg(2)["format"],"vertical")
            self.assertEqual(b.chat_cfg(3)["format"],"auto")
            b.command(1,c,"/format")
            self.assertIn("1920×1080",b.send.call_args.args[1])
            b.command(1,c,"/format vertical")
            self.assertEqual(c["format"],"vertical")
            job=b.build_job(1,[{"kind":"local","path":"synthetic"}],"cinematic edit 12s")
            b.command(1,c,"/format landscape")
            self.assertEqual(c["format"],"landscape")
            self.assertEqual(job["settings_snapshot"]["format"],"vertical")
            opts=dict(job["settings_snapshot"]);opts.update(e.parse_opts(job["text"]))
            self.assertEqual(e.output_format(opts),"vertical")
            opts.update(e.parse_opts("format:auto"))
            self.assertEqual(e.output_format(opts),"landscape")
            b.command(1,c,"/format sideways")
            self.assertEqual(c["format"],"landscape")
            b.command(1,c,"/format auto")
            self.assertEqual(c["format"],"auto")

    def test_cli_explicit_and_default_format(self):
        e=self.e
        with tempfile.TemporaryDirectory() as d, patch.multiple(e,WORK=Path(d),
                disable_quickedit=Mock(),prune_work=Mock(),bootstrap_reference_knowledge=Mock(),
                make_edit=Mock(return_value={})):
            for args,expected in (([],"landscape"),(["--format","vertical"],"vertical"),
                                   (["--format","auto"],"auto")):
                with patch("sys.argv",["editor_ai.py","synthetic.mp4"]+args):
                    self.assertEqual(e.main(),0)
                self.assertEqual(e.make_edit.call_args.args[1]["format"],expected)


class ActualSilentFormatTests(unittest.TestCase):
    def test_landscape_default_and_explicit_portrait_decoded_60fps(self):
        from studio import competition
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            source=root/"source.mp4"
            # Authored moving picture only, no source audio and no network.
            subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","lavfi","-i",
                "testsrc2=size=480x270:rate=60","-t","6","-c:v","libx264","-threads","1",
                "-an",str(source)],check=True)
            self.assertFalse(e.media_info(str(source))["has_audio"])
            def planner(ans,style,length,music,rng,dialogue):
                self.assertIsNone(music)
                return ([e.shot(0,.35,1.5,t0=0.,look="none",no_track=True),
                         e.shot(0,3.2,1.5,t0=1.5,look="none",no_track=True)],[])
            actual_style=e.make_style
            def style(*args,**kwargs):
                result=actual_style(*args,**kwargs)
                result.update(looks=False,grade=False,sharpen=0.,contrast=1.,sat=1.,
                              grain=0.,vignette=False,glow=0.,end_card=False,loop=True)
                return result
            with patch.multiple(e,W=1920,H=1080,FPS=60,_ENC="libx264",AI_MODE="off",
                                 CACHE=root,DATA=root,OUT_DIR=root,
                                 face_detector=Mock(return_value=None),person_segmenter=Mock(return_value=None),
                                 person_size=Mock(return_value=None),vision_describe=Mock(return_value=None),
                                 aesthetic_scores=Mock(return_value=None),transcribe=Mock(return_value=([],[],None)),
                                 automatic_music=Mock(side_effect=AssertionError("unexpected soundtrack")),
                                 choose_edit_style=Mock(return_value="fixture"),make_style=Mock(side_effect=style),
                                 plan_montage=Mock(side_effect=planner),review_edit=Mock(return_value={}),
                                 enforce_identity=Mock(),WATERMARK=""), \
                 patch.dict(e.AI,{"ok":False}),patch.dict(e.AUDIO_EXTRAS), \
                 patch.dict(os.environ,EDITOR_SCENES="off",EDITOR_RIFE="off",EDITOR_REPAIR="0"):
                sizes=[]; hashes=[]
                for name,options,expected in (("default",{},(1920,1080)),
                                              ("portrait",{"format":"vertical"},(1080,1920))):
                    result=e.render_candidate([str(source)],dict(ai=False,original=True,automusic=False,
                        inspire=False,mode="montage",length=3.,pace="normal",sfx=False,
                        captions=False,preview=False,**options),None,root/f"work-{name}",out_path=root/f"{name}.mp4")
                    # Independently inspect exact encoded native geometry and frame clock.
                    import json
                    probe=json.loads(subprocess.check_output([e.FFPROBE,"-v","error","-select_streams","v:0",
                        "-count_frames","-show_entries","stream=width,height,r_frame_rate,nb_read_frames",
                        "-of","json",str(result["path"])]))["streams"][0]
                    self.assertEqual((probe["width"],probe["height"]),expected)
                    self.assertEqual(probe["r_frame_rate"],"60/1")
                    self.assertEqual(int(probe["nb_read_frames"]),180)
                    self.assertEqual((result["w"],result["h"]),expected)
                    metrics=competition.inspect_render(result)
                    self.assertEqual(metrics["frames"],180)
                    self.assertTrue(metrics["silent"])
                    self.assertTrue(metrics["audio_hash"])
                    sizes.append(expected);hashes.append(metrics["audio_hash"])
                    print("Actual decoded format",name,probe,"silent",metrics["silent"])
                self.assertEqual(hashes[0],hashes[1])
