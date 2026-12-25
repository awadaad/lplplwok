"""A known white frame and click exercise the actual FFmpeg encode/decode path."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
import numpy as np
from studio.timing import anchor


class TimingProbe(unittest.TestCase):
    def test_encoded_marker(self):
        fps = 60
        sample_rate = 48000
        impact = .55
        accent = .5
        speed = np.ones(fps)
        tau, _ = anchor(np.arange(fps)/fps,speed,fps,impact,accent)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            frames = np.zeros((fps,64,64),np.uint8)
            frames[np.argmin(abs(tau-impact))] = 255
            audio = np.zeros(sample_rate,'<f4')
            audio[round(accent*sample_rate)] = .8
            audio.tofile(root/'audio.raw')
            subprocess.run(['ffmpeg','-v','error','-f','rawvideo','-s','64x64','-pix_fmt','gray',
                            '-r',str(fps),'-i','-','-f','f32le','-ar',str(sample_rate),'-ac','1',
                            '-i','audio.raw','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac',
                            'marker.mp4'],input=frames.tobytes(),cwd=root,check=True)
            def decode(*args):
                return subprocess.check_output(['ffmpeg','-v','error','-i','marker.mp4',*args,'-'],cwd=root)
            video = np.frombuffer(decode('-pix_fmt','gray','-f','rawvideo'),np.uint8).reshape(-1,64,64)
            sound = np.frombuffer(decode('-f','f32le'),'<f4')
            frame = int(video.mean((1,2)).argmax())
            sample = int(abs(sound).argmax())
            print(f'Encoded marker at frame {frame}, audio peak at sample {sample}')
            self.assertEqual(frame,30)
            self.assertLessEqual(abs(sample-24000),1)


class SilenceTests(unittest.TestCase):
    def test_sfx_disabled_preserves_silent_source_without_music(self):
        from unittest.mock import patch
        import editor_ai as editor
        plan=[dict(src=0,t0=0.,s=0.,dur=1.,span=1.,sfx="hit")]
        with patch.dict(editor.AUDIO_EXTRAS,{"sfx":False,"bed":False}), \
             patch.object(editor,"synth_hit",side_effect=AssertionError("unrequested sound effect")):
            for mode in ("montage","talk"):
                mix=editor.build_audio(plan,["silent.mp4"],[dict(has_audio=False)],None,mode,1.,
                                       np.random.default_rng(7))
                self.assertEqual(mix.shape,(editor.SR,2))
                self.assertFalse(np.any(mix))


class SourceClockTests(unittest.TestCase):
    def test_round_absolute_beat_once(self):
        from studio.timing import align
        plan = [dict(dur=.49), dict(s=3,src=0,span=1,dur=1,t0=.49,ramp=True)]
        align(plan,['clip'],[dict(duration=5)],dict(beats=[1.01],strength=[1.]),30,
              lambda *args,**kw:[(3.5,1)])
        self.assertEqual(plan[1]['_anchor'], (.5,.5))
        align(plan,[],[],None,30,None)
        self.assertNotIn('_pairs',plan[1])
        self.assertNotIn('_anchor',plan[1])

    def test_alternate_hit_under_speed_limits(self):
        from studio.timing import choose_anchor
        for fps in (24,30,60,120):
            tau = np.arange(fps)/fps
            speed = np.ones(fps)
            impossible = (.95,.5,1.)
            self.assertIsNone(choose_anchor(tau,speed,fps,[impossible]))
            _, pair, (mapped, v) = choose_anchor(tau,speed,fps,[impossible,(.54,.5,.7)])
            self.assertEqual(pair,(.54,.5))
            self.assertAlmostEqual(mapped[fps//2],.54)
            np.testing.assert_array_equal(mapped[[0,-1]],tau[[0,-1]])
            self.assertTrue(np.all((v>=.55)&(v<=1.65)))

    def test_camera_follows_source_during_hold_and_rewind(self):
        from studio.timing import tracked_centers
        path = [(0,.25),(1,.75)]
        times = [0,.5,.5,.25,1]
        np.testing.assert_allclose(tracked_centers(path,times), [.25,.5,.5,.375,.75])

    def test_ease_in_source_time(self):
        speed = np.ones(60)
        speed[20:40] = .15
        tau = np.r_[0,np.cumsum(speed[:-1])/60]
        event = tau[30]+.05
        mapped,v = anchor(tau,speed,60,event,.5)
        self.assertAlmostEqual(mapped[30],event)
        self.assertTrue(np.all((v>=.55*speed)&(v<=1.65*speed)))


class SoundtrackEvidenceTests(unittest.TestCase):
    @staticmethod
    def select(m, **shot):
        from studio.timing import align
        p=dict(s=0.,src=0,span=1.,dur=1.,t0=0.,ramp=True)
        p.update(shot)
        calls=[]
        def detect(*a, **k):
            calls.append(1)
            return [(.52, 1.)]
        align([p],['fixture'],[dict(duration=1.)],m,30,detect)
        return p,calls

    def test_trimmed_nonzero_window_picks_the_measured_action_accent(self):
        from studio.timing import choose_anchor
        m=dict(start=12.,beats=[.4,.6],strength=[.01,.9,.4],
               beats_abs=[.1,12.4,12.6,13.],strength_abs=[1.,.01,.9,.4])
        p,_=self.select(m)
        self.assertEqual(p['_anchor'],(.52,.6))
        best=choose_anchor(np.arange(30)/30,np.ones(30),30,p['_pairs'])
        self.assertIsNotNone(best)
        np.testing.assert_allclose(best[2][0][[0,18,29]], [0,.52,29/30])

    def test_incomplete_or_disagreeing_clocks_do_not_fabricate_an_accent(self):
        for m in (dict(beats=[.4,.6]),dict(beats=[.4,.6],strength=[.9]),
                  dict(start=8,beats=[.4,.6],strength=[1,1],beats_abs=[7.4,7.6],strength_abs=[1,1]),
                  dict(start=8,beats=[.4],beats_abs=[8.6,8.4],strength_abs=[1,1]),
                  dict(beats=[.4],strength=[1],start=float('nan'))):
            with self.subTest(m=m):
                p,calls=self.select(m)
                self.assertEqual((p['anchor_status'],calls),('no measured audio accent',[]))
                self.assertNotIn('_anchor',p)

    def test_barely_measurable_grid_or_silent_excerpt_cannot_force_a_ramp(self):
        for m in (dict(beats=[.4,.6],strength=[0,.01],phrases=[.4],drop=.6),
                  dict(beats=[.4,.6],strength=[float('nan'),float('inf')],drop=.6),
                  dict(start=1.,beats=[.4,.6],strength=[1.,1.],rms=[-8,-10,-99,-100],drop=.6)):
            with self.subTest(m=m):
                p,calls=self.select(m)
                self.assertEqual((p['anchor_status'],calls),('no measured audio accent',[]))

    def test_phrases_and_drop_only_break_ties_on_supported_frames(self):
        base=dict(beats=[.4,.6],strength=[.86,.8])
        for structure in ({'drop':.6},{'phrases':[.6]}):
            p,_=self.select(dict(base,**structure))
            self.assertEqual(p['_anchor'],(.52,.6))
        p,_=self.select(dict(base,drop=.55))   # unaligned structural label
        self.assertEqual(p['_anchor'],(.52,.4))
        p,_=self.select(dict(base,strength=[.86,.01],drop=.6))
        self.assertEqual(p['_anchor'],(.52,.4))

    def test_dialogue_cards_and_deliberate_motion_hold_keep_their_clock(self):
        for special in (dict(dialogue=True),dict(card=True),dict(hits=[(.4,'stutter')]),
                        dict(hits=[(.4,'rewind')]),dict(ramp=False)):
            p,calls=self.select(dict(beats=[.4],strength=[1.],drop=.4),**special)
            self.assertEqual(calls,[])
            self.assertNotIn('_anchor',p)


class ReframeTests(unittest.TestCase):
    def test_isolated_target(self):
        from editor_ai import isolated_focus
        g = np.full((108, 192), 12, np.uint8)
        g[:, 40] = 220
        self.assertIsNone(isolated_focus(g))
        g[30:62, 125:150] = 200
        self.assertAlmostEqual(isolated_focus(g), 137/192)
        self.assertAlmostEqual(isolated_focus(255-g), 137/192)
        g[30:62, 25:50] = 200
        self.assertIsNone(isolated_focus(g))

    def test_guardrails(self):
        from editor_ai import sustained_focus
        for seq in ([None]*10, [.3]*10, [.1,.2,None,None,None,.5,.5,.6],
                    [.1,.12,.15,.8,.82,.84]):
            self.assertIsNone(sustained_focus(seq,15,.3))
        track = sustained_focus([.02,.08,.14,None,.26,.32],15,.3)
        self.assertEqual(len(track),6)
        self.assertEqual(track[0][1],.15)
        self.assertTrue(all(b[1]>=a[1] for a,b in zip(track,track[1:])))

    def test_fixture_target_center(self):
        import cv2
        from editor_ai import isolated_focus
        errors = []
        for i in range(40):
            frame = np.full((108,192),220,np.uint8)
            x = 96+int(60*np.cos(i/12))
            cv2.circle(frame,(x,54),10,10,-1)
            cv2.line(frame,(10,0),(35,107),30,1)
            errors.append(abs(isolated_focus(frame)*192-x))
        self.assertLess(max(errors),2)

    def test_sustained_tracks_across_change(self):
        from editor_ai import sustained_focus
        from studio.timing import tracked_centers
        path = sustained_focus([.2]*8 + [.8]*6, 15, .32)
        np.testing.assert_allclose(tracked_centers(path, [7.5/15,8/15]), [.2,.8])
        self.assertIsNone(sustained_focus([.2]*8 + [.8]*6 + [.2]*6, 15, .32))

    def test_slow_travel_in_narrow_crop(self):
        from editor_ai import sustained_focus
        x = [.50, .51, .52, .525, .525, .525, .52, .52]
        self.assertIsNotNone(sustained_focus(x, 15, .3))
        self.assertIsNone(sustained_focus(x, 15, .65))
        self.assertIsNone(sustained_focus([.5,.51]*4, 15, .3))
        self.assertIsNone(sustained_focus([.5,.525]*4, 15, .3))
        self.assertIsNone(sustained_focus([.5,.5,.5,.525,.5,.5,.5,.5], 15, .3))
        self.assertIsNone(sustained_focus([.5,.5,.5,.5,.5,.5,.5,.525], 15, .3))

    def test_post_roll_cannot_steer_the_previous_shot(self):
        import editor_ai as editor
        from unittest.mock import patch
        images = []
        for x in list(range(56,116,4)) + [155,162]:
            image = np.zeros((108,192,3),np.uint8)
            image[32:75,x-9:x+10] = 220
            images.append(image)
        probes = {5:None, 15:None}
        with patch.object(editor,'ffmpeg_frames',return_value=iter(images)) as decode:
            path = editor.subject_path('test',7,1.,.5,.316,probes=probes)
        self.assertEqual(decode.call_args.kwargs['dur'],1.)
        self.assertIs(probes[5], images[5])
        self.assertIsNone(probes[15])
        self.assertEqual(len(path),15)
        self.assertLess(abs(path[-1][1]*192-112),2)


class ActionClockTests(unittest.TestCase):
    def test_global_zoom_rotation_translation_removed_but_local_action_retained(self):
        from studio.timing import camera_residual,action_energy
        yy,xx=np.mgrid[0:90,0:160]
        flow=np.stack([2+.04*xx-.03*yy, -1+.02*xx+.03*yy],axis=-1).astype(np.float32)
        self.assertLess(float(np.max(abs(camera_residual(flow)))),1e-4)
        self.assertEqual(action_energy(flow),0.)
        local=flow.copy()
        local[28:55,70:102,0]+=4.
        residual=camera_residual(local)
        self.assertGreater(float(residual[40,80,0]),3.)
        self.assertLess(float(abs(residual[5,5,0])),.2)
        self.assertGreater(action_energy(local),2.)

    def test_static_read_edges_and_missing_cut_evidence_do_not_invent_events(self):
        from studio.timing import motion_impulses
        self.assertEqual(motion_impulses(np.ones(20),30),[])
        v=np.zeros(25);v[10]=np.nan
        self.assertEqual(motion_impulses(v,30),[])
        self.assertEqual(motion_impulses(np.full(20,.04),30),[])
        v=np.zeros(30); v[12:16]=2.
        events=motion_impulses(v,30)
        self.assertTrue(events)
        self.assertTrue(all(.25<t<.7 for t,_ in events))
        v[11:17]=np.nan
        self.assertEqual(motion_impulses(v,30),[])

    def test_measured_source_cut_cannot_be_used_as_ramp_anchor(self):
        from studio.timing import align
        p=dict(s=3.,src=0,span=1.,dur=1.,t0=0.,ramp=True)
        align([p],["clip"],[dict(duration=5.,cut_times=[3.5])],dict(beats=[.5],strength=[1.]),30,
              lambda *a,**k:[(3.5,1.),(3.8,.7)])
        self.assertAlmostEqual(p["_anchor"][0],.8)
        self.assertAlmostEqual(p["_anchor"][1],.5)

    def test_decoded_camera_stop_vs_local_motion_stop(self):
        import cv2
        import editor_ai as e
        rng=np.random.default_rng(42)
        tex=cv2.GaussianBlur(rng.integers(10,245,(150,240),dtype=np.uint8),(3,3),0)
        stamp=cv2.GaussianBlur(rng.integers(0,255,(25,25),dtype=np.uint8),(3,3),0)
        results={}
        with tempfile.TemporaryDirectory() as td:
            for mode in ("camera","action"):
                frames=[]
                for k in range(60):
                    x=20+min(k,30)//2
                    g=tex[30:120,x:x+160].copy()
                    if mode=="action":
                        pos=40+min(k,30)
                        g[32:57,pos:pos+25]=stamp
                    frames.append(g)
                p=Path(td)/(mode+".mp4")
                subprocess.run(["ffmpeg","-v","error","-f","rawvideo","-pix_fmt","gray","-s","160x90",
                                "-r","30","-i","-","-c:v","libx264","-preset","ultrafast","-crf","12",
                                "-pix_fmt","yuv420p",str(p)],input=np.array(frames).tobytes(),check=True)
                results[mode]=e.visual_impulses(str(p),0,2,30)
            # Even an overconfident model cannot turn a camera-only pan stop
            # into an action-payoff vote. Actual decoded local motion can.
            import json
            paths=[str(Path(td)/(mode+".mp4")) for mode in ("camera","action")]
            pool=[dict(si=i,t=1.,v=2-i) for i in range(2)]
            analyses=[dict(dur=2.,scene=np.zeros(8),motion=np.ones(8),
                           facesize=np.zeros(8),cut_times=[]) for _ in paths]
            center={i:e.grab_frame(path,1.) for i,path in enumerate(paths)}
            def ask(prompt,**kw):
                cards=json.loads(prompt.split("Data: ",1)[1])["cards"]
                return dict(observations=[dict(n=c["n"],role="payoff",same_subject=True,clear=True,
                    before="Rectangle approaching",after="Rectangle stopped") for c in cards])
            observed=e.observe_action_rows(pool,center,analyses,paths,{},ask)
            self.assertNotIn(0,observed)
            self.assertIn(1,observed)
            self.assertLessEqual(abs(observed[1]["measured_impulse"]-1.),.16)
        self.assertEqual(results["camera"],[])
        self.assertTrue(results["action"])
        self.assertLessEqual(abs(results["action"][0][0]-1.),.14)


class StaticTailRenderTests(unittest.TestCase):
    def test_decoded_render_removes_static_tail_without_timing_or_anchor_loss(self):
        from unittest import mock
        import editor_ai as editor
        from studio import critic,director,competition
        import copy
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            rng=np.random.default_rng(42)
            sources=[]
            for i in range(2):
                texture=rng.integers(30,225,(16,16,3),dtype=np.uint8).repeat(8,0).repeat(8,1)
                frames=np.array([np.roll(texture,3*(min(j,44) if i==0 else j),axis=1) for j in range(150)])
                src=root/f"source-{i}.mp4"
                subprocess.run(["ffmpeg","-v","error","-f","rawvideo","-pix_fmt","bgr24","-s","128x128",
                                "-r","30","-i","-","-c:v","libx264","-pix_fmt","yuv420p",str(src)],
                               input=frames.tobytes(),check=True)
                sources.append(str(src))
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-t","4",
                            "-c:a","aac",str(root/"audio_master.m4a")],check=True)
            infos=[editor.media_info(p) for p in sources]
            base=[editor.shot(0,0.,2.8,t0=0.,no_track=True,zi=0.,story_phase="hook",
                              story_target=dict(source=0,at=1.0)),
                  editor.shot(1,2.,1.2,t0=2.8,no_track=True,zi=0.,story_phase="resolution",
                              story_target=dict(source=1,at=2.5))]
            story=dict(status="directed",anchors=dict(hook=dict(source=0,at=1.0),resolution=dict(source=1,at=2.5)))
            style=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,
                       vignette=False,sharpen=0.)
            def render_check(plan,name):
                out=root/name
                editor.render(plan,sources,infos,root,"silent.wav",None,out,dict(style),"crop",None,None)
                qc=editor.qc_render(out,plan,[],4.,srcs=sources,out_ar=1.)
                m=competition.inspect_render(dict(path=str(out),fps=30,duration=4.,
                  timeline=plan,qc=qc,intentional_silence=True,story_alignment=director.story_alignment(plan,story)))
                return qc,m
            with mock.patch.multiple(editor,W=128,H=128,FPS=30,_ENC="libx264"), \
                 mock.patch.object(editor,"master_audio",return_value="audio_master.m4a"):
                old,m=render_check(copy.deepcopy(base),"before.mp4")
                self.assertIn(0,old["frozen"],old)
                new_plan=director.trim_static_tail(base,0,old,30)
                self.assertIsNotNone(new_plan,old)
                new,n=render_check(new_plan,"after.mp4")
            self.assertTrue(critic.accept_shot_repair(old,new),(old,new))
            self.assertNotIn(0,new["frozen"],new)
            self.assertEqual(m["audio_hash"],n["audio_hash"])
            self.assertEqual(m["frames"],n["frames"])
            self.assertEqual(n["frames"],120)
            self.assertTrue(director.preserves_story(director.story_alignment(base,story),
                                                     director.story_alignment(new_plan,story)))
            print("Decoded static-tail repair:",old["notes"],"->",new["notes"])


class FitMotionRepairTests(unittest.TestCase):
    def test_fit_retime_preserves_anchor_and_moves_only_one_unanchored_window(self):
        import copy
        from unittest import mock
        import editor_ai as e
        from studio import director
        a=e.shot(0,4.483077770482177,3.283844459035646,t0=0.,zoom="slam",
                 story_phase="hook",story_target=dict(source=0,at=6.125))
        b=e.shot(1,0.,1.54,t0=a["dur"],story_phase="payoff",story_target=dict(source=1,at=.875))
        c=e.shot(0,7.7,2.3644726940585272,t0=a["dur"]+b["dur"],zoom="push")
        plan=[a,b,c]
        before=copy.deepcopy(plan)
        ans=[dict(dur=12.,motion=np.ones(50),scene=np.zeros(50)),
             dict(dur=12.,motion=np.ones(50),scene=np.zeros(50))]
        infos=[dict(w=854,h=480,duration=12.,has_audio=False)]*2
        qc=dict(frozen=[0],freeze_causes=[(2.,1.3,0,"static")])
        with mock.patch.multiple(e,W=480,H=854), mock.patch.object(e,"crop_center",return_value=(.5,.5,False)):
            proposal=e.propose_fit_motion_repair(plan,0,qc,ans,infos)
            self.assertIsNotNone(proposal)
            new,audit=proposal
            self.assertEqual(plan,before)
            self.assertEqual(new[1],b)
            self.assertEqual(audit["relocated"]["shot"],2)
            self.assertGreaterEqual(new[2]["s"],new[0]["s"]+new[0]["span"]+.049)
            self.assertEqual([x["t0"] for x in new],[x["t0"] for x in plan])
            self.assertEqual([x["dur"] for x in new],[x["dur"] for x in plan])
            self.assertEqual(director.retained_story_points(new[0]),(6.125,))
            self.assertAlmostEqual((6.125-new[0]["s"])/new[0]["speed"],6.125-a["s"])
            # Refuse a collision with any retained narrative anchor, timed
            # effects, missing source margin, or identity-sensitive material.
            for patch in ({"story_target":dict(source=0,at=9.)},{"hits":[(.1,"flash")]}):
                q=copy.deepcopy(plan);q[2].update(patch)
                self.assertIsNone(e.propose_fit_motion_repair(q,0,qc,ans,infos))
            self.assertIsNone(e.propose_fit_motion_repair(plan,0,dict(frozen=[0],freeze_causes=[(2.,1.3,0,"pipeline")]),ans,infos))
            self.assertIsNone(e.propose_fit_motion_repair(plan,0,qc,[dict(ans[0],needs_id=True),ans[1]],infos))
            self.assertIsNone(e.propose_fit_motion_repair(plan,0,qc,ans,[dict(infos[0],duration=10.),infos[1]]))
            self.assertIsNone(e.propose_fit_motion_repair(plan,0,qc,ans,[dict(infos[0],has_audio=True),infos[1]]))
            q=copy.deepcopy(plan);q[0]["story_target"]["temporal"]=dict(source=0,measured_impulse=6.5)
            self.assertIsNone(e.propose_fit_motion_repair(q,0,qc,ans,infos))
            q=copy.deepcopy(plan);q[0]["ramp"]=True
            self.assertIsNone(e.propose_fit_motion_repair(q,0,qc,ans,infos))


class RenderedStoryEvidenceTests(unittest.TestCase):
    def test_actual_reader_fallback_is_not_the_requested_time(self):
        from unittest import mock
        import editor_ai as e
        frames=[np.zeros((16,16,3),np.uint8),np.full((16,16,3),80,np.uint8)]
        with mock.patch.object(e,"ffmpeg_frames",side_effect=lambda *a,**k:iter(frames)):
            reader=e.ShotReader("fixture",16,16,0,3,30)
            self.assertEqual(reader.get(2.,False)[0,0,0],80)
            self.assertTrue(reader.ended)
            self.assertAlmostEqual(reader.sample_time,1/30)

    def test_decoded_render_checks_order_and_truncated_anchor(self):
        from unittest import mock
        import copy
        import editor_ai as e
        from studio import director,competition
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            src=root/"source.mp4"
            subprocess.run([e.FFMPEG,"-v","error","-f","lavfi","-i",
                            "testsrc2=s=128x128:r=30:d=3","-an","-c:v","libx264",
                            str(src)],check=True)
            subprocess.run([e.FFMPEG,"-v","error","-f","lavfi","-i",
                            "anullsrc=r=48000:cl=stereo","-t","3","-c:a","aac",
                            str(root/"audio_master.m4a")],check=True)
            info=e.media_info(src)
            style=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,
                       vignette=False,sharpen=0.)
            story=dict(status="directed",anchors={name:dict(source=0,at=i+.4)
                      for i,name in enumerate(director.STORY_PHASES)})
            plan=[e.shot(0,float(i),1.,t0=float(i),no_track=True,zi=0.,
                         story_phase=name,story_target=story["anchors"][name])
                  for i,name in enumerate(director.STORY_PHASES)]
            def render_check(plan,name):
                out=root/name
                e.render(plan,[str(src)],[info],root,"silent.wav",None,out,
                         dict(style),"crop",None,None)
                qc=e.qc_render(out,plan,[],3.)
                evidence=director.story_alignment(plan,story,rendered=True)
                m=competition.inspect_render(dict(path=str(out),fps=30,duration=3.,
                     timeline=plan,qc=qc,intentional_silence=True,story_alignment=evidence))
                return evidence,m
            with mock.patch.multiple(e,W=128,H=128,FPS=30,_ENC="libx264"), \
                 mock.patch.object(e,"master_audio",return_value="audio_master.m4a"):
                good,m=render_check(copy.deepcopy(plan),"ordered.mp4")
                self.assertTrue(all(x["retained"] for x in good),good)
                self.assertEqual([x["output_frame"] for x in good],[12,42,73])
                swapped=copy.deepcopy(list(reversed(plan)))
                for i,p in enumerate(swapped): p["t0"]=float(i)
                reverse,n=render_check(swapped,"reversed.mp4")
                self.assertTrue(all(not x["retained"] for x in reverse),reverse)
                self.assertEqual(m["audio_hash"],n["audio_hash"])
                self.assertEqual(m["frames"],n["frames"])
                self.assertFalse(director.preserves_story(good,reverse))
                # Planned window includes an anchor whose source is actually
                # exhausted; the renderer compresses its map to the real end.
                missing_story=dict(status="directed",anchors=dict(hook=dict(source=0,at=3.5)))
                missing=[e.shot(0,2.5,2.,t0=0.,no_track=True,zi=0.,story_phase="hook",
                                story_target=missing_story["anchors"]["hook"])]
                self.assertTrue(director.story_alignment(missing,missing_story)[0]["retained"])
                e.render(missing,[str(src)],[info],root,"silent.wav",None,root/"truncated.mp4",
                         dict(style),"crop",None,None)
                evidence=director.story_alignment(missing,missing_story,rendered=True)
                self.assertFalse(evidence[0]["retained"],evidence)
                self.assertEqual(evidence[0]["rendered_evidence"],"outside tolerance")
                self.assertGreater(evidence[0]["source_error_s"],.5)


class SourceQualityEvidenceTests(unittest.TestCase):
    def setUp(self):
        from editor_ai import quality_scores, quality_advisories
        self.score = quality_scores
        self.advice = quality_advisories
        self.visual = dict(q_ratio=[.34]*12, q_lap=[120]*12, q_mf=[4]*12,
                           q_lum=[100]*12, q_p95=[190]*12)
        self.extra = dict(h_native=1080,block=1.3,eff_fps=30)

    def test_motion_and_edge_evidence_does_not_discard_real_scenery(self):
        baseline = self.score(self.visual,self.extra)
        uncertain = dict(self.visual,q_content=.4,q_wm=.08,q_border_ui=.05)
        observed = self.score(uncertain,self.extra)
        np.testing.assert_array_equal(baseline[0], observed[0])
        self.assertEqual(baseline[1:],observed[1:])
        self.assertEqual(len(self.advice(uncertain)),3)
        self.assertTrue(all("unverified" in line for line in self.advice(uncertain)))
        self.assertEqual(self.advice(self.visual),[])

    def test_resolution_compression_and_frame_rate_still_penalized(self):
        uncertain = dict(self.visual,q_content=.4,q_wm=.08)
        baseline = self.score(uncertain,self.extra)
        for extra, reason in [(dict(h_native=240),"resolution"),
                              (dict(block=2.2),"compression"),
                              (dict(eff_fps=10),"frame rate")]:
            result = self.score(uncertain,dict(self.extra,**extra))
            self.assertLess(result[1],baseline[1]-.3)
            self.assertIn(reason,result[2])
        result = self.score(dict(uncertain,q_area=.25),self.extra)
        self.assertLess(result[1],baseline[1])
        result = self.score(dict(uncertain,q_ratio=[.2]*12),self.extra)
        self.assertIn("sharpness",result[2])


class TerminalPictureEvidenceTests(unittest.TestCase):
    def test_quiet_subject_and_verified_black_are_separate(self):
        from editor_ai import terminal_picture_evidence
        motion=[4.]*24+[.1]*12+[0.]*12
        lum=[100.]*36+[0.]*12
        detail=[100.]*36+[.1]*12
        p95=[180.]*36+[0.]*12
        dead, advice=terminal_picture_evidence(12.,motion,lum,detail,p95)
        self.assertEqual(dead,9.)
        self.assertIn('quiet or dark closing picture (outro unverified)',advice)
        self.assertEqual(terminal_picture_evidence(9.,motion[:36],lum[:36],detail[:36],p95[:36])[0],10.)

    def test_dark_detail_or_incomplete_observation_does_not_trim(self):
        from editor_ai import terminal_picture_evidence
        for lum,detail,p95 in ((7.,30.,70.),(7.,.1,50.),(25.,.1,40.)):
            self.assertEqual(terminal_picture_evidence(8.,[.1]*32,[lum]*32,[detail]*32,[p95]*32)[0],9.)
        self.assertEqual(terminal_picture_evidence(10.,[0.]*16,[0.]*16,[0.]*16,[0.]*16)[0],11.)
        self.assertEqual(terminal_picture_evidence(8.,[0.]*32,[0.]*32,[0.]*32,[0.]*32)[0],9.)

    def test_terminal_black_must_be_contiguous_and_sustained(self):
        from editor_ai import terminal_picture_evidence
        motion=[1.]*32
        lum=[90.]*27+[0.,0.,90.,0.,0.]
        detail=[80.]*27+[0.,0.,80.,0.,0.]
        p95=[150.]*27+[0.,0.,150.,0.,0.]
        self.assertEqual(terminal_picture_evidence(8.,motion,lum,detail,p95)[0],9.)

    def test_closing_cards_obey_clean_windows_and_blocked_moments(self):
        from editor_ai import closing_observation_candidates
        an=dict(dur=12.,dead_from=10.,cut_times=[5.,7.8],score=np.zeros(48),
                scene=np.zeros(48),motion=np.ones(48),facesize=np.zeros(48),
                qadvisories=['quiet or dark closing picture (outro unverified)'])
        cands=[dict(si=0,t=t,v=v) for t,v in ((3.,9.),(7.5,8.),(8.625,-2.),(9.75,9.))]
        self.assertEqual(closing_observation_candidates([an],cands,1.478),[cands[2]])
        self.assertEqual(closing_observation_candidates([an],cands,1.478,blocked=[(0,8.625)]),[])
        self.assertEqual(closing_observation_candidates([dict(an,qadvisories=[])],cands,1.478),[])
        self.assertEqual(closing_observation_candidates([dict(an,broll=True)],cands,1.478),[])


class DialogueEffectPriorityTests(unittest.TestCase):
    """Numeric detector envelopes and all-zero mocked media, no generated sound."""

    def test_numeric_voice_envelope_preserves_attack_release_and_silent_gaps(self):
        import editor_ai as e
        hop = e.SR // 100
        rms = np.r_[np.zeros(50), np.full(100, 0.08), np.zeros(200)]
        duck = e._speech_duck_from_rms(rms, len(rms) * hop, hop)
        self.assertEqual(duck[0], 0.)
        self.assertEqual(duck[int(.4 * e.SR)], 0.)
        self.assertGreater(float(duck[e.SR]), .999)
        self.assertGreater(float(duck[int(1.55 * e.SR)]), .8)
        self.assertLess(float(duck[-1]), .01)
        self.assertTrue(np.all((duck >= 0.) & (duck <= 1.)))
        self.assertLess(float(np.max(abs(np.diff(duck)))), .001)
        self.assertFalse(np.any(e._speech_duck_curve(np.zeros((e.SR, 2), np.float32))))

    def test_all_four_opted_in_effects_use_the_foreground_gain(self):
        import editor_ai as e
        from unittest.mock import patch
        sr = e.SR
        total = 4.
        N = int(total * sr) + sr // 5
        plan = [dict(src=0, t0=0., s=0., dur=1., span=1., dialogue=True),
                dict(src=0, t0=1., s=1., dur=2., span=2., dialogue=True, sfx='whoosh'),
                dict(src=0, t0=3., s=3., dur=1., span=1., dialogue=True, sfx='hit', is_drop=True)]
        # Feed measured RMS evidence only, not a synthesized speech signal.
        rms = np.r_[np.zeros(20), np.full(340, .08), np.zeros(60)]
        duck = e._speech_duck_from_rms(rms, N, sr // 100)
        expected = (1 - (.62 / .85) * duck).astype(np.float32)
        zero = lambda dur: np.zeros((int(dur * sr), 2), np.float32)
        with patch.dict(e.AUDIO_EXTRAS, {'sfx': True, 'bed': False}), \
             patch.object(e, 'load_audio', return_value=zero(3)), \
             patch.object(e, '_speech_duck_curve', return_value=duck), \
             patch.object(e, 'synth_whoosh', return_value=zero(.4)), \
             patch.object(e, 'synth_hit', return_value=zero(.5)), \
             patch.object(e, 'synth_riser', return_value=zero(2.2)), \
             patch.object(e, 'synth_sub', return_value=zero(1.3)), \
             patch.object(e, '_add_sound_effect', wraps=e._add_sound_effect) as add:
            out = e.build_audio(plan, ['silent'], [{'has_audio': True}],
                                {'start': 0., 'audio': zero(total + .2)}, 'montage', total,
                                np.random.default_rng(1), breaks=[(2.8, 3.)], outro=False, drop_fx='hard')
        self.assertEqual(len(add.call_args_list), 4)
        offsets = []
        for call in add.call_args_list:
            offsets.append(call.args[2])
            env = call.kwargs.get('speech_gain', call.args[4] if len(call.args) > 4 else None)
            np.testing.assert_array_equal(env, expected)
            self.assertLess(float(env[int(2 * sr)]), .28)
        self.assertEqual(offsets, [int((2.8-2.2)*sr), int(3*sr),
                                   int((1-.7*.4)*sr), int(3*sr)])
        self.assertEqual(out.shape, (4 * sr, 2))
        self.assertFalse(np.any(out))
        self.assertAlmostEqual(float(expected[2*sr]), .23/.85, places=5)

    def test_effect_gain_uses_edit_clock_after_preroll_and_tail_clipping(self):
        import editor_ai as e
        gains = []
        class GainSpy(np.ndarray):
            def __mul__(self, value):
                gains.append(np.asarray(value).copy())
                return super().__mul__(value)
        zero = np.zeros((6, 2), np.float32).view(GainSpy)
        mix = np.zeros((8, 2), np.float32)
        priority = np.linspace(.27, 1., len(mix), dtype=np.float32)
        e._add_sound_effect(mix, zero, -2, .5, priority)
        e._add_sound_effect(mix, zero, 6, .5, priority)
        e._add_sound_effect(mix, zero, 9, .5, priority)
        self.assertEqual(len(gains), 2)
        np.testing.assert_array_equal(gains[0], .5 * priority[0:4, None])
        np.testing.assert_array_equal(gains[1], .5 * priority[6:8, None])
        self.assertFalse(np.any(mix))

    def test_original_only_dialogue_windows_are_not_all_source_sound(self):
        import editor_ai as e
        from unittest.mock import patch
        sr = e.SR
        plan = [dict(src=0, t0=0., s=0., dur=1., span=1., sfx='whoosh'),
                dict(src=1, t0=1., s=1., dur=1., span=1., dialogue=True, sfx='hit'),
                dict(src=2, t0=2., s=0., dur=1., span=1., dialogue=True)]
        infos = [{'has_audio': True}, {'has_audio': True}, {'has_audio': False}]
        load = np.zeros((sr + 1000, 2), np.float32)
        with patch.dict(e.AUDIO_EXTRAS, {'sfx': True, 'bed': False}), \
             patch.object(e, 'load_audio', return_value=load), \
             patch.object(e, '_speech_duck_curve', wraps=e._speech_duck_curve) as curve, \
             patch.object(e, 'synth_hit', return_value=np.zeros((100, 2), np.float32)), \
             patch.object(e, 'synth_whoosh', return_value=np.zeros((100, 2), np.float32)), \
             patch.object(e, '_add_sound_effect', wraps=e._add_sound_effect) as add:
            for mode in ('montage', 'talk'):
                out = e.build_audio(plan, ['silent']*3, infos, None, mode, 3., np.random.default_rng(2))
                self.assertFalse(np.any(out))
                self.assertEqual(curve.call_args.args[1], [(sr, 2*sr)] if mode=='montage' else None)
                self.assertEqual(add.call_args.args[3], 1.)
                np.testing.assert_array_equal(add.call_args.args[4], np.ones(3*sr+sr//5))
        with patch.dict(e.AUDIO_EXTRAS, {'sfx': False, 'bed': False}), \
             patch.object(e, 'load_audio', return_value=load), \
             patch.object(e, '_speech_duck_curve', side_effect=AssertionError('unneeded sidechain')), \
             patch.object(e, 'synth_hit', side_effect=AssertionError('unrequested effect')), \
             patch.object(e, 'synth_whoosh', side_effect=AssertionError('unrequested effect')):
            out=e.build_audio(plan, ['silent']*3, infos, None, 'montage', 3., np.random.default_rng(2))
            self.assertFalse(np.any(out))

    def test_talk_without_music_retains_requested_gain_in_gaps_and_ducks_speech(self):
        import editor_ai as e
        from unittest.mock import patch
        sr=e.SR
        N=2*sr+sr//5
        plan=[dict(src=0,t0=0.,s=0.,dur=1.,span=1.,sfx='hit'),
              dict(src=0,t0=1.,s=1.,dur=1.,span=1.,sfx='hit')]
        duck=e._speech_duck_from_rms(np.r_[np.zeros(50),np.full(150,.08),np.zeros(20)],N,sr//100)
        with patch.dict(e.AUDIO_EXTRAS, {'sfx': True, 'bed': False}), \
             patch.object(e, 'load_audio', return_value=np.zeros((sr+1000,2),np.float32)), \
             patch.object(e, '_speech_duck_curve', return_value=duck), \
             patch.object(e, 'synth_hit', return_value=np.zeros((sr//2,2),np.float32)), \
             patch.object(e, '_add_sound_effect', wraps=e._add_sound_effect) as add:
            out=e.build_audio(plan,['silent'],[{'has_audio':True}],None,'talk',2.,np.random.default_rng(2))
        self.assertEqual(add.call_count,2)
        self.assertEqual(add.call_args_list[0].args[3],1.)
        g=add.call_args_list[0].args[4]
        self.assertEqual(g[0],1.)
        self.assertAlmostEqual(float(g[sr]),.08/.30,places=4)
        self.assertFalse(np.any(out))
