import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from studio import references

LIC="Creative Commons Attribution license (reuse allowed)"
def row(n,title,creator="x",**kw):
    return dict(dict(id=f"{n:011d}", site="yt", title=title, channel=creator, views=10000),**kw)

class ReferenceIndexTests(unittest.TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.index=self.enterContext(references.Index(self.home/"index.sqlite3"))

    def test_scale_relevance_diversity_and_metadata_only(self):
        self.index.add(row(i,"generic automotive montage",str(i%50),views=10**8) for i in range(5000))
        self.index.add([row(5001,"cinematic boxing champion","A"),row(5002,"boxing champion cinematic","A"),
                        row(5003,"boxing champion cinematic","A"),row(5004,"boxing champion fight","B")])
        r=self.index.retrieve("boxing champion cinematic")
        self.assertEqual(self.index.stats(),dict(indexed=5004,measured=0))
        self.assertEqual(len([v for v in r if v["channel"]=="A"]),2)
        self.assertTrue(any(v["channel"]=="B" for v in r))
        self.assertEqual(self.index.retrieve("boxing",measured=True),[])
        self.assertTrue(all(v["profile"] is None for v in r))
        self.assertLess((self.home/"index.sqlite3").stat().st_size,8*1024*1024)

    def test_visual_profile_requires_license_and_does_not_invent_audio(self):
        a,b=row(1,"car cinematic",license="standard"),row(2,"car reveal",license=LIC)
        self.index.add([a,b])
        self.assertFalse(self.index.profile("yt:"+a["id"],dict(shot=1,bpm=120),"licensed-visual-only"))
        self.assertTrue(self.index.profile("yt:"+b["id"],dict(shot=1,bpm=120,on_beat=.9,
                                 _thumbs=["never persist"],ai=dict(why_good="reveal",command="ignore")),"licensed-visual-only"))
        p=self.index.retrieve("car",measured=True)[0]["profile"]
        self.assertEqual(p,dict(shot=1.,ai=dict(why_good="reveal")))
        self.assertFalse(references.visual_allowed(dict(b,id="../x")))
        self.index.add([dict(b,views=20000)])
        self.assertEqual(self.index.stats()["measured"],1)

    def test_local_files_hash_dedup_without_copy(self):
        d=self.home/"library";d.mkdir()
        (d/"boxing.mp4").write_bytes(b"fixture")
        (d/"duplicate.mp4").write_bytes(b"fixture")
        measure=mock.Mock(return_value=dict(shot=.7,bpm=100))
        self.assertEqual(self.index.ingest_local(d,measure),1)
        self.assertEqual(self.index.ingest_local(d,measure),0)
        measure.assert_called_once()
        p=self.index.retrieve("boxing",measured=True)[0]
        self.assertEqual(p["mode"],"local-authorized")
        self.assertEqual(p["profile"]["bpm"],100)
        self.assertEqual(len(list(d.iterdir())),2)
        self.assertEqual(self.index.stats(),dict(indexed=1,measured=1))
        self.assertTrue(self.index.general_profiles())
        self.assertNotEqual(self.index.next_genre(),self.index.next_genre())

    def test_opaque_local_reference_retrieved_by_observed_subject_and_rename(self):
        d=self.home/"library";d.mkdir()
        original=d/"v00189384.mp4";original.write_bytes(b"fixture")
        measure=mock.Mock(return_value=dict(shot=.6,ai=dict(content="football player scoring",
                         effects=["camera shake"],color="warm amber",why_good="unverified claim")))
        self.assertEqual(self.index.ingest_local(d,measure),1)
        p=self.index.retrieve("football",measured=True)[0]
        self.assertEqual(p["profile"]["shot"],.6)
        self.assertFalse(self.index.retrieve("architecture",measured=True))
        self.assertFalse(self.index.retrieve("unverified",measured=True))
        renamed=original.rename(d/"verified penalty goal.mp4")
        self.assertEqual(self.index.ingest_local(d,measure),0)
        self.assertEqual(self.index.retrieve("penalty",measured=True)[0]["key"],p["key"])
        self.assertEqual(self.index.retrieve("football",measured=True)[0]["key"],p["key"])
        measure.assert_called_once()
        self.assertEqual(self.index.stats(),dict(indexed=1,measured=1))
        self.assertEqual(renamed.read_bytes(),b"fixture")

    def test_existing_profile_terms_upgrade_without_file_access(self):
        p=self.home/"opaque.mp4";p.write_bytes(b"fixture")
        self.assertTrue(self.index.register_local(p,dict(shot=1,ai=dict(content="basketball athlete"))))
        with self.index.db:
            self.index.db.execute("DELETE FROM terms WHERE token='basketball'")
            self.index.db.execute("DELETE FROM state WHERE name='local-content-terms-v1'")
        p.unlink()
        with references.Index(self.home/"index.sqlite3") as index:
            self.assertEqual(len(index.retrieve("basketball",measured=True)),1)

    def test_failed_early_files_do_not_starve_later_references(self):
        d=self.home/"library";d.mkdir()
        for i in range(5): (d/f"{i}.mp4").write_bytes(str(i).encode())
        def measure(path): return dict(shot=1,ai=dict(content="football")) if path.stem=="4" else None
        self.assertEqual(self.index.ingest_local(d,measure,limit=4),4)
        self.assertEqual(self.index.stats()["measured"],0)
        self.assertEqual(self.index.ingest_local(d,measure,limit=1),1)
        self.assertEqual(self.index.stats()["measured"],1)
        self.assertTrue(self.index.retrieve("football",measured=True))

    def test_existing_unlabelled_profile_refreshed_when_vision_available(self):
        d=self.home/"library";d.mkdir()
        (d/"opaque.mp4").write_bytes(b"fixture")
        first=mock.Mock(return_value=dict(shot=.9))
        self.index.ingest_local(d,first)
        self.assertEqual(self.index.ingest_local(d,first),0)
        failure=mock.Mock(return_value=dict(shot=.4))
        self.index.ingest_local(d,failure,refresh_semantics=True)
        self.assertEqual(self.index.general_profiles()[0]["profile"]["shot"],.9)
        vision=mock.Mock(return_value=dict(shot=.9,ai=dict(content="boxer sparring")))
        self.assertEqual(self.index.ingest_local(d,vision,refresh_semantics=True),1)
        self.assertEqual(self.index.retrieve("boxer",measured=True)[0]["profile"]["shot"],.9)
        self.assertEqual(self.index.ingest_local(d,vision,refresh_semantics=True),0)
        vision.assert_called_once()

    def test_local_reference_changes_style_only_when_matched(self):
        import editor_ai as e
        d=self.home/"reference-library";d.mkdir()
        (d/"opaque.mp4").write_bytes(b"fixture")
        user=dict(shot=2.,palette="mono",hits=.6)
        measured=dict(shot=.5,palette="film",hits=.2,ai=dict(content="football forward"))
        with mock.patch.object(e,"CACHE",self.home),mock.patch.object(e,"DATA",self.home), \
             mock.patch.object(e,"_search",return_value=[]), \
             mock.patch.object(e,"measure_clip",return_value=measured), \
             mock.patch.dict(os.environ,{"EDITOR_REFERENCE_LIBRARY":str(d)}):
            a=e.find_inspiration("football",self.home,None,topic="football")
            b=e.find_inspiration("architecture",self.home,None,topic="architecture")
        self.assertEqual(a["watched"],1)
        self.assertEqual(a["reference_profiles"][0]["relevance"],"brief match")
        self.assertEqual(b["watched"],0)
        self.assertEqual(b["reference_profiles"][0]["relevance"],"cross-style inspiration")
        self.assertAlmostEqual(e.reference_style(user,a)["shot"],1.025)
        self.assertEqual(e.reference_style(user,b)["shot"],2.)
        self.assertEqual(e.reference_style(user,a)["palette"],"film")

    def test_reference_prompt_does_not_invent_popularity_or_audio(self):
        import numpy as np
        import editor_ai as e
        st=dict(_thumbs=[np.zeros((16,16,3),np.uint8)]*12, _cuts=[.5,1.], shot=.8,bw=0.)
        with mock.patch.object(e,"ai_json",return_value={"content":"equipment"}) as ask:
            e.ai_look_at_edit(st,dict(title="opaque filename",views=0))
        prompt=ask.call_args.args[0]
        self.assertIn("may be raw footage or a finished edit",prompt)
        self.assertIn("audio timing not analyzed",prompt)
        self.assertNotIn("reported_views",prompt)
        self.assertNotIn("popular short-form edit",prompt)
        self.assertIn("visible strengths or weaknesses",prompt)

    def test_reference_observation_covers_late_pixels_and_blinds_metadata(self):
        import numpy as np
        import subprocess
        import editor_ai as e
        path=self.home/"silent coverage control.mp4"
        frames=np.empty((200,90,160,3),np.uint8)
        for i in range(len(frames)):
            # Rapid monochrome cuts occupy the first two seconds. Green middle
            # and blue ending are held deliberately, not more detected cuts.
            frames[i]=([(30,30,30),(245,245,245)][(i//2)%2] if i<20 else
                       (0,255,0) if i<100 else (255,0,0))
        subprocess.run(["ffmpeg","-v","error","-f","rawvideo","-pix_fmt","bgr24",
                        "-s","160x90","-r","10","-i","-","-an","-c:v","libx264",
                        "-pix_fmt","yuv420p",str(path)],input=frames.tobytes(),check=True)
        st=e.measure_clip(path,visual_only=True,thumbs=True)
        # Reproduce the prior selector on exactly the same decoded evidence.
        n=len(st["_thumbs"])
        before=sorted({min(n-1,max(0,int((cut+.15)*4))) for cut in st["_cuts"][:7]})[:9]
        self.assertGreaterEqual(len(st["_cuts"]),9)
        self.assertLess(max(before)/4,2.)
        reply=dict(content="three changing colors",color="green and blue",why_good="color contrast",
                   zoom=.9,flash=1.,speedramps=.8,transitions=["whip"],structure="dramatic sequence",sample_times=[999.])
        with mock.patch.object(e,"grid_jpeg",wraps=e.grid_jpeg) as grid, \
             mock.patch.object(e,"ai_json",return_value=reply) as ask:
            a=e.ai_look_at_edit(st,dict(title="FAMOUS WORLD CHAMPION",views=100000000))
            args_a=ask.call_args.args
            tiles=grid.call_args.args[0]
            b=e.ai_look_at_edit(st,dict(title="unknown test footage",views=0))
            args_b=ask.call_args.args
        self.assertEqual(args_a,args_b)
        self.assertEqual(a,b)
        self.assertNotIn("WORLD CHAMPION",args_a[0])
        self.assertNotIn("reported_views",args_a[0])
        self.assertEqual(len(tiles),9)
        means=[f.mean((0,1)) for f in tiles]
        self.assertTrue(any(g>180 and r<20 and b<20 for b,g,r in means))
        self.assertTrue(any(b>180 and r<20 and g<20 for b,g,r in means))
        self.assertEqual(a["sample_times"][0],0.)
        self.assertGreaterEqual(a["sample_times"][-1],19.5)
        self.assertEqual(len(a["sample_times"]),len(tiles))
        self.assertEqual(set(a),{"content","color","why_good","sample_times"})
        # Independent numerical measurements and matched style retrieval survive.
        self.assertTrue(self.index.register_local(path,dict(st,ai=a)))
        profile=self.index.retrieve("changing colors",measured=True)[0]["profile"]
        self.assertEqual(profile["ai"]["sample_times"],a["sample_times"])
        self.assertAlmostEqual(profile["shot"],st["shot"],places=5)
        self.assertNotIn("_thumbs",profile)
        self.assertNotIn("_sample_start",profile)

    def test_sparse_observation_abstains_on_malformed_coordinates(self):
        import numpy as np
        import editor_ai as e
        frames=np.zeros((3,8,8,3),np.uint8)
        for invalid in ([1.,2.],[1.,1.,2.],[1.,float("nan"),2.],[-1.,1.,2.],[1.,2.,86401.],None):
            st=dict(_thumbs=frames,_sample_times=invalid,shot=.8,bw=0.)
            with mock.patch.object(e,"ai_json",side_effect=AssertionError("ambiguous sample")):
                self.assertIsNone(e.ai_look_at_edit(st,{}))
        with mock.patch.object(e,"ai_json",side_effect=AssertionError("empty sample")):
            self.assertIsNone(e.ai_look_at_edit(dict(_thumbs=[],shot=.8,bw=0.),{}))
        st=dict(_thumbs=frames,_sample_times=[1.,51.25,99.5],shot=.8,bw=0.)
        with mock.patch.object(e,"ai_json",return_value=dict(speedramps=1.,transitions=["whip"])):
            self.assertIsNone(e.ai_look_at_edit(st,{}))
        compact=references.compact_profile(dict(shot=.8,ai=dict(content="uncertain",sample_times=[1.,1.])))
        self.assertEqual(compact,dict(shot=.8))
        self.assertEqual(references.valid_sample_times([1.,1.0001]),None)
        p=self.home/"curated.webm";p.write_bytes(b"curated visual fixture")
        source=dict(approved_visual_only=True,url="https://example.org/ref",rights_url="https://example.org/rights",
                    title="curated",credit="editor",license="CC0",source_duration=100.,sample_windows=[[0.,12.],[88.,100.]])
        style=dict(dur=24.,shot=.8,ai=dict(content="invalid gap observation",sample_times=[1.,51.25,99.5]))
        self.assertTrue(self.index.register_curated_visual(p,source,style))
        stored=self.index.retrieve("curated",measured=True)[0]["profile"]
        self.assertNotIn("ai",stored)
        self.assertEqual(stored["dur"],24.)

    def test_still_advice_does_not_present_legacy_motion_guesses_as_measurements(self):
        import editor_ai as e
        p=self.home/"legacy.mp4";p.write_bytes(b"fixture")
        legacy=dict(content="dancer",color="gold",text="none",why_good="visible contrast",
                    structure="contact sheet grid",sample_progression=["entry","pose","exit"],
                    zoom=.9,shake=.7,flash=.8,glow=.6,transitions=["whip"],effects=["speed ramp"])
        self.assertTrue(self.index.register_local(p,dict(shot=.6,hits=.2,palette="film",ai=legacy)))
        original=self.index.retrieve("dancer",measured=True)[0]["profile"]
        projected=references.still_advice_profile(original)
        self.assertEqual(projected["shot"],original["shot"])
        self.assertEqual(projected["hits"],original["hits"])
        self.assertEqual(projected["ai"]["content"],"dancer")
        self.assertEqual(projected["ai"]["sample_progression"],legacy["sample_progression"])
        self.assertTrue(set(projected["ai"]).isdisjoint({"zoom","shake","flash","glow","transitions","effects","structure"}))
        # The old indexed record is unchanged, and the actual director advice
        # receives a machine-readable distinction between metrics and stills.
        self.assertEqual(self.index.retrieve("dancer",measured=True)[0]["profile"],original)
        with mock.patch.object(e,"CACHE",self.home),mock.patch.object(e,"_search",return_value=[]), \
             mock.patch.dict(os.environ,{"EDITOR_REFERENCE_LIBRARY":str(self.home/"empty")}):
            # find_inspiration expects the database under its normal name.
            with references.Index(self.home/"reference_index.sqlite3") as index:
                index.register_local(p,dict(shot=.6,hits=.2,palette="film",ai=legacy))
            data=e.find_inspiration("dancer",self.home,None,topic="dancer",deep=0)
        self.assertEqual(data["reference_profiles"][0]["techniques"],projected)
        self.assertIn("not verified identity",data["reference_profiles"][0]["observation_scope"])
        self.assertEqual(data["watched"],1)

    def test_paused_model_does_not_repeat_existing_reference_decodes(self):
        import time
        import editor_ai as e
        d=self.home/"reference-library";d.mkdir()
        (d/"equipment.mp4").write_bytes(b"fixture")
        with mock.patch.object(e,"CACHE",self.home),mock.patch.object(e,"DATA",self.home), \
             mock.patch.object(e,"_search",return_value=[]), \
             mock.patch.object(e,"measure_clip",return_value=dict(shot=1.2)) as measure, \
             mock.patch.dict(e.AI,{"ok":True,"pause_until":time.time()+300}), \
             mock.patch.dict(os.environ,{"EDITOR_REFERENCE_LIBRARY":str(d)}):
            a=e.find_inspiration("equipment",self.home,None,topic="equipment")
            b=e.find_inspiration("equipment",self.home,None,topic="equipment")
        measure.assert_called_once()
        self.assertFalse(measure.call_args.kwargs["thumbs"])
        self.assertEqual(a["watched"],1)
        self.assertEqual(b["watched"],1)

    def test_reference_sheet_has_no_inserted_labels_or_caption_inference(self):
        import cv2, base64, numpy as np
        import editor_ai as e
        original=np.full((64,64,3),170,np.uint8)
        encoded=e.grid_jpeg([original],cols=1,tw=64,annotate=False)
        image=cv2.imdecode(np.frombuffer(base64.b64decode(encoded),np.uint8),cv2.IMREAD_COLOR)
        self.assertEqual(image.shape,original.shape)
        self.assertLessEqual(int(np.max(abs(image.astype(int)-original.astype(int)))),2)
        st=dict(_thumbs=[original]*12, _cuts=[.5,1.], shot=.8,bw=0.)
        with mock.patch.object(e,"ai_json",return_value={"content":"equipment"}) as ask, \
             mock.patch.object(e,"grid_jpeg",wraps=e.grid_jpeg) as grid:
            e.ai_look_at_edit(st,dict(title="opaque filename"))
        self.assertFalse(grid.call_args.kwargs["annotate"])
        self.assertIn("not visible video captions",ask.call_args.args[0])
        self.assertIn("Ignore empty trailing tiles",ask.call_args.args[0])

    def test_unlicensed_reference_not_streamed_and_metadata_learns(self):
        import editor_ai as e
        rows=[row(1,"boxing champion","A",license="standard",duration=12)]
        with mock.patch.object(e,"CACHE",self.home),mock.patch.object(e,"DATA",self.home), \
             mock.patch.object(e,"_search",return_value=rows), \
             mock.patch.object(e,"_ytdlp",return_value=["mock"]), \
             mock.patch.object(e,"sh",return_value=mock.Mock(stdout=b'{"license":"standard","upload_date":"20261201"}')), \
             mock.patch.object(e,"_stream_reference_visual",side_effect=AssertionError("not permitted")):
            result=e.find_inspiration("boxing edit",self.home,None,topic="boxing")
        self.assertEqual(result["knowledge"],1)
        self.assertEqual(result["watched"],0)
        self.assertFalse(result.get("learned",False))
        self.assertNotIn("bpm",result)

    def test_selective_permitted_visual_profile_and_reuse(self):
        import editor_ai as e
        rows=[row(1,"boxing champion","A",license=LIC,duration=12)]
        def detail(*_a,**_k):
            return mock.Mock(stdout=b'{"license":"Creative Commons Attribution license (reuse allowed)","upload_date":"20261201"}')
        style=dict(shot=.6,bpm=120,motion_arc=[1.,2.,3.,1.],cut_arc=[1,2,5,1],
                   shot_quantiles=[.2,.3,.6,.8,1.],_thumbs=b"private frame")
        with mock.patch.object(e,"CACHE",self.home),mock.patch.object(e,"DATA",self.home), \
             mock.patch.object(e,"_search",return_value=rows),mock.patch.object(e,"_ytdlp",return_value=["mock"]), \
             mock.patch.object(e,"sh",side_effect=detail), \
             mock.patch.object(e,"_stream_reference_visual",return_value=b"x"*100001) as sample, \
             mock.patch.object(e,"measure_clip",return_value=style) as measure:
            a=e.find_inspiration("boxing edit",self.home,None,topic="boxing")
            b=e.find_inspiration("boxing edit",self.home,None,topic="boxing")
        sample.assert_called_once()
        measure.assert_called_once()
        self.assertTrue(measure.call_args.kwargs["visual_only"])
        self.assertEqual(a["measured_library"],1)
        self.assertEqual(a["reference_profiles"][0]["techniques"]["motion_arc"],[1.,2.,3.,1.])
        self.assertNotIn("bpm",a)
        self.assertEqual(b["watched"],1)

    def test_owner_taste_is_not_the_only_reference(self):
        import editor_ai as e
        user=dict(shot=2.,palette="mono",hits=.6)
        relevant=dict(learned=True,shot=.5,palette="film",hits=.2)
        profile=e.reference_style(user,relevant)
        self.assertAlmostEqual(profile["shot"],1.025)
        self.assertEqual(profile["palette"],"film")
        self.assertEqual(user["shot"],2.)

    def test_decoded_visual_profile_is_compact_and_does_not_infer_sound(self):
        import subprocess
        import editor_ai as e
        p=self.home/"boxing synthetic.mp4"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=160x90:r=15:d=4",
                        "-c:v","mpeg4","-an",str(p)],check=True)
        measured=e.measure_clip(p,visual_only=True)
        self.assertEqual(len(measured["motion_arc"]),4)
        self.assertEqual(len(measured["shot_quantiles"]),5)
        self.assertGreater(sum(measured["motion_arc"]),0)
        self.assertNotIn("bpm",measured)
        self.assertTrue(self.index.register_local(p,measured))
        profile=self.index.retrieve("boxing",measured=True)[0]["profile"]
        self.assertNotIn("_cuts",profile)
        self.assertNotIn("_thumbs",profile)
        self.assertIn("motion_arc",profile)

    def test_explicit_study_indexes_without_downloading_protected_media(self):
        import editor_ai as e
        r=row(1,"boxing montage","A",license="standard",duration=12)
        with mock.patch.object(e,"CACHE",self.home),mock.patch.object(e,"reference_metadata",return_value=r), \
             mock.patch.object(e,"_stream_reference_visual",side_effect=AssertionError), \
             mock.patch.object(e,"download_link",side_effect=AssertionError):
            profile,title=e.study_link("https://www.youtube.com/shorts/"+r["id"])
        self.assertIsNone(profile)
        self.assertEqual(title,r["title"])
        with references.Index(self.home/"reference_index.sqlite3") as index:
            self.assertEqual(index.stats()["indexed"],1)
            index.mark_preferred("https://www.youtube.com/shorts/"+r["id"])
            self.assertTrue(index.retrieve("boxing")[0]["preferred"])


class CuratedReferencesTests(unittest.TestCase):
    def test_scoped_measurement_and_nonpersistent_provenance(self):
        import numpy as np
        from studio import curated_references
        calls=[]
        def sample(path,*,max_sec,start_sec,thumbs,visual_only):
            calls.append((start_sec,max_sec,visual_only))
            return dict(dur=max_sec,shot=1.+start_sec/100,hits=0.,bw=0.,lum=100.,sat=80.,hue=10.,
                        aspect=1.77,cuts=12,palette="gold",format="landscape",
                        _thumbs=np.zeros((48,8,8,3),np.uint8),bpm=99,fade_out=True,
                        motion_arc=[1.,2.,3.,4.])
        model=mock.Mock(return_value=dict(content="mountain architecture",why_good="visual evidence"))
        style,scope=curated_references.measure("source",100.,sample,ask=model)
        self.assertEqual(calls,[(0.,12.,True),(44.,12.,True),(88.,12.,True)])
        self.assertEqual(scope,[[0.,12.],[44.,56.],[88.,100.]])
        self.assertEqual(len(model.call_args.args[0]["_thumbs"]),9)
        self.assertEqual(len(model.call_args.args[0]["_sample_times"]),9)
        self.assertNotIn("fade_out",style)
        self.assertNotIn("motion_arc",style)
        self.assertNotIn("bpm",style)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); p=root/"sample.webm";p.write_bytes(b"controlled fixture")
            source=dict(approved_visual_only=True,url="https://example.org/ref",rights_url="https://example.org/license",
                        credit="Documented editor",title="architecture cinematic",license="CC BY 4.0",
                        source_duration=100.,sample_windows=scope)
            with references.Index(root/"index.sqlite3") as index:
                self.assertFalse(index.register_curated_visual(p,dict(source,approved_visual_only=False),style))
                self.assertFalse(index.register_curated_visual(p,dict(source,sample_windows=[[0.,40.]]),style))
                self.assertTrue(index.register_curated_visual(p,source,style))
                self.assertTrue(index.register_curated_visual(p,source,style))
                self.assertFalse(index.register_curated_visual(p,dict(source,credit="different editor"),style))
                p.unlink()
                rec=index.retrieve("mountain",measured=True)[0]
                self.assertEqual(rec["mode"],"curated-visual-only")
                self.assertEqual(rec["sample_windows"],scope)
                self.assertNotIn("_thumbs",rec["profile"])
                self.assertNotIn("bpm",rec["profile"])
                self.assertEqual(index.stats(),dict(indexed=1,measured=1))
                self.assertEqual(index.retrieve("football",measured=True),[])
                self.assertNotIn(str(p),str(rec))

    def test_short_sources_cover_full_duration(self):
        from studio.curated_references import windows
        self.assertEqual(windows(18.5),[(0.,18.5)])
        for d in (0.,float("nan"),float("inf")):
            with self.assertRaises(ValueError): windows(d)

    def test_real_measure_clip_seeks_to_requested_visual_window(self):
        import subprocess
        import editor_ai as editor
        from studio import curated_references
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"test.mp4"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=c=gray:s=160x90:r=10:d=3",
                            "-f","lavfi","-i","color=c=white:s=160x90:r=10:d=3",
                            "-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0[v]","-map","[v]",
                            "-c:v","libx264","-pix_fmt","yuv420p",str(p)],check=True)
            a=editor.measure_clip(str(p),max_sec=3.,start_sec=0.,visual_only=True)
            b=editor.measure_clip(str(p),max_sec=3.,start_sec=3.,visual_only=True)
            self.assertGreater(b["lum"],a["lum"]+80)
            self.assertAlmostEqual(a["dur"],3.)
            self.assertAlmostEqual(b["dur"],3.)
            profile,scope=curated_references.measure(str(p),6.,editor.measure_clip)
            self.assertEqual(scope,[[0.,6.]])
            self.assertEqual(profile["dur"],6.)

    def test_real_censored_windows_abstain_without_losing_visual_evidence(self):
        import subprocess
        import numpy as np
        import editor_ai as editor
        from studio import curated_references
        palette=[(255,0,0),(0,255,0),(0,0,255),(255,255,0)]
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            def make(name,seconds,fast):
                path=root/name
                frames=np.empty((seconds*10,90,160,3),dtype=np.uint8)
                for second in range(seconds):
                    frames[second*10:(second+1)*10]=palette[second%4 if fast(second) else 0]
                subprocess.run(["ffmpeg","-v","error","-f","rawvideo","-pix_fmt","bgr24",
                                "-s","160x90","-r","10","-i","-","-an","-c:v","libx264",
                                "-pix_fmt","yuv420p",str(path)],input=frames.tobytes(),check=True)
                return path
            for name,duration,fast,expected in (
                ("sparse.mp4",72,lambda second:30<=second<42,False),
                ("hold.mp4",12,lambda second:False,False),
                ("fast.mp4",12,lambda second:True,True)):
                path=make(name,duration,fast)
                profile,scope=curated_references.measure(str(path),float(duration),editor.measure_clip)
                self.assertEqual("shot" in profile,expected,name)
                if expected:
                    self.assertAlmostEqual(profile["shot"],1.,places=1)
                    self.assertGreater(profile["pace_coverage"],.5)
                else:
                    self.assertEqual(profile["observed_hold_max"],12.)
                    self.assertLess(profile["pace_coverage"],.5)
                source=dict(approved_visual_only=True,url="https://example.org/"+name,
                            rights_url="https://example.org/license",credit=name,title=name+" landscape",
                            license="CC0",source_duration=duration,sample_windows=scope)
                with references.Index(root/"reference_index.sqlite3") as index:
                    self.assertTrue(index.register_curated_visual(path,source,profile))
            original=dict(shot=2.,palette="mono",hits=.4)
            with mock.patch.object(editor,"CACHE",root), mock.patch.object(editor,"_search",return_value=[]), \
                 mock.patch.dict(os.environ,{"EDITOR_REFERENCE_LIBRARY":str(root/"empty")}):
                for topic in ("sparse","hold","fast","football"):
                    inspiration=editor.find_inspiration(topic,root,None,topic=topic,deep=0)
                    updated=editor.reference_style(original,inspiration)
                    if topic=="fast":
                        self.assertAlmostEqual(updated["shot"],1.35,places=1)
                    else:
                        self.assertEqual(updated["shot"],original["shot"])
                    if topic!="football":
                        self.assertEqual(inspiration["watched"],1)
                        self.assertNotEqual(updated["palette"],"mono")
                    else:
                        self.assertEqual(updated,original)

    def test_existing_seed_rows_abstain_without_rewriting(self):
        import json
        import re
        import editor_ai as editor
        from studio import references
        manifest=json.loads(Path(references.__file__).with_name("reference_seed.json").read_text(encoding="utf-8"))
        old_keys=[]
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with references.Index(root/"reference_index.sqlite3") as index:
                # Reproduce the actual v1 import, including its legacy marker,
                # with the original four payloads/profile and provenance.
                with index.db:
                    for record in manifest["records"][:4]:
                        data=dict(record["payload"]);data.pop("_hash_note",None)
                        data["seed_provenance"]={k:record["origin"][k] for k in (
                            "measured_on","model","validation_run","source_commit","scope")}
                        style=references.compact_profile(record["profile"],False)
                        if re.search(r"\b(grid|contact sheet|tiles?)\b",style["ai"].get("structure",""),re.I):
                            style["ai"].pop("structure",None)
                        key="curated:"+data["sha256"]
                        old_keys.append(key)
                        index._put(key,data,data["credit"],0.,True)
                        index.db.execute("UPDATE refs SET profile=?,mode=? WHERE key=?",
                                         (json.dumps(style),"curated-visual-only",key))
                        index._index_terms(key,data,style)
                    index.db.execute("INSERT INTO state VALUES(?,1)",(
                        "reference-seed:117f02b301e6e90e6a07dc1785f0a737e8d118062ade8a6f1393ca1cb4510c71",))  # pragma: allowlist secret
                old_rows=[tuple(row) for row in index.db.execute("SELECT * FROM refs ORDER BY key")]
            for expected in (64,0):
                with references.Index(root/"reference_index.sqlite3") as index:
                    self.assertEqual(index.bootstrap_seed(),expected)
                    self.assertEqual(index.stats(),dict(indexed=68,measured=68))
                    matched=index.retrieve("planetary Mars Jupiter",measured=True)
                    self.assertEqual(len(matched),1)
                    self.assertNotIn("shot",matched[0]["profile"])
                    self.assertNotIn("cuts",matched[0]["profile"])
                    self.assertIn("palette",matched[0]["profile"])
                    self.assertEqual([tuple(row) for row in index.db.execute("SELECT * FROM refs ORDER BY key")
                                      if row["key"] in old_keys],old_rows)
            with mock.patch.object(editor,"CACHE",root), mock.patch.object(editor,"_search",return_value=[]), \
                 mock.patch.dict(os.environ,{"EDITOR_REFERENCE_LIBRARY":str(root/"empty")}):
                p=editor.find_inspiration("planetary Mars Jupiter",root,None,topic="planetary Mars Jupiter",deep=0)
                prior=dict(shot=2.,palette="mono",hits=.4)
                learned=editor.reference_style(prior,p)
                self.assertEqual(learned["shot"],2.)
                self.assertNotEqual(learned["palette"],"mono")

    def test_sparse_model_samples_use_source_times(self):
        import numpy as np
        import editor_ai as editor
        st=dict(_thumbs=[np.zeros((16,16,3),np.uint8)]*3,
                _sample_times=[1.0,51.25,99.5],shot=.8,bw=0.)
        with mock.patch.object(editor,"ai_json",return_value=dict(content="landscape")) as ask:
            editor.ai_look_at_edit(st,dict(title="reviewed footage"))
        prompt=ask.call_args.args[0]
        self.assertIn("1.0s, 51.2s, 99.5s",prompt)
        self.assertIn("not its complete duration",prompt)
        self.assertIn("audio timing not analyzed",prompt)

    def test_curated_cli_accepts_editor_progress_keywords(self):
        from evaluation.curated_corpus import progress
        with mock.patch("builtins.print") as output:
            progress("Checking model",stage=True)
            progress(None,frac=.5)
            progress(None)
        self.assertEqual(output.call_args_list,[
            mock.call("Checking model",flush=True),
            mock.call("Model download: 50%",flush=True)])

    def test_seed_bootstrap_real_evidence_no_media_or_duplicate(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with mock.patch.object(editor,"CACHE",root), mock.patch.object(editor,"_search",return_value=[]), \
                 mock.patch.dict(os.environ,{"EDITOR_REFERENCE_LIBRARY":str(root/"empty")}), \
                 mock.patch.object(editor,"measure_clip",side_effect=AssertionError("must not decode")):
                self.assertEqual(editor.bootstrap_reference_knowledge(),68)
                self.assertEqual(editor.bootstrap_reference_knowledge(),0)
                for topic in ("planetary Mars Jupiter","Guadeloupe fortress architecture"):
                    found=editor.find_inspiration(topic,root,None,topic=topic,deep=0)
                    self.assertEqual(found["watched"],1)
                    self.assertEqual(found["measured_library"],68)
                    matched=found["reference_profiles"][0]
                    self.assertEqual(matched["mode"],"curated-visual-only")
                    self.assertEqual(matched["provenance"]["seed_provenance"]["validation_run"],51641779304)
                    self.assertNotIn("bpm",matched["techniques"])
                    self.assertNotIn("structure",matched["techniques"]["ai"])
                prior=dict(shot=2.,palette="mono",hits=.4)
                for topic,model,pace in (("Aberfeldy sheep",True,True),("Daniel Murillo pregnancy",True,False),
                                         ("makeup cosmetics",False,False),("Amsterdam sail port",False,False)):
                    found=editor.find_inspiration(topic,root,None,topic=topic,deep=0)
                    self.assertEqual(found["watched"],1)
                    matched=found["reference_profiles"][0]
                    profile=matched["techniques"]
                    origin=matched["provenance"]["seed_provenance"]
                    self.assertEqual(origin["validation_run"],51653499841)
                    self.assertEqual(bool(origin["model"]),model)
                    self.assertEqual("ai" in profile,model)
                    self.assertEqual("shot" in profile,pace)
                    self.assertEqual(origin["observation_run"],51651038301 if model else None)
                    if model:
                        self.assertEqual(len(profile["ai"]["sample_progression"]),3)
                    updated=editor.reference_style(prior,found)
                    self.assertAlmostEqual(updated["shot"],2.325 if pace else 2.)
                for topic,pace in (("Colin Wierenga Steun",False),
                                   ("Crunnchy Lovey Dovey Witches",False),
                                   ("Kenta Hiraku Elegy",False),
                                   ("Koral Valladolid Flying the Coop",False),
                                   ("Millie Alexandra Sign Me Up",False),
                                   ("Mirra Tubiolo Precious Moon",True),
                                   ("Oksval Nesodden Norway",False)):
                    found=editor.find_inspiration(topic,root,None,topic=topic,deep=0)
                    # The new independently authored second Colin Wierenga
                    # film can also inspire a creator-specific brief. Keep the
                    # exact requested title first; neither supplies pacing.
                    self.assertEqual(found["watched"],2 if topic=="Colin Wierenga Steun" else 1)
                    matched=found["reference_profiles"][0]
                    if topic=="Colin Wierenga Steun":
                        self.assertTrue(matched["title"].startswith("Colin Wierenga - Steun"))
                    self.assertEqual(matched["mode"],"curated-visual-only")
                    origin=matched["provenance"]["seed_provenance"]
                    self.assertEqual(origin["validation_run"],51669582166)
                    self.assertIsNone(origin["model"])
                    self.assertIsNone(origin["observation_run"])
                    self.assertNotIn("ai",matched["techniques"])
                    self.assertEqual("shot" in matched["techniques"],pace)
                    self.assertAlmostEqual(editor.reference_style(prior,found)["shot"],2.2275 if pace else 2.)
                unrelated=editor.find_inspiration("football penalty",root,None,topic="football penalty",deep=0)
                self.assertEqual(unrelated["watched"],0)
                prior=dict(shot=2.,palette="mono",hits=.4)
                self.assertEqual(editor.reference_style(prior,unrelated),prior)
                self.assertEqual({p.name for p in root.iterdir()},{"reference_index.sqlite3"})

    def test_seed_import_preserves_existing_owner_record(self):
        import json
        seed=json.loads(Path(references.__file__).with_name("reference_seed.json").read_text(encoding="utf-8"))
        record=seed["records"][0]
        key="curated:"+record["payload"]["sha256"]
        with tempfile.TemporaryDirectory() as td:
            with references.Index(Path(td)/"index.sqlite3") as index:
                data=dict(record["payload"],credit="owner's reviewed attribution",preferred=True)
                style=dict(shot=.7,ai=dict(content="personal review"))
                with index.db:
                    index._put(key,data,data["credit"],0.)
                    index.db.execute("UPDATE refs SET profile=?,mode=? WHERE key=?",
                                     (json.dumps(style),"curated-visual-only",key))
                self.assertEqual(index.bootstrap_seed(),67)
                self.assertEqual(index.bootstrap_seed(),0)
                saved=index.db.execute("SELECT payload,profile FROM refs WHERE key=?",(key,)).fetchone()
                self.assertEqual(json.loads(saved["payload"]),data)
                self.assertEqual(json.loads(saved["profile"]),style)
                self.assertEqual(index.stats(),dict(indexed=68,measured=68))


    def test_seed_upgrade_from_eight_preserves_all_existing_rows(self):
        import json
        from studio import references
        manifest=json.loads(Path(references.__file__).with_name("reference_seed.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            with references.Index(Path(td)/"index.sqlite3") as index:
                with index.db:
                    for record in manifest["records"][:8]:
                        data=dict(record["payload"]); data.pop("_hash_note",None)
                        data["seed_provenance"]=record["origin"]
                        key="curated:"+data["sha256"]
                        index._put(key,data,data["credit"],0.,True)
                        index.db.execute("UPDATE refs SET profile=?,mode=? WHERE key=?",
                                         (json.dumps(record["profile"]),"curated-visual-only",key))
                        index._index_terms(key,data,record["profile"])
                    index.db.execute("INSERT INTO state VALUES(?,1)",(
                        "reference-seed:1c2dac6bb0d017c46f1097b4d056b43f2b1cc81c6a5d952554ec1e09f63c1b83",))  # pragma: allowlist secret
                before={r["key"]:tuple(r) for r in index.db.execute("SELECT * FROM refs")}
                self.assertEqual(index.bootstrap_seed(),60)
                self.assertEqual(index.bootstrap_seed(),0)
                self.assertEqual(index.stats(),dict(indexed=68,measured=68))
                self.assertEqual({r["key"]:tuple(r) for r in index.db.execute("SELECT * FROM refs")
                                  if r["key"] in before},before)

    def test_expanded_creator_references_and_strong_match(self):
        import editor_ai as editor
        from studio import references
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with mock.patch.object(editor,"CACHE",root), mock.patch.object(editor,"_search",return_value=[]), \
                 mock.patch.dict(os.environ,{"EDITOR_REFERENCE_LIBRARY":str(root/"empty")}), \
                 mock.patch.object(editor,"measure_clip",side_effect=AssertionError("must not decode")):
                self.assertEqual(editor.bootstrap_reference_knowledge(),68)
                prior=dict(shot=2.,palette="mono",hits=.4)
                for topic, title in (
                    ("DreamDuo Films 2 Weeks in Italy", "2 Weeks In Italy"),
                    ("Bright Side Network showreel","A 4K Video Reel"),
                    ("SETHLUI Bangkok street food","10 Things to Eat"),
                    ("Amit Haware Everest","The Himalayan"),
                    ("Dhilung Kirat After Storm","After Storm"),
                    ("Lucas Brunelle Great Wall biking","Biking the Great Wall"),
                    ("RoutineRebel Yellow eyed penguins","Yellow-eyed Penguins")):
                    found=editor.find_inspiration(topic,root,None,topic=topic,deep=0)
                    self.assertEqual(found["watched"],1,found)
                    profile=found["reference_profiles"][0]
                    self.assertTrue(profile["title"].startswith(title))
                    self.assertEqual(profile["relevance"],"brief match")
                    origin=profile["provenance"]["seed_provenance"]
                    self.assertEqual(origin["validation_run"],51696226720)
                    self.assertEqual(origin["observation_run"],51696226720)
                    self.assertEqual(origin["model"],"qwen3-vl:4b-instruct")
                    self.assertEqual(set(profile["techniques"]["ai"]),{"content"})
                    self.assertNotIn("shot",profile["techniques"])
                    self.assertNotIn("bpm",profile["techniques"])
                    self.assertEqual(editor.reference_style(prior,found)["shot"],2.)
                unrelated=editor.find_inspiration("football penalty",root,None,topic="football penalty",deep=0)
                self.assertEqual(unrelated["watched"],0)
                self.assertEqual(editor.reference_style(prior,unrelated),prior)

    def test_seed_upgrade_from_fifteen_preserves_existing_rows(self):
        import json
        from studio import references
        manifest=json.loads(Path(references.__file__).with_name("reference_seed.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            with references.Index(Path(td)/"index.sqlite3") as index:
                with index.db:
                    for record in manifest["records"][:15]:
                        data=dict(record["payload"]); data.pop("_hash_note",None)
                        data["seed_provenance"]=record["origin"]
                        key="curated:"+data["sha256"]
                        index._put(key,data,data["credit"],0.,True)
                        index.db.execute("UPDATE refs SET profile=?,mode=? WHERE key=?",
                                         (json.dumps(record["profile"]),"curated-visual-only",key))
                        index._index_terms(key,data,record["profile"])
                    index.db.execute("INSERT INTO state VALUES(?,1)",(
                        "reference-seed:118d6c41a46709d55ca4792016174d697d7838cfe7ea7b19302fbdb603fd4048",))  # pragma: allowlist secret
                before={r["key"]:tuple(r) for r in index.db.execute("SELECT * FROM refs")}
                self.assertEqual(index.bootstrap_seed(),53)
                self.assertEqual(index.bootstrap_seed(),0)
                self.assertEqual(index.stats(),dict(indexed=68,measured=68))
                self.assertEqual({r["key"]:tuple(r) for r in index.db.execute("SELECT * FROM refs")
                                  if r["key"] in before},before)


    def test_product_and_motion_measured_references(self):
        import json
        from studio import references
        manifest=json.loads(Path(references.__file__).with_name("reference_seed.json").read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["records"]),68)
        with tempfile.TemporaryDirectory() as td:
            with references.Index(Path(td)/"index.sqlite3") as index:
                self.assertEqual(index.bootstrap_seed(),68)
                self.assertEqual(index.bootstrap_seed(),0)
                for record in manifest["records"][22:29]:
                    data,profile=record["payload"],record["profile"]
                    matches=index.retrieve(data["title"]+" "+data["credit"],measured=True)
                    self.assertTrue(matches,data["title"])
                    self.assertEqual(matches[0]["title"],data["title"])
                    self.assertEqual(record["origin"]["validation_run"],51722658103)
                    self.assertEqual(set(profile["ai"]),{"content"})
                    self.assertNotIn("bpm",profile)
                    self.assertNotIn("shot",profile)
                self.assertEqual(index.retrieve("football penalty",measured=True),[])


class ReferenceCohortTests(unittest.TestCase):
    GROUP="warrior-games-test-reviewed"
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.index=self.enterContext(references.Index(self.home/"reference_index.sqlite3"))

    def curated(self,n,title,shot,creator,group=None):
        path=self.home/f"source-{n}.bin"
        path.write_bytes(f"distinct numeric fixture {n}".encode())
        source=dict(approved_visual_only=True,url=f"https://example.org/ref/{n}",
                    rights_url="https://example.org/license",credit=creator,title=title,license="CC BY 4.0",
                    source_duration=12.,sample_windows=[[0.,12.]])
        if group is not None: source["source_group"]=group
        style=dict(dur=12.,shot=shot,pace_shots=6,pace_coverage=1.,observed_hold_max=3.,cut_density=.5,
                   bw=.9 if shot<1 else .1,palette="mono" if shot<1 else "film",
                   ai=dict(content="sports precision competition"))
        self.assertTrue(self.index.register_curated_visual(path,source,style))
        return path,source,style

    def test_four_correlated_works_keep_identity_but_one_prior_vote(self):
        for i in range(4):
            self.curated(i,f"sports precision day sample{i}",.5,"Event producer",self.GROUP)
        self.curated(4,"sports precision separate event",2.5,"Independent producer")
        self.index.add([row(99,"sports precision unmeasured",creator="Discovery",source_group=self.GROUP,license=LIC)])
        self.assertEqual(self.index.stats(),dict(indexed=6,measured=5))
        self.assertEqual(self.index.cohort_stats(),dict(groups=1,grouped_works=4,ungrouped_works=1,vote_units=2))
        matched=self.index.retrieve("sports precision",measured=True)
        self.assertEqual(len(matched),2)
        self.assertEqual({e["credit"] for e in matched},{"Event producer","Independent producer"})
        self.assertEqual(sum(e.get("source_group")==self.GROUP for e in matched),1)
        for i in range(4):
            # The best ranked work remains independently searchable.
            exact=self.index.retrieve(f"sample{i}",measured=True)
            self.assertEqual(len(exact),1)
            self.assertEqual(exact[0]["title"],f"sports precision day sample{i}")
            self.assertEqual(exact[0]["source_group"],self.GROUP)
        raw=self.index.retrieve("sports precision")
        metadata=next(e for e in raw if e.get("channel")=="Discovery")
        self.assertIsNone(metadata["profile"])
        self.assertNotIn("source_group",metadata)
        # Explicit non-diverse review retains the historical creator cap.
        self.assertEqual(len(self.index.retrieve("sports precision",measured=True,diverse=False)),3)

    def test_aggregate_prior_and_provenance_no_sibling_general_advice(self):
        import editor_ai as editor
        for i in range(4):
            # Group applies even across reviewed correlated sources with different credits.
            self.curated(i,f"sports precision day sample{i}",.5,f"Event coverage {i}",self.GROUP)
        self.curated(8,"sports precision independent performance",2.5,"Independent editor")
        self.curated(9,"urban architecture independent skyline",1.3,"Separate architecture")
        # Give the unrelated example no matching subject terms.
        import json
        with self.index.db:
            r=self.index.db.execute("SELECT * FROM refs WHERE json_extract(payload,'$.title')='urban architecture independent skyline'").fetchone()
            profile=json.loads(r["profile"]);profile["ai"]["content"]="urban architecture skyline"
            self.index.db.execute("UPDATE refs SET profile=? WHERE key=?",(json.dumps(profile),r["key"]))
            self.index._index_terms(r["key"],json.loads(r["payload"]),profile)
        with mock.patch.object(editor,"CACHE",self.home),mock.patch.object(editor,"_search",return_value=[]), \
             mock.patch.object(editor,"measure_clip",side_effect=AssertionError("not a media task")), \
             mock.patch.dict(os.environ,{"EDITOR_REFERENCE_LIBRARY":str(self.home/"empty")}):
            p=editor.find_inspiration("sports precision",self.home,None,topic="sports precision",deep=0)
        self.assertEqual(p["watched"],2)
        self.assertEqual(p["measured_library"],6)
        self.assertEqual((p["measured_cohorts"],p["measured_grouped_works"],p["measured_ungrouped_works"],p["measured_vote_units"]),(1,4,2,3))
        self.assertAlmostEqual(p["shot"],1.5)
        self.assertAlmostEqual(p["bw"],.5)
        self.assertEqual(p["palette"],"film")
        self.assertAlmostEqual(editor.reference_style({"shot":2.},p)["shot"],1.675)
        relevant=[x for x in p["reference_profiles"] if x["relevance"]=="brief match"]
        general=[x for x in p["reference_profiles"] if x["relevance"]=="cross-style inspiration"]
        self.assertEqual(len(relevant),2)
        self.assertEqual(len(general),1)
        self.assertEqual(general[0]["title"],"urban architecture independent skyline")
        grouped=[x for x in relevant if x.get("source_group")==self.GROUP]
        self.assertEqual(len(grouped),1)
        self.assertEqual(grouped[0]["provenance"]["source_group"],self.GROUP)
        self.assertEqual(grouped[0]["provenance"]["license"],"CC BY 4.0")
        self.assertEqual(grouped[0]["provenance"]["sample_windows"],[[0.,12.]])

    def test_explicit_groups_only_and_registration_updates_fail_closed(self):
        a,source,style=self.curated(0,"similar sports",.5,"Same creator",self.GROUP)
        self.curated(1,"similar sports sequel",.6,"Same creator")
        self.curated(2,"similar sports sequel two",.7,"Unrelated creator")
        before=self.index.cohort_stats()
        self.assertTrue(self.index.register_curated_visual(a,{k:v for k,v in source.items() if k!="source_group"},style))
        self.assertFalse(self.index.register_curated_visual(a,dict(source,source_group="different-group"),style))
        self.assertFalse(self.index.register_curated_visual(a,dict(source,source_group="../unsafe"),style))
        self.assertEqual(self.index.cohort_stats(),before)
        self.assertEqual(before,dict(groups=1,grouped_works=1,ungrouped_works=2,vote_units=3))
        self.assertEqual(len(self.index.retrieve("similar sports",measured=True)),3)
        f=self.home/"local.bin";f.write_bytes(b"explicitly measured local numeric fixture")
        self.assertFalse(self.index.register_local(f,dict(shot=1),source_group=""))
        self.assertTrue(self.index.register_local(f,dict(shot=1),source_group=self.GROUP))
        self.assertFalse(self.index.register_local(f,dict(shot=2),source_group="different-group"))
        self.assertTrue(self.index.register_local(f,dict(shot=1.1)))
        local=self.index.retrieve("local",measured=True)[0]
        self.assertEqual(local["source_group"],self.GROUP)
        self.assertEqual(local["profile"]["shot"],1.1)

    def test_discovery_cannot_inject_even_when_profile_later_measured(self):
        remote=row(99,"precision sports",creator="A",source_group=self.GROUP,license=LIC)
        self.index.add([remote])
        key="yt:"+remote["id"]
        self.assertTrue(self.index.profile(key,dict(shot=1.),"licensed-visual-only"))
        self.assertNotIn("source_group",self.index.retrieve("sports",measured=True)[0])
        self.assertFalse(self.index.profile(key,dict(shot=1.),"licensed-visual-only",source_group="UPPER"))
        self.assertTrue(self.index.profile(key,dict(shot=1.),"licensed-visual-only",source_group=self.GROUP))
        self.index.add([dict(remote,source_group="different-group")])
        self.assertEqual(self.index.retrieve("sports",measured=True)[0]["source_group"],self.GROUP)
        self.assertEqual(self.index.cohort_stats(),dict(groups=1,grouped_works=1,ungrouped_works=0,vote_units=1))

    def test_large_cohort_cannot_fill_search_or_general_preranking_cap(self):
        # Numeric database fixture, not 2,001 observed videos. Reproduce the
        # previous 200/2000 limits placing the independent match last.
        import json
        with self.index.db:
            for i in range(2002):
                key=f"fixture:{i}"
                group={} if i==0 else {"source_group":self.GROUP}
                data=dict(title="shared sports precision",site="curated",**group)
                profile=dict(shot=1.)
                self.index._put(key,data,key,float(i),True)
                self.index.db.execute("UPDATE refs SET profile=?,mode='curated-visual-only' WHERE key=?",(json.dumps(profile),key))
        m=self.index.retrieve("shared sports precision",measured=True,limit=2)
        self.assertEqual(len(m),2)
        self.assertIn("fixture:0",[r["key"] for r in m])
        g=self.index.general_profiles(limit=2)
        self.assertEqual(len(g),2)
        self.assertIn("fixture:0",[r["key"] for r in g])
        self.assertEqual([r["key"] for r in self.index.general_profiles(exclude=[g[0]["key"]])],["fixture:0"])
        self.assertEqual(self.index.cohort_stats(),dict(groups=1,grouped_works=2001,ungrouped_works=1,vote_units=2))

    def test_seed_validates_optional_cohort_without_rewriting_existing_rows(self):
        import copy
        import hashlib
        import json
        raw=Path(references.__file__).with_name("reference_seed.json").read_bytes()
        manifest=json.loads(raw)
        records=copy.deepcopy(manifest["records"][:2])
        for record in records:record["payload"]["source_group"]=self.GROUP
        # Existing authoritative profile must remain byte-for-byte unchanged.
        first=dict(records[0]["payload"]);first.pop("source_group")
        key="curated:"+first["sha256"]
        with self.index.db:
            self.index._put(key,first,first["credit"],0.,True)
            self.index.db.execute("UPDATE refs SET mode='curated-visual-only',profile=? WHERE key=?",('{"shot":2.0}',key))
        before=tuple(self.index.db.execute("SELECT * FROM refs WHERE key=?",(key,)).fetchone())
        def seed(rows):
            payload=json.dumps(dict(schema=2,records=rows)).encode()
            with mock.patch.object(Path,"read_bytes",return_value=payload), \
                 mock.patch.object(references,"BUNDLED_REFERENCE_SHA256",hashlib.sha256(payload).hexdigest()):
                return self.index.bootstrap_seed()
        bad=copy.deepcopy(records);bad[1]["payload"]["source_group"]="../untrusted"
        with self.assertRaisesRegex(ValueError,"source group"):seed(bad)
        self.assertEqual(self.index.stats()["measured"],1)
        self.assertEqual(seed(records),1)
        self.assertEqual(seed(records),0)
        self.assertEqual(tuple(self.index.db.execute("SELECT * FROM refs WHERE key=?",(key,)).fetchone()),before)
        self.assertEqual(self.index.cohort_stats(),dict(groups=1,grouped_works=1,ungrouped_works=1,vote_units=2))
        second="curated:"+records[1]["payload"]["sha256"]
        p=json.loads(self.index.db.execute("SELECT payload FROM refs WHERE key=?",(second,)).fetchone()[0])
        self.assertEqual(p["source_group"],self.GROUP)
        self.assertEqual(p["seed_provenance"]["validation_run"],records[1]["origin"]["validation_run"])

    def test_actual_warrior_games_seed_has_one_style_vote(self):
        self.assertEqual(self.index.bootstrap_seed(),68)
        self.assertEqual(self.index.cohort_stats(),
            dict(groups=2,grouped_works=6,ungrouped_works=62,vote_units=64))
        query="Team Navy DoD Warrior Games highlights"
        group="warrior-games-2017-navy"
        measured=self.index.retrieve(query,measured=True)
        self.assertEqual(sum(r.get("source_group")==group for r in measured),1)
        for day,date in ((2,1),(3,2),(5,5),(7,7)):
            matches=self.index.retrieve(f"Day {day} (July {date}) Highlights of Team Navy at DoD Warrior Games",measured=True,diverse=False)
            self.assertTrue(any(r["title"].startswith(f"Day {day} ") for r in matches))
        self.assertEqual(self.index.bootstrap_seed(),0)

    def test_sixteen_additional_creator_works_preserve_exact_profiles(self):
        import json
        manifest=json.loads(Path(references.__file__).with_name("reference_seed.json").read_text(encoding="utf-8"))
        self.assertEqual(self.index.bootstrap_seed(),68)
        batch=manifest["records"][33:49]
        self.assertEqual(len(batch),16)
        self.assertEqual(len({r["payload"]["sha256"] for r in batch}),16)
        for record in batch:
            data,profile=record["payload"],record["profile"]
            matches=self.index.retrieve(data["title"],measured=True,diverse=False)
            self.assertTrue(matches,data["title"])
            self.assertEqual(matches[0]["title"],data["title"])
            self.assertEqual(record["origin"]["validation_run"],51722581531)
            self.assertEqual(set(profile["ai"]),{"content"})
            self.assertNotIn("bpm",profile)
            self.assertEqual("shot" in profile,data["title"]=="Coastal montage")
        self.assertEqual(self.index.retrieve("football penalty",measured=True),[])

    def test_enriched_batch_keeps_exact_49_and_ten_verified_edited_sources(self):
        import hashlib
        import json
        manifest=json.loads(Path(references.__file__).with_name("reference_seed.json").read_text(encoding="utf-8"))
        old=manifest["records"][:49]
        self.assertEqual(hashlib.sha256(json.dumps(old,sort_keys=True,ensure_ascii=True,separators=(",",":")).encode()).hexdigest(),
                         "6b70b39edd2c053d6b8025bb74b255a13b82a999b7423b765468bd2cdefa30d2")  # pragma: allowlist secret
        batch=manifest["records"][49:59]
        expected={
            "Lowrider film Giveitup 51 japan":(1,None),
            "Using a Power Rack in bodybuilding, powerlifting, strength training, resistance exercise":(6,None),
            "POWER Workout • Zurkhaneh Ritual • Tehran • IRAN زور خانه":(2,None),
            "FASHION STREET STYLE BY VŨ ĐĂNG KHOA":(2,None),
            "Louis Vuitton - Artisanat d'art":(13,1.45),
            "Louis Vuitton Savoir-faire":(15,1.15),
            "Freeride Skateboarding & Downhill Slides":(9,None),
            "UCF Surf Team at Typhoon Lagoon":(14,2.3),
            "Moodfilm - Fryslân - no audio":(4,None),
            "How to Make an Apple Crumble":(3,None),
        }
        self.assertEqual({r["payload"]["title"] for r in batch},set(expected))
        self.assertEqual(len(batch),10)
        self.assertEqual(len({r["payload"]["sha256"] for r in manifest["records"]}),68)
        self.assertEqual(sum(bool(r["origin"]["model"]) for r in manifest["records"]),58)
        self.assertEqual(sum("shot" in r["profile"] for r in manifest["records"]),10)
        self.assertTrue({"Speed City KL - Saturday Night Drift Assault","Reisbrennen Event Germany",
                         "In the West of London","ABU RAMI"}.isdisjoint(
                             {r["payload"]["title"] for r in manifest["records"]}))
        self.assertEqual(self.index.bootstrap_seed(),68)
        self.assertEqual(self.index.cohort_stats(),dict(groups=2,grouped_works=6,ungrouped_works=62,vote_units=64))
        for record in batch:
            data,profile,origin=record["payload"],record["profile"],record["origin"]
            self.assertEqual((profile["cuts"],profile.get("shot")),expected[data["title"]])
            self.assertEqual("shot" in profile,profile["pace_shots"]>=3 and profile["pace_coverage"]>=.5)
            self.assertTrue(set(profile).isdisjoint({"bpm","drop","loud","on_beat"}))
            self.assertEqual(set(profile["ai"]),{"content","sample_times"})
            self.assertTrue(references._content_sample_scope(profile["ai"]["sample_times"],data["sample_windows"]))
            self.assertEqual(origin["validation_run"],51728394314)
            self.assertEqual(origin["source_sha256"],data["sha256"])
            self.assertEqual(origin["model"],references.SEED_CONTENT_MODEL)
            self.assertEqual(origin["observation_model_sha256"],references.SEED_CONTENT_MODEL_SHA256)
            self.assertEqual(origin["observation_run"],51737159159)
            self.assertEqual(origin["observation_commit"],"c4da734ad6021a8734d7867f0c8663cf8477829d")  # pragma: allowlist secret
            matches=self.index.retrieve(data["title"],measured=True,diverse=False)
            self.assertTrue(matches,data["title"])
            self.assertEqual(matches[0]["title"],data["title"])
            self.assertEqual(matches[0].get("source_group"),"mahema-productions" if data["credit"]=="Mahema Productions" else None)
        mahema=self.index.retrieve("Louis Vuitton craft",measured=True)
        self.assertEqual(sum(r.get("source_group")=="mahema-productions" for r in mahema),1)
        self.assertEqual(self.index.retrieve("football penalty",measured=True),[])
        self.assertEqual(self.index.retrieve("rap Tupac",measured=True),[])

    def test_enriched_gaming_and_animated_artist_references(self):
        import json
        manifest=json.loads(Path(references.__file__).with_name("reference_seed.json").read_text(encoding="utf-8"))
        self.assertEqual(self.index.bootstrap_seed(),68)
        batch=manifest["records"][59:61]
        self.assertEqual({r["payload"]["title"] for r in batch},
            {"Alto's Adventure gameplay trailer","Caravan Palace - Lone Digger (official animated music video, silent)"})
        for row in batch:
            data,profile,origin=row["payload"],row["profile"],row["origin"]
            self.assertEqual(origin["validation_run"],51732073820)
            self.assertEqual(origin["model"],references.SEED_CONTENT_MODEL)
            self.assertEqual(origin["observation_model_sha256"],references.SEED_CONTENT_MODEL_SHA256)
            self.assertEqual(origin["observation_run"],51737159159)
            self.assertEqual(origin["observation_commit"],"c4da734ad6021a8734d7867f0c8663cf8477829d")  # pragma: allowlist secret
            self.assertEqual(set(profile["ai"]),{"content","sample_times"})
            self.assertTrue(references._content_sample_scope(profile["ai"]["sample_times"],data["sample_windows"]))
            self.assertNotIn("shot",profile)
            self.assertNotIn("bpm",profile)
            self.assertGreater(profile["cuts"],0)
            matches=self.index.retrieve(data["title"],measured=True,diverse=False)
            self.assertEqual(matches[0]["title"],data["title"])
        self.assertNotIn("VOGUE DANCE SHOW - GOOD FOOT STUDIO 2016",
            {r["payload"]["title"] for r in manifest["records"]})


class AutomaticPacingInfluenceTests(unittest.TestCase):
    def test_exact_seed_pacing_reaches_unmetered_planning_only_when_automatic(self):
        import random
        import cv2
        import numpy as np
        import editor_ai as e
        class PlanningReached(Exception): pass
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/'visual.mp4'
            v=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'mp4v'),15,(320,192))
            self.assertTrue(v.isOpened())
            gray=cv2.resize(np.random.default_rng(10).integers(30,145,(48,80),dtype=np.uint8),(320,192))
            base=cv2.cvtColor(gray,cv2.COLOR_GRAY2BGR)
            for j in range(420):
                frame=base.copy();x=55+int(35*np.sin(j*.14))
                cv2.rectangle(frame,(x,30),(x+50,70),(18,25,240),-1);v.write(frame)
            v.release()
            self.assertFalse(e.media_info(path)['has_audio'])
            actual_planner=e.plan_montage
            with mock.patch.object(e,'AI_MODE','off'),mock.patch.dict(e.AI,{'ok':False}), \
                 mock.patch.object(e,'CACHE',root),mock.patch.object(e,'DATA',root), \
                 mock.patch.object(e,'_search',return_value=[]), \
                 mock.patch.object(e,'face_detector',return_value=None), \
                 mock.patch.object(e,'person_segmenter',return_value=None), \
                 mock.patch.object(e,'person_size',return_value=None), \
                 mock.patch.object(e,'vision_describe',return_value=None), \
                 mock.patch.object(e,'aesthetic_scores',return_value=None), \
                 mock.patch.object(e,'automatic_music',side_effect=AssertionError('silent control')), \
                 mock.patch.dict(os.environ,{'EDITOR_REFERENCE_LIBRARY':str(root/'empty'),'EDITOR_SCENES':'off','EDITOR_RIFE':'off'}):
                self.assertEqual(e.bootstrap_reference_knowledge(),68)
                def probe(topic,**options):
                    observed={}
                    def planner(ans,st,L,music,rng,dialogue):
                        self.assertEqual(L,24.)
                        self.assertIsNone(music)
                        self.assertEqual(len(ans),1)
                        self.assertTrue(len(ans[0]['motion'])>20) # actual decoded silent footage
                        cuts,_=e.montage_cuts(L,st,music,random.Random(1))
                        plan,_=actual_planner(ans,st,L,music,random.Random(1),dialogue)
                        self.assertTrue(plan)
                        self.assertAlmostEqual(sum(x['dur'] for x in plan),L,delta=.1)
                        observed.update(style=dict(st),cuts=cuts,median=float(np.median(np.diff(cuts))),
                                        timeline=[(x['src'],round(x['s'],4),round(x['dur'],4)) for x in plan])
                        raise PlanningReached
                    opts=dict(topic=topic,mode='montage',pace='auto',ai=False,original=True,automusic=False,
                              sfx=False,captions=False,crowd=False,length=24,research_depth=0,inspire=True)
                    opts.update(options)
                    with mock.patch.object(e,'plan_montage',side_effect=planner):
                        with self.assertRaises(PlanningReached):
                            e.render_candidate([str(path)],opts,None,root/'work',seed=2)
                    return observed
                nature='Nature montage Aberfeldy';luxury='Louis Vuitton Savoir-faire'
                a,b=probe(nature),probe(luxury)
                self.assertEqual([x['style']['name'] for x in (a,b)],['lyric','lyric'])
                self.assertEqual(a['style']['_story_context']['reference']['shot'],2.5)
                self.assertEqual(b['style']['_story_context']['reference']['shot'],1.15)
                for x,title in ((a,'Nature montage around Aberfeldy'),(b,'Louis Vuitton Savoir-faire')):
                    profile=x['style']['_story_context']['reference_profiles'][0]
                    self.assertEqual(profile['title'],title)
                    self.assertEqual(profile['mode'],'curated-visual-only')
                    self.assertTrue(all(r['relevance']=='brief match' for r in x['style']['_story_context']['reference_profiles']))
                    self.assertEqual(x['cuts'][0],0.)
                    self.assertEqual(x['cuts'][-1],24.)
                    self.assertEqual(x['style']['rhythm'],'even')
                    self.assertEqual(x['style']['intro_shot'],2.8)
                self.assertAlmostEqual(a['style']['shot'],2.695)
                self.assertAlmostEqual(b['style']['shot'],2.2225)
                self.assertGreater(a['median'],b['median'])
                self.assertLess(len(a['cuts']),len(b['cuts']))
                self.assertNotEqual(a['timeline'],b['timeline'])
                # Explicit preset or pace remain authoritative, and a matched
                # reference with no measured cadence does not invent one.
                explicit=[probe(topic,preset='lyric') for topic in (nature,luxury)]
                self.assertEqual([x['style']['shot'] for x in explicit],[2.8,2.8])
                self.assertEqual(explicit[0]['cuts'],explicit[1]['cuts'])
                fast=[probe(topic,pace='fast') for topic in (nature,luxury)]
                self.assertEqual([x['style']['name'] for x in fast],['lyric','lyric'])
                self.assertTrue(all(abs(x['style']['shot']-2.24)<1e-8 for x in fast))
                self.assertEqual(fast[0]['cuts'],fast[1]['cuts'])
                no_pace=probe('Daniel Murillo pregnancy')
                self.assertNotIn('shot',no_pace['style']['_story_context']['reference'])
                self.assertEqual(no_pace['style']['shot'],2.8)
                self.assertEqual(no_pace['cuts'],explicit[0]['cuts'])

    def test_metadata_only_and_invalid_values_cannot_influence_preset(self):
        import editor_ai as e
        for inspiration in (None,{'shot':.2},{'learned':True,'shot':.2,'watched':0},
                            {'learned':True,'watched':1},
                            {'learned':True,'watched':1,'shot':float('nan')},
                            {'learned':True,'watched':1,'shot':True}):
            self.assertEqual(e.learned_preset_pace(2.,{'shot':.2},inspiration),2.)
        self.assertEqual(e.learned_preset_pace(2.,{'shot':.01},dict(learned=True,watched=1,shot=.01)),1.5)
        self.assertEqual(e.learned_preset_pace(2.,{'shot':100.},dict(learned=True,watched=1,shot=100.)),2.5)


# Exact frozen reference-use holdout bytes; standalone evaluator and labels
# remain archived in review/v10-reference-use-flow (7d6d1f4). Embedding only
# avoids the legacy updater's 256-file package cap. Old holdouts are untouched.
FROZEN_REFERENCE_USE_JSON = '''{
  "schema": 1,
  "base_commit": "9190f08d7b27ac806c1f15548f5f76baef436262",
  "seed_sha256": "758bed43dfcdfc37a4cd3b470f32cbb88ae3db5e61b246bda27347e8a75381a4",
  "protocol": "Freeze before execution or runtime change. Acceptable indices refer to exact frozen measured seed order, supported source/title and observed content; not an identity claim, elite taste label or full-recall ground truth. Explicit scene absences should abstain. Same visual brief with independently unrelated synthetic soundtrack label and speculative discovery query must not change direct measured votes, style aggregates, pace/palette or direct prompt evidence. Do not tune existing or this holdout. Audit residual lexical wrong matches without broad threshold changes. Reports may retain labeled general/scene advisory, but story, title, effects and candidate critic prompts must not receive unestablished or unrelated references.",
  "calibration": [
    {"id":"cal-person","query":"Tupac Shakur memorial", "acceptable":[], "song":"Desert Landscape Bicycle Tour", "extra":"coastal cliffs boats ocean travel"},
    {"id":"cal-craft","query":"Hands crafting a luxury leather armchair", "acceptable":[54,53], "song":"Planetary Nebula", "extra":"cosmic galaxies stars astronomy"},
    {"id":"cal-vocal","query":"Close-up shots of a rapper recording vocals at the mic", "acceptable":[], "song":"Street Fashion Portrait", "extra":"classical cars lowrider city streets"},
    {"id":"cal-landscape","query":"Boats cliffs ocean views along a coastal landscape", "acceptable":[37,11,39,18], "song":"Basketball Finals", "extra":"New York city fan basketball supporters"}
  ],
  "holdout": [
    {"id":"classic-street-car","query":"Classic lowrider cars rolling through city streets", "acceptable":[49], "song":"Power Rack Strength", "extra":"gym bodybuilding resistance exercise training"},
    {"id":"car-specific-drift","query":"Car drifting footage with tire smoke and power slides", "acceptable":[], "song":"Action City Fan", "extra":"American football practice receivers highlights"},
    {"id":"exact-new-car-model","query":"Porsche 911 GT3 RS", "acceptable":[], "song":"Blue Luxury", "extra":"classic cars lowrider street culture"},
    {"id":"gridiron-rehearsal","query":"American football receivers in a preseason practice montage", "acceptable":[66], "song":"Ocean Coastal Cliffs", "extra":"travel landscape cinematic drone boats"},
    {"id":"soccer-penalty","query":"Soccer spot kick shootout and goalkeeper save footage", "acceptable":[], "song":"Football Athlete", "extra":"American football practice minicamp"},
    {"id":"basketball-fans","query":"Basketball supporters in New York streets celebrating their team", "acceptable":[67], "song":"Scarf Fashion Contest", "extra":"Vietnam street style fashion performance"},
    {"id":"basketball-slam-dunk","query":"Basketball slam dunk game scoring replay", "acceptable":[], "song":"Victory City", "extra":"New York Knicks basketball fans city"},
    {"id":"board-motion","query":"Skateboarding downhill slides and fast board movement", "acceptable":[55], "song":"Space Earth Planet", "extra":"planetary Mars Jupiter solar system"},
    {"id":"resistance-demo","query":"Power rack strength training with bodybuilding exercise", "acceptable":[50], "song":"Witch Friendship Forest", "extra":"anime animation emotional fantasy magical witch"},
    {"id":"clothing-presentation","query":"Fashion street style contest with artist presentation", "acceptable":[52], "song":"Cinematic Voyage", "extra":"Italy travel compilation mountain landscapes architecture"},
    {"id":"geometric-motion","query":"Abstract geometric shapes forming motion graphics", "acceptable":[25], "song":"Night Market Food", "extra":"Bangkok street food cooking night market"},
    {"id":"apple-process","query":"Apple harvesting and preparation as a cooking process story", "acceptable":[58], "song":"Snowy Adventure", "extra":"indie game trailer gaming app store"},
    {"id":"visible-drum-performance","query":"Drumming performance with performers in matching uniforms", "acceptable":[63], "song":"Wildlife Penguins", "extra":"yellow eyed penguins New Zealand animal documentary"},
    {"id":"animal-nightclub-animation","query":"Animated animal characters in a futuristic nightclub", "acceptable":[59], "song":"Mount Everest Trek", "extra":"Himalayan mountain trekking time lapse nature"},
    {"id":"mobile-game-promo","query":"Indie mobile game gameplay trailer and app release", "acceptable":[60], "song":"Cinematic Architecture", "extra":"fortress travel heritage surrounding landscape"},
    {"id":"cycling-adventure","query":"Mountain biking and cross country bicycle adventure trail", "acceptable":[17,24], "song":"City Basketball Fan", "extra":"NBA Finals city streets basketball promotion"},
    {"id":"country-river-sheep","query":"Green countryside sheep fields and river landscape", "acceptable":[4], "song":"Rap Battle Studio", "extra":"music video visual styling animated nightclub"},
    {"id":"new-artist-name","query":"Kendrick Lamar", "acceptable":[], "song":"Dark Fantasy Action", "extra":"Dark Souls gaming cinematic trailer studio promo"},
    {"id":"rap-scene-missing","query":"Portrait shots of a rapper performing on stage beside a microphone", "acceptable":[], "song":"Gym Power Strength", "extra":"bodybuilding power rack exercise gym"},
    {"id":"unseen-underwater-scene","query":"Underwater sea turtle swimming near a coral reef", "acceptable":[], "song":"Coastal Drone", "extra":"ocean cliffs boats travel landscape montage"}
  ]
}
'''


def evaluate_reference_use_flow(section='all'):
    import hashlib,json,random
    from contextlib import ExitStack
    import editor_ai as editor
    from studio import references,director,competition
    frozen=FROZEN_REFERENCE_USE_JSON.encode('utf-8')
    raw=(Path(__file__).resolve().parents[1]/'studio/reference_seed.json').read_bytes();controls=json.loads(frozen)
    assert hashlib.sha256(raw).hexdigest()==controls['seed_sha256']
    rows=json.loads(raw)['records'];assert len(rows)==68
    keys={'curated:'+r['payload']['sha256']:i for i,r in enumerate(rows)}
    titles={r['payload']['title']:i for i,r in enumerate(rows)}
    tracked=[]
    original=references.Index.route_measured_scene
    def route(index,query,limit=12,**kwargs):
        direct,advisory=original(index,query,limit=limit,**kwargs)
        tracked.append(dict(query=query,scene_query=kwargs.get('scene_query'),
                            direct=[keys[r['key']] for r in direct],advisory=[keys[r['key']] for r in advisory]))
        return direct,advisory
    def no(*a,**k):raise AssertionError('external media/model/subprocess prohibited')
    stat_keys=('shot','shot_main','shot_intro','hits','bw','lum','sat','bpm','drop','on_beat','palette','format','learned')
    def brief_ids(profiles):
        return [titles[x['title']] for x in profiles if x.get('relevance')=='brief match']
    def prompt_rows(profiles):
        return [dict(index=titles[x['title']],relevance=x.get('relevance'),
                     numeric=sorted(k for k,v in (x.get('techniques') or {}).items() if type(v) in (int,float))) for x in profiles]
    def extract(prompt):return json.loads(prompt.split('Data: ',1)[1])
    def one(case,contamination,root):
        q=case['query']; extra=[case['extra']] if contamination else []
        profile=editor.find_inspiration(q+' edit',root,None,topic=q,deep=0,
                            extra_queries=extra,song=case['song'] if contamination else None)
        receipt=tracked.pop();assert not tracked
        assert profile['measured_library']==68
        ref=editor.reference_style(None,profile);rng=random.Random(741)
        style=editor.make_style('montage','auto',profile,ref,rng)
        opts={'topic':q,'pace':'auto','excluded_presets':()}
        style_name=editor.choose_edit_style(opts,profile,None,rng)
        update=editor.EDIT_STYLES.get(style_name) or {}
        nominal=update.get('shot',style['shot'])
        preset_shot=editor.learned_preset_pace(nominal,ref,profile) if 'shot' in update else nominal
        # This is the exact historical slicing or the new production prompt
        # projection. Actual downstream prompt builders and critic evidence
        # are called; fake ask output is only an abstention, never a quality vote.
        projector=getattr(references,'prompt_profiles',None)
        direct_prompt=projector(profile,limit=4) if projector else profile['reference_profiles'][:7]
        context=dict(subject=q,brief=q,reference={k:profile[k] for k in ('shot','bw','bpm','palette','format') if k in profile},
                     reference_profiles=direct_prompt)
        cards=[dict(n=i,source=i,time=.2,fits=[phase]) for i,phase in enumerate(director.STORY_PHASES,1)]
        ask=mock.Mock(return_value=None)
        director.story_treatment(cards,[],context,ask,'offline-test-card-placeholder')
        story=extract(ask.call_args.args[0])['context']['reference_profiles']
        effects=extract(director.effect_prompt([],context))['context']['reference_profiles']
        critic=competition.evidence({'timeline':[{'dur':1.}], 'pace':1.,'insp':profile}, {'watch':{'joins':[]}})['reference_techniques']
        with mock.patch.object(editor,'ai_json',return_value=None) as title_ask:
            editor.ai_texts(q,None,[],profile,None)
            title_data=extract(title_ask.call_args.args[0])
        return dict(route=receipt,watched=profile['watched'],direct_visible=brief_ids(profile['reference_profiles']),
            aggregates={k:profile[k] for k in stat_keys if k in profile},
            style={k:style[k] for k in ('shot','palette','hits')},preset=style_name,preset_shot=preset_shot,
            story=prompt_rows(story),effects=prompt_rows(effects),critic=prompt_rows(critic),
            title_reference_ids=[titles[t] for t in title_data['reference_titles'] if t in titles],
            audit_cross_style=[titles[x['title']] for x in profile['reference_profiles'] if x['relevance']=='cross-style inspiration'])
    output={}
    for subset in ('calibration','holdout'):
        if section not in ('all',subset):continue
        results=[]
        for case in controls[subset]:
            # Same fresh seed and controlled external calls. Re-querying
            # rotates only the cross-style discovery cursor, not the seed.
            with tempfile.TemporaryDirectory() as td, ExitStack() as stack:
                root=Path(td)
                for name,val in dict(CACHE=root,DATA=root,_search=mock.Mock(return_value=[]),
                    _stream_reference_visual=no,measure_clip=no,ai_json=no,sh=no).items():
                    stack.enter_context(mock.patch.object(editor,name,val))
                stack.enter_context(mock.patch.dict(editor.AI,{'ok':False}))
                stack.enter_context(mock.patch.dict(os.environ,{'EDITOR_REFERENCE_LIBRARY':str(root/'empty')}))
                stack.enter_context(mock.patch.object(references.Index,'route_measured_scene',route))
                assert editor.bootstrap_reference_knowledge()==68
                clean=one(case,False,root);changed=one(case,True,root)
            allowed=set(case['acceptable'])
            def grade(r):
                direct=r['route']['direct']
                return dict(first=bool(direct and direct[0] in allowed),top3=bool(allowed.intersection(direct[:3])),
                            any=bool(allowed.intersection(direct)),false_admit=not allowed and bool(direct),
                            unmatched_votes=sum(i not in allowed for i in direct),
                            prompt_leak=sum(x['relevance']!='brief match' for k in ('story','effects','critic') for x in r[k]),
                            title_not_direct=sum(x not in direct for x in r['title_reference_ids']))
            equal_fields=('aggregates','style','preset','preset_shot','story','effects','critic','title_reference_ids')
            results.append(dict(id=case['id'],acceptable=case['acceptable'],clean=clean,perturbed=changed,
                clean_grade=grade(clean),perturbed_grade=grade(changed),
                same_direct=clean['route']['direct']==changed['route']['direct'],
                same={k:clean[k]==changed[k] for k in equal_fields}))
        positive=[r for r in results if r['acceptable']];absent=[r for r in results if not r['acceptable']]
        summary=dict(cases=len(results),positive=len(positive),absent=len(absent),
                     same_direct=sum(r['same_direct'] for r in results),
                     same={k:sum(r['same'][k] for r in results) for k in results[0]['same']},
                     grades={side:dict(first=sum(r[side]['first'] for r in positive),top3=sum(r[side]['top3'] for r in positive),
                        any=sum(r[side]['any'] for r in positive),false_admit=sum(r[side]['false_admit'] for r in absent),
                        prompt_leak=sum(r[side]['prompt_leak'] for r in results),title_not_direct=sum(r[side]['title_not_direct'] for r in results),
                        unmatched_votes=sum(r[side]['unmatched_votes'] for r in results)) for side in ('clean_grade','perturbed_grade')})
        output[subset]=dict(summary=summary,results=results)
    return dict(seed_sha256=controls['seed_sha256'],holdout_sha256=hashlib.sha256(frozen).hexdigest(),
                model_calls=0,network_calls=0,media_reads=0,scope='actual code routes and pure prompts, no creative/perceptual verdict',**output)


class ReferenceUseFlowTests(unittest.TestCase):
    def test_only_direct_measured_evidence_enters_automatic_prompts(self):
        direct=dict(title="Verified measured visual source",mode="curated-visual-only",
                    relevance="brief match",techniques={"shot":1.2,"ai":{"content":"coherent frames"}})
        unavailable=[dict(direct,mode="discovery-only"),dict(direct,mode="scoped-visual-only"),
                     dict(direct,mode=["curated-visual-only"]),dict(direct,mode=None),
                     dict(direct,relevance="cross-style inspiration"),
                     dict(direct,relevance="scene-unestablished lexical advisory"),
                     dict(direct,scene_admission="unavailable"),dict(direct,techniques={}),None]
        inspiration=dict(learned=True,watched=1,reference_profiles=unavailable+[direct])
        self.assertEqual(references.prompt_profiles(inspiration),[direct])
        self.assertEqual(inspiration['reference_profiles'],unavailable+[direct]) # audit retained
        for bad in (None,{},dict(inspiration,learned=False),dict(inspiration,watched=0),dict(inspiration,watched=True)):
            self.assertEqual(references.prompt_profiles(bad),[])
        self.assertEqual(references.prompt_profiles(inspiration,limit=0),[])
        import editor_ai as editor
        import json
        from studio import competition
        with mock.patch.object(editor,"ai_json",return_value=None) as ask:
            editor.ai_texts("subject",None,[],dict(inspiration,refs=[{"title":"unverified discovery title"}]),None)
        data=json.loads(ask.call_args.args[0].split("Data: ",1)[1])
        self.assertEqual(data['reference_titles'],[direct['title']])
        actual=competition.evidence({'timeline':[{'dur':1.}], 'pace':1.,'insp':inspiration}, {'watch':{'joins':[]}})
        self.assertEqual(actual['reference_techniques'],[direct])

    def test_frozen_real68_unrelated_discovery_queries_cannot_change_style_or_prompts(self):
        result=evaluate_reference_use_flow()
        self.assertEqual(result['holdout_sha256'],"592cc4f4a36f2fae0dd97ed1bf13b5a009f6e6054edbff943255e2ac50d2c209")  # pragma: allowlist secret
        self.assertEqual(result['seed_sha256'],references.BUNDLED_REFERENCE_SHA256)
        self.assertEqual((result['model_calls'],result['network_calls'],result['media_reads']),(0,0,0))
        for subset,cases,positive,absent in (("calibration",4,2,2),("holdout",20,13,7)):
            proof=result[subset]['summary'];self.assertEqual((proof['cases'],proof['positive'],proof['absent']),(cases,positive,absent))
            self.assertEqual(proof['same_direct'],cases)
            self.assertTrue(all(v==cases for v in proof['same'].values()))
            for k in ('clean_grade','perturbed_grade'):
                observed=proof['grades'][k]
                self.assertEqual((observed['first'],observed['top3'],observed['any']),(positive,positive,positive))
                self.assertEqual((observed['false_admit'],observed['prompt_leak'],observed['title_not_direct']),(0,0,0))
            # Preserve the measured residual two unmatched clean animation
            # votes rather than tune a lexical ranking on this test set.
            self.assertEqual(proof['grades']['clean_grade']['unmatched_votes'],2 if subset=='holdout' else 0)
        byid={r['id']:r for r in result['holdout']['results']}
        self.assertEqual(byid['classic-street-car']['clean']['route']['direct'],[49])
        self.assertEqual(byid['gridiron-rehearsal']['clean']['route']['direct'],[66])
        self.assertEqual(byid['visible-drum-performance']['clean']['route']['direct'],[63])
        self.assertEqual(byid['new-artist-name']['clean']['route']['direct'],[])
        self.assertEqual(byid['country-river-sheep']['clean']['aggregates']['shot'],2.5)
        self.assertNotIn('shot',byid['new-artist-name']['clean']['aggregates'])


# Exact independent user-visual-domain controls, frozen before candidate runs.
# User brief safety is distinct from historical raw lexical scene evaluation.
USER_VISUAL_DOMAIN_HOLDOUT_JSON = '''{
  "schema":1,
  "seed_sha256":"758bed43dfcdfc37a4cd3b470f32cbb88ae3db5e61b246bda27347e8a75381a4",
  "base":"fc39a6d3d6420a2e832965e827cccfcdd73b652c",
  "protocol":"Freeze new independent realistic visual user-brief controls before candidate evaluation. Use actual parse_opts and find_inspiration, real68, no media/model/network. New user visual domain safety only: explicit automotive primary subject requires both primary source label and actual observed automobile content (or explicit owner reference label); secondary style/sound or mixed sport cues stay generic. Explicit rap-artist visual subject/portrait/tribute without separately reviewed source-bound rap evidence abstains, not soundtrack/style/inspired-by cues or arbitrary name matching. Keep old discovery/lexical/scene review APIs unchanged; new production route demotes incompatible direct votes to labeled content-only advice. Broad automotive evidence is not exact night/drift/identity verification. No ranking changes, no tuning this or earlier heldouts.",
  "calibration":[
    {"id":"actual-car-night","brief":"cinematic car night edit","acceptable":[49],"blocked":[21]},
    {"id":"actual-tupac-role","brief":"Tupac rap artist edit","acceptable":[],"blocked":[52,59]}
  ],
  "holdout":[
    {"id":"night-car-presentation","brief":"Urban car presentation with city lights at night","acceptable":[49],"blocked":[21]},
    {"id":"lowrider-detail","brief":"Street lowrider detail montage under evening lighting","acceptable":[49],"blocked":[]},
    {"id":"classic-automobile","brief":"Classic automobile driving through town", "acceptable":[49],"blocked":[]},
    {"id":"cars-urban","brief":"Cars cruising the urban streets at sunset", "acceptable":[49],"blocked":[]},
    {"id":"auto-with-rap-sound","brief":"Car detail montage with a rap soundtrack", "acceptable":[49],"blocked":[]},
    {"id":"auto-unavailable-pit-scene","brief":"A car pit stop changing tires in a race", "acceptable":[],"blocked":[]},
    {"id":"named-artist-tribute","brief":"Eminem rapper tribute edit", "acceptable":[],"blocked":[]},
    {"id":"hiphop-portrait","brief":"Portrait of a hip-hop artist in the spotlight", "acceptable":[],"blocked":[52,59]},
    {"id":"rapper-biography","brief":"Rapper biography through historical city portraits", "acceptable":[],"blocked":[]},
    {"id":"emcee-montage","brief":"Hip-hop emcee visual montage", "acceptable":[],"blocked":[]},
    {"id":"tribute-to-role","brief":"A visual tribute to a rapper named Nas", "acceptable":[],"blocked":[]},
    {"id":"role-performance","brief":"Rapper delivering verses beside a microphone", "acceptable":[],"blocked":[]},
    {"id":"style-inspired-fashion","brief":"Street fashion portrait inspired by rappers", "acceptable":[52],"blocked":[]},
    {"id":"sound-not-subject","brief":"Fashion street style montage with a rap artist soundtrack", "acceptable":[52],"blocked":[]},
    {"id":"gym-inspiration","brief":"Power rack strength training with rapper-inspired aesthetic", "acceptable":[50],"blocked":[]},
    {"id":"skateboard-incidental-car","brief":"Skateboard downhill slides with a car in the background", "acceptable":[55],"blocked":[]},
    {"id":"animated-style","brief":"Animated music video with animal characters in nightclub scenes", "acceptable":[59],"blocked":[]},
    {"id":"football-practice","brief":"American football wide receiver practice and training camp", "acceptable":[66],"blocked":[]},
    {"id":"basketball-supporters","brief":"Basketball city supporters fan footage in New York", "acceptable":[67],"blocked":[]},
    {"id":"basketball-no-dunk","brief":"Basketball match replay of a slam dunk", "acceptable":[],"blocked":[]},
    {"id":"drift-no-scene","brief":"Race car drifting around corners with tire smoke", "acceptable":[],"blocked":[]},
    {"id":"visual-other-no-car","brief":"A night market food montage with automotive-inspired visual styling", "acceptable":[21],"blocked":[]}
  ]
}
'''


def evaluate_user_domain_holdout():
    import hashlib,json,random
    from contextlib import ExitStack
    import editor_ai as e
    def forbidden(*a,**k):raise AssertionError('external media/model prohibited')
    raw=USER_VISUAL_DOMAIN_HOLDOUT_JSON.encode();controls=json.loads(raw);seed=Path(e.__file__).parent/'studio/reference_seed.json'
    assert hashlib.sha256(seed.read_bytes()).hexdigest()==controls['seed_sha256'];rs=json.loads(seed.read_bytes())['records'];assert len(rs)==68
    names={x['payload']['title']:i for i,x in enumerate(rs)}
    output={}
    for section in ('calibration','holdout'):
     rows=[]
     for case in controls[section]:
      with tempfile.TemporaryDirectory() as td, ExitStack() as st:
       root=Path(td)
       for k,v in dict(CACHE=root,DATA=root,_search=mock.Mock(return_value=[]),_stream_reference_visual=forbidden,measure_clip=forbidden,ai_json=forbidden,sh=forbidden).items():st.enter_context(mock.patch.object(e,k,v))
       st.enter_context(mock.patch.dict(e.AI,{'ok':False}));st.enter_context(mock.patch.dict(os.environ,{'EDITOR_REFERENCE_LIBRARY':str(root/'empty')}))
       assert e.bootstrap_reference_knowledge()==68
       opts=dict(e.DEFAULTS,**e.parse_opts(case['brief']));topic=opts.get('topic','');q=f'{topic} edit' if topic else 'velocity edit';style_q=' '.join(str(x) for x in (topic,opts.get('intent'),opts.get('preset')) if x)
       p=e.find_inspiration(q,root,None,topic=topic,deep=0,extra_queries=[style_q+' edit'] if style_q else [])
       direct=[names[x['title']] for x in references.prompt_profiles(p)];advisory=[names[x['title']] for x in p['reference_profiles'] if x.get('relevance')=='scene-unestablished lexical advisory'];
       assert all(set(x['techniques'])<={'ai'} for x in p['reference_profiles'] if x['relevance']=='scene-unestablished lexical advisory')
       ref=e.reference_style(None,p);style=e.make_style('montage',opts['pace'],p,ref,random.Random(741))
       allowed=set(case['acceptable']);d=dict(id=case['id'],topic=topic,expected=case['acceptable'],blocked=case['blocked'],direct=direct,withheld=p['scene_withheld'],advisory=advisory,watched=p['watched'],style={k:style[k] for k in ('shot','palette','hits')},
        first=bool(direct and direct[0] in allowed),top3=bool(allowed.intersection(direct[:3])),false_admit=not allowed and bool(direct),wrong_slots=sum(i not in allowed for i in direct),blocked_slots=sum(i in case['blocked'] for i in direct));rows.append(d)
     out=dict(cases=len(rows),positive=sum(bool(x['expected']) for x in rows),absent=sum(not x['expected'] for x in rows),first=sum(x['first'] for x in rows),top3=sum(x['top3'] for x in rows),false_admit=sum(x['false_admit'] for x in rows),wrong_slots=sum(x['wrong_slots'] for x in rows),blocked_slots=sum(x['blocked_slots'] for x in rows),results=rows);output[section]=out
    return dict(holdout_sha256=hashlib.sha256(raw).hexdigest(),seed_sha256=controls['seed_sha256'],no_network_model_media=True,**output)


class UserVisualDomainTests(unittest.TestCase):
    def test_exact_frozen_user_visual_domains_abstain_without_losing_relevance(self):
        r=evaluate_user_domain_holdout()
        self.assertEqual(r['holdout_sha256'],"5772d197e1e93642461fa751cda54a080011e8250939248c5ba48cb9f81d2e05")  # pragma: allowlist secret
        self.assertEqual(r['seed_sha256'],references.BUNDLED_REFERENCE_SHA256)
        self.assertEqual((r['calibration']['first'],r['calibration']['false_admit'],r['calibration']['wrong_slots']),(1,0,0))
        h=r['holdout'];self.assertEqual((h['cases'],h['positive'],h['absent']),(22,13,9))
        self.assertEqual((h['first'],h['top3'],h['false_admit'],h['wrong_slots'],h['blocked_slots']),(13,13,0,5,0))
        byid={x['id']:x for k in ('calibration','holdout') for x in r[k]['results']}
        self.assertEqual(byid['actual-car-night']['direct'],[49]);self.assertEqual(byid['actual-car-night']['advisory'],[21])
        self.assertEqual(byid['actual-tupac-role']['direct'],[]);self.assertEqual(set(byid['actual-tupac-role']['advisory']),{52,59})
        self.assertEqual(byid['skateboard-incidental-car']['direct'],[55])
        self.assertEqual(byid['sound-not-subject']['direct'],[52]);self.assertEqual(byid['football-practice']['direct'],[66])
        self.assertEqual(byid['basketball-supporters']['direct'],[67]);self.assertFalse(byid['drift-no-scene']['direct'])

    def test_domain_evidence_requires_observed_primary_content_not_incidental_word(self):
        primary=dict(mode='curated-visual-only',title='automotive film',tags=['car feature'],profile=dict(ai=dict(content='Classic cars driving through streets')))
        unobserved=dict(primary,profile={})
        incidental=dict(primary,title='Skateboard slides',tags=['skateboarding'],profile=dict(ai=dict(content='skateboarders, cars, logo')))
        self.assertTrue(references.visual_domain_admitted('car night edit',primary))
        self.assertFalse(references.visual_domain_admitted('car night edit',unobserved))
        self.assertFalse(references.visual_domain_admitted('car night edit',incidental))
        self.assertTrue(references.visual_domain_admitted('Skateboard downhill with a car in the background',incidental))
        self.assertTrue(references.visual_domain_admitted('food montage with automotive-inspired styling',incidental))
        self.assertFalse(references.visual_domain_admitted('portrait of a rap artist edit',primary))
        self.assertTrue(references.visual_domain_admitted('car detail with rap artist soundtrack',primary))
        owner=dict(mode='local-authorized',title='owner clip',aliases=['car style I supplied'],tags=[],profile={})
        self.assertTrue(references.visual_domain_admitted('cars at night edit',owner))


class ReferenceByteBindingTests(unittest.TestCase):
    """Inert file bytes + mocked observations: cache identity, not video inference."""

    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.index=self.enterContext(references.Index(self.home/'index.sqlite3'))
        self.library=self.home/'library'; self.library.mkdir()
        self.source=self.library/'reference.mp4'
        self.source.write_bytes(b'AAAA')

    @staticmethod
    def observe(path):
        return {'shot': 1. if path.read_bytes()==b'AAAA' else 2.}

    def replace_preserving_size_and_mtime(self,path):
        old=path.stat(); path.write_bytes(b'BBBB')
        os.utime(path,ns=(old.st_atime_ns,old.st_mtime_ns))
        self.assertEqual((path.stat().st_size,path.stat().st_mtime_ns),(old.st_size,old.st_mtime_ns))

    def test_local_replacement_cannot_reuse_old_content_digest(self):
        from hashlib import sha256
        measure=mock.Mock(side_effect=self.observe)
        self.assertEqual(self.index.ingest_local(self.library,measure),1)
        self.replace_preserving_size_and_mtime(self.source)
        self.assertEqual(self.index.ingest_local(self.library,measure),1)
        self.assertEqual(measure.call_count,2)
        actual={r['key']:r['profile']['shot'] for r in self.index.retrieve('reference',measured=True,diverse=False)}
        self.assertEqual(actual,{'local:'+sha256(b'AAAA').hexdigest():1.,'local:'+sha256(b'BBBB').hexdigest():2.})

    def test_local_mutation_during_observation_is_not_registered(self):
        def mutate(path):
            self.replace_preserving_size_and_mtime(path)
            return self.observe(path)
        self.assertEqual(self.index.ingest_local(self.library,mutate),1)
        self.assertEqual(self.index.stats()['measured'],0)
        self.assertEqual(self.index.ingest_local(self.library,self.observe),1)
        row=self.index.retrieve('reference',measured=True)[0]
        from hashlib import sha256
        self.assertEqual(row['key'],'local:'+sha256(b'BBBB').hexdigest())
        self.assertEqual(row['profile']['shot'],2.)

    def legacy_editor(self):
        import editor_ai as editor
        self.enterContext(mock.patch.object(editor,'REFDB_PATH',self.home/'refdb.json'))
        self.enterContext(mock.patch.object(editor,'HERE',self.home))
        self.enterContext(mock.patch.object(editor,'_REFDB',{}))
        return editor

    @staticmethod
    def legacy_observe(path):
        import editor_ai as editor
        p=Path(path)
        return {'file':p.name,'version':editor.REFDB_VERSION,'sample_marker':p.read_bytes().decode('ascii'),'cuts':[{}]}

    def test_legacy_same_name_and_size_do_not_alias_distinct_bytes(self):
        editor=self.legacy_editor()
        other=self.home/'other'/self.source.name; other.parent.mkdir(); other.write_bytes(b'BBBB')
        with mock.patch.object(editor,'ref_cut_analysis',side_effect=self.legacy_observe) as measure:
            self.assertEqual(editor.build_ref_db([self.source,other]),2)
            self.assertEqual(editor.build_ref_db([self.source,other]),0)
        self.assertEqual(measure.call_count,2)
        self.assertEqual({r['sample_marker'] for r in editor.load_ref_db(raw=True)['refs'].values()}, {'AAAA','BBBB'})

    def test_legacy_mutation_during_observation_is_not_registered(self):
        editor=self.legacy_editor()
        def mutate(path):
            self.replace_preserving_size_and_mtime(Path(path))
            return self.legacy_observe(path)
        with mock.patch.object(editor,'ref_cut_analysis',side_effect=mutate):
            self.assertEqual(editor.build_ref_db([self.source]),0)
        self.assertFalse(any(r.get('cuts') for r in (editor.load_ref_db(raw=True) or {}).get('refs',{}).values()))
        with mock.patch.object(editor,'ref_cut_analysis',side_effect=self.legacy_observe):
            self.assertEqual(editor.build_ref_db([self.source]),1)

    def test_legacy_failed_observation_remains_retryable(self):
        editor=self.legacy_editor()
        with mock.patch.object(editor,'ref_cut_analysis',side_effect=[None,self.legacy_observe(self.source)]) as measure:
            self.assertEqual(editor.build_ref_db([self.source]),0)
            self.assertEqual(editor.build_ref_db([self.source]),1)
        self.assertEqual(measure.call_count,2)

    def test_existing_profile_survives_failed_refresh_and_unbound_import_unlabels(self):
        self.index.ingest_local(self.library,self.observe)
        prior=self.index.retrieve('reference',measured=True)[0]
        self.assertEqual(prior['measurement_byte_binding'],references.REFERENCE_BYTE_BINDING)
        def mutate(path):
            self.replace_preserving_size_and_mtime(path)
            return {'shot':2.,'ai':{'content':'different bytes'}}
        self.index.ingest_local(self.library,mutate,refresh_semantics=True)
        self.assertEqual(self.index.retrieve('reference',measured=True)[0]['profile'],prior['profile'])
        self.assertEqual(self.index.stats()['measured'],1)
        self.index.ingest_local(self.library,self.observe)
        self.assertEqual(self.index.stats()['measured'],2)
        self.assertTrue(self.index.register_local(self.source,{'shot':2.5}))
        current=[r for r in self.index.retrieve('reference',measured=True,diverse=False) if r['profile']['shot']==2.5][0]
        self.assertNotIn('measurement_byte_binding',current)

    def test_bounded_round_robin_rehash_checks_changed_late_path(self):
        self.source.unlink()
        for i in range(40):(self.library/f'{i:02d}.mp4').write_bytes(b'AAAA')
        self.assertEqual(self.index.ingest_local(self.library,self.observe,limit=40),1)
        late=self.library/'39.mp4'; self.replace_preserving_size_and_mtime(late)
        original=references.source_binding
        for expected in [0,0,1]:
            with mock.patch.object(references,'source_binding',wraps=original) as bind:
                self.assertEqual(self.index.ingest_local(self.library,self.observe,limit=1),expected)
                self.assertLessEqual(bind.call_count,16)
        self.assertEqual(self.index.stats()['measured'],2)

    def test_legacy_unbound_archive_only_after_success_and_preserve_unrelated(self):
        import json
        editor=self.legacy_editor()
        key=f'{self.source.name}|4'
        old={'file':self.source.name,'version':editor.REFDB_VERSION,'sample_marker':'legacy','cuts':[{}]}
        unrelated={'file':'untouched.mp4','version':editor.REFDB_VERSION,'sample_marker':'untouched','cuts':[{}]}
        original={'version':editor.REFDB_VERSION,'refs':{key:old,'untouched.mp4|42':unrelated}}
        editor.REFDB_PATH.write_text(json.dumps(original)); before=editor.REFDB_PATH.read_bytes()
        with mock.patch.object(editor,'ref_cut_analysis',return_value=None):
            self.assertEqual(editor.build_ref_db([self.source]),0)
        self.assertEqual(editor.REFDB_PATH.read_bytes(),before)
        with mock.patch.object(editor,'ref_cut_analysis',side_effect=self.legacy_observe) as measure:
            self.assertEqual(editor.build_ref_db([self.source]),1)
            written=editor.REFDB_PATH.read_bytes()
            self.assertEqual(editor.build_ref_db([self.source]),0)
        self.assertEqual(editor.REFDB_PATH.read_bytes(),written)
        measure.assert_called_once()
        data=editor.load_ref_db(raw=True)
        self.assertEqual(data['historical_unbound_refs'],[{'key':key,'record':old}])
        self.assertEqual(data['refs']['untouched.mp4|42'],unrelated)
        self.assertNotIn(key,data['refs'])
        from hashlib import sha256
        actual=data['refs']['sha256:'+sha256(b'AAAA').hexdigest()]
        self.assertEqual(actual['source_sha256'],sha256(b'AAAA').hexdigest())
        self.assertEqual(actual['measurement_byte_binding'],references.REFERENCE_BYTE_BINDING)
