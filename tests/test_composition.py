import json
import unittest
from unittest import mock

import numpy as np

from studio.composition import FramingSample, Track, Reveal, direct, review


class CompositionTests(unittest.TestCase):
    def test_subframe_and_clamping(self):
        track = Track(((0.,1.), (.5,1.1),(1.,1.)), 1., 1.1, (.25,.25,.75,.75))
        self.assertEqual([track.sample(t) for t in (-1,0,.5,1,1.2)], [1.,1.,1.1,1.,1.])
        self.assertAlmostEqual(track.sample(.5/60),1+.1/60)
        self.assertAlmostEqual(track.sample(.75),1.05)

    def test_invalid_keyframes(self):
        for keys in [(), ((0.,2.),), ((0.,1.),(0.,1.)), ((float('nan'),1.),), ((-1.,1.),)]:
            with self.assertRaises(ValueError):
                Track(keys,1.,1.2)
        with self.assertRaises(ValueError):
            Track(((0.,1.),),1.,1.2,(0,0,1,1.5))

    def test_framing_and_determinism(self):
        layer = Reveal.at(.4, 1.)
        close = np.full((640,360,3),100,np.uint8)
        source = np.zeros((360,640,3),np.uint8)
        source[172:188,412:428] = 220
        def draw(t):
            return layer.composite(close, source, t, 420, 180)
        self.assertIs(draw(.01),close)
        self.assertIs(draw(1.),close)
        self.assertEqual(draw(.4)[320,180,0],220)
        self.assertLess(draw(.4)[5,5,0],100)
        self.assertTrue(np.all(close==100))
        for t in np.arange(60)/60:
            self.assertTrue(1 <= layer.camera.sample(t) <= 1.15)
            np.testing.assert_array_equal(draw(t),draw(t))

    def test_one_measured_hit_after_rounding(self):
        plan = [dict(src=0,dur=.49),dict(src=0,dur=1.),dict(src=0,dur=1.5)]
        info = [dict(w=640,h=360)]
        music = [(.2,1.),(1.01,.8),(2.1,.4)]
        direct(plan,info,music,30,'aura',True)
        self.assertEqual([s.get('reveal_s') for s in plan],[None,.5,None])
        direct(plan,info,music,30,'sad',True)
        self.assertFalse(any('reveal_s' in s for s in plan))

    def test_skip_conflicting_shots(self):
        for key in ('tmpl','card','censor','fx3d','echo','dialogue','loop_tail','dutch'):
            plan = [dict(src=0,dur=2.,**{key:True})]
            direct(plan,[dict(w=640,h=360)],[(.5,1.)],30,'hard',True)
            self.assertNotIn('reveal_s',plan[0])

    def test_no_double_zoom(self):
        from editor_ai import camera
        layer = Reveal.at(.45,1.)
        shot = dict(zoom='shake',impact=True,beats=[.45],base=1.5,_reveal=layer)
        self.assertEqual(camera(shot,.45,1.,0), (1.13,0.,0.,0.))

    def test_skip_missing_attack_or_landscape(self):
        plan = [dict(src=0,dur=2.)]
        for events, portrait in (([],True), ([(.4,1)],False), ([(.3,float("nan"))],True)):
            direct(plan,[dict(w=640,h=360)],events,30,'aura',portrait)
            self.assertNotIn('reveal_s',plan[0])

    def test_content_is_continuous_across_panel_edges(self):
        layer = Reveal.at(.45,1.3)
        source = np.zeros((360,640,3),np.uint8)
        source[130:230,270:370] = 255
        close = np.zeros((640,360,3),np.uint8)
        close[220:420,80:280] = 255
        for t in np.arange(78)/60:
            frame = layer.composite(close, source, t, 320, 180)
            active = frame[:,180,0] > 170
            self.assertTrue(active[320])
            self.assertEqual(np.count_nonzero(np.diff(active)),2)


class FramingReviewTests(unittest.TestCase):
    def setUp(self):
        self.layer = Reveal.at(.5, 1.)
        self.indices = self.layer.probes(30, np.arange(30)/30)
        scale = 640/360
        self.clean = np.float32([[scale,0,180-320*scale], [0,scale,0]])

    def choose(self, width, height=120, positions=(320,320,320)):
        samples = []
        for (i, _), x in zip(self.indices, positions):
            bounds = (x-width/2, 180-height/2, x+width/2, 180+height/2)
            samples.append(FramingSample(i/30,320,180,bounds,self.clean))
        layer, report = review(self.layer,(360,640),(640,360),samples,'contrast')
        json.dumps(report, allow_nan=False)
        return layer, report

    def test_select_tightest_complete_view(self):
        medium, report = self.choose(250)
        self.assertEqual(report['decision'], 'medium')
        self.assertAlmostEqual(report['retained']['clean'][1], 202.5/250)
        self.assertEqual(report['retained']['medium'], [1.]*3)
        wide, report = self.choose(330)
        self.assertEqual(report['decision'], 'wide')
        self.assertGreater(medium.ratio, wide.ratio)
        # Verify the rendered strip actually has the measured width.
        source = np.zeros((360,640,3),np.uint8)
        source[120:240,195:445] = 255
        close = np.zeros((640,360,3),np.uint8)
        for layer, expected in ((medium,275),(wide,200)):
            image = layer.composite(close, source, .5, 320, 180)
            self.assertAlmostEqual(np.count_nonzero(image[320,:,0] > 127), expected, delta=1)

    def test_no_gain_or_unreadable(self):
        for width, height in ((100,80), (208,80), (250,20), (480,120)):
            layer, report = self.choose(width,height)
            self.assertIsNone(layer)
            self.assertEqual(report['decision'], 'clean')
        self.assertEqual(self.choose(100)[1]['reason'], 'already framed')

    def test_peak_alone_cannot_win(self):
        # At peak the wide option fits, but the hold crops a moving subject.
        layer, report = self.choose(330,positions=(320,320,415))
        self.assertIsNone(layer)
        self.assertEqual(report['retained']['wide'][1],1.)
        self.assertLess(report['retained']['wide'][2],.96)

    def test_projection_includes_camera_roll(self):
        from studio.composition import _coverage
        # A quarter turn places the long edge across the narrow crop.
        amount, width, height = _coverage((0,0,20,80), np.float32([[0,-1,50],[1,0,30]]), 20, 80)
        self.assertAlmostEqual(amount,.25)
        self.assertEqual((width,height),(80.,20.))

    def test_transition_loss_requires_all_shutter_views_and_no_reflected_region(self):
        from studio.composition import transition_region_loss
        # Normally framed readable region. Effect translates the viewport
        # fully away while remaining inside the source image.
        region=(510,145,555,205)
        normal=np.float32([[.9,0,-342],[0,.9,-2]])
        clipped=np.float32([[.9,0,-170],[0,.9,-2]])
        proof=transition_region_loss(region,(180,320),(960,360),[normal],[clipped])
        self.assertIsNotNone(proof)
        self.assertEqual(proof["effect_max"],0.)
        self.assertIsNone(transition_region_loss(region,(180,320),(960,360),
                         [normal,normal],[clipped,normal]))  # any visible subframe abstains
        reflected=np.float32([[.9,0,20],[0,.9,-2]])
        self.assertIsNone(transition_region_loss(region,(180,320),(960,360),[normal],[reflected]))
        self.assertIsNone(transition_region_loss(region,(180,320),(960,360),[clipped],[normal]))

    def test_missing_and_unstable_regions(self):
        self.assertIsNone(self.choose(250,positions=(320,320))[0])
        self.assertEqual(self.choose(240,positions=(180,320,320))[1]['reason'], 'unstable subject')
        self.assertIsNone(self.choose(240,positions=(np.nan,320,320))[0])

    def test_probes_follow_retiming(self):
        tau = np.linspace(0, .6, 30)
        tau[15] = .14
        indices = self.layer.probes(30, tau)
        self.assertEqual(indices[1],(15,2))
        self.assertGreater(indices[0][1],indices[1][1])
        self.assertLess(indices[1][1],indices[2][1])

    def test_replanning_clears_entire_review(self):
        shot = dict(src=0,dur=2.,_reveal=self.layer,reveal_s=.5,reveal_review={'decision':'wide'})
        direct([shot],[dict(w=640,h=360)],[],30,'hard',True)
        self.assertEqual(shot, dict(src=0,dur=2.))

    def test_bar_removal_and_distractors(self):
        from editor_ai import review_bounds
        image = np.zeros((100,200,3),np.uint8)
        image[30:70,80:120] = 230
        box = (.1,.1,.9,.9)
        for frame in (image, 255-image):
            self.assertEqual(review_bounds(frame,box,640,320,False), (240,80,400,240))
        image[30:70,25:65] = 230
        self.assertIsNone(review_bounds(image,box,640,320,False))

    def test_face_prior_never_falls_back_to_bright_object(self):
        from editor_ai import review_bounds
        image = np.zeros((108,192,3),np.uint8)
        image[30:70,80:120] = 230
        with mock.patch('editor_ai.face_detector') as detector:
            detector.return_value = None
            args = image,(0,0,1,1),192,108,True
            self.assertIsNone(review_bounds(*args))
            detector.assert_called_once_with(192,108,download=False)
            detector.return_value = mock.Mock()
            face = [60,25,48,54,.96]
            for found in ([face,face], [[60,25,48,54,.75]], None):
                detector.return_value.detect.return_value = (1,found)
                self.assertIsNone(review_bounds(*args))
            detector.return_value.detect.return_value = (1,[face])
            self.assertEqual(review_bounds(*args), (60,25,108,79))

    def test_review_uses_ordinary_camera_and_shared_tracker(self):
        import editor_ai as editor
        images = [np.zeros((108,192,3),np.uint8) for _ in range(18)]
        for im in images:
            im[42:66,66:126] = 255
        probes = {index:None for _,index in self.indices}
        with mock.patch.object(editor,'ffmpeg_frames',return_value=iter(images)) as decode:
            editor.subject_path('test',0,1,.5,.3,probes=probes)
            decode.assert_called_once()
        self.assertEqual(len(probes),3)
        self.assertTrue(all(frame is images[k] for k,frame in probes.items()))
        with mock.patch.multiple(editor, W=360, H=640, FPS=30):
            shot = dict(dur=1., zoom='static', zi=0., _reveal=self.layer)
            def run():
                return editor.review_reveal(shot,0,self.indices,probes,None,(0,0,1,1),640,360,320,180)
            self.assertIsNone(run()[0])
            shot['base'] = 1.3
            self.assertEqual(run()[1]['decision'], 'medium')
            self.assertIs(shot['_reveal'],self.layer)
            probes[self.indices[1][1]] = None
            self.assertIsNone(run()[0])

    def test_history_old_and_new(self):
        from studio.dashboard import framing_note
        self.assertEqual(framing_note({}), '—')
        self.assertEqual(framing_note({'timeline':[{'t0':1}]}), '—')
        shot = dict(t0=2.512, reveal_review=dict(self.choose(100)[1], at_s=3.0))
        self.assertEqual(framing_note({'timeline':[shot]}), '3.00s · clean · already framed')


class NominatedRevealTests(unittest.TestCase):
    def test_nomination_must_be_measured_and_eligible(self):
        from studio.composition import direct
        plan=[dict(dur=2.,src=0),dict(dur=2.,src=0)]
        info=[dict(w=1920,h=1080)]
        events=[(1.,.5),(2.8,1.)]
        direct(plan,info,events,30,"aura",True,preferred=0)
        self.assertIn("reveal_s",plan[0])
        self.assertNotIn("reveal_s",plan[1])
        plan[0]["card"]=True
        direct(plan,info,events,30,"aura",True,preferred=0)
        self.assertNotIn("reveal_s",plan[0])
        self.assertIn("reveal_s",plan[1])


class ForegroundLayerTests(unittest.TestCase):
    def setUp(self):
        y,x=np.mgrid[:128,:128]
        self.image=np.stack([((x+y)%8)*25+15,((x-y)%8)*25+15,np.full_like(x,45)],axis=-1).astype(np.uint8)
        self.image[36:92,43:85]=[20,40,230]
        self.mask=np.zeros((128,128),np.float32)
        self.mask[36:92,43:85]=1

    def test_both_treatments_preserve_foreground_and_avoid_edge_spill(self):
        from studio.composition import ForegroundTreatment
        for op in ("depth_focus","background_tone"):
            treatment=ForegroundTreatment(op)
            for i in range(30):
                frame=treatment.apply(self.image,self.mask,i/30,1.)
                np.testing.assert_array_equal(frame[self.mask>0],self.image[self.mask>0])
                if i==15:
                    self.assertGreater(float(np.abs(frame[:24].astype(float)-self.image[:24]).mean()),5)
                    # Defocus may not introduce the foreground's red outside
                    # the mask. Tone legitimately changes channels, but the
                    # background result must be independent of subject color.
                    if op=="depth_focus":
                        self.assertLessEqual(int(frame[50,32,2]),45)
                    changed=self.image.copy()
                    changed[self.mask>0]=[230,15,20]
                    control=ForegroundTreatment(op)
                    for k in range(i+1):
                        other=control.apply(changed,self.mask,k/30,1.)
                    np.testing.assert_array_equal(frame[self.mask==0],other[self.mask==0])
            self.assertEqual(treatment.report()["decision"],"applied")

    def test_missing_multiple_unstable_and_nonfinite_alpha(self):
        from studio.composition import ForegroundTreatment,rejected_foregrounds
        for bad in (None,np.full((128,128),np.nan,np.float32),np.ones((128,128),np.float32),
                    np.roll(self.mask,44,axis=1), self.mask+np.roll(self.mask,52,axis=1)):
            treatment=ForegroundTreatment("depth_focus")
            for i in range(9):
                treatment.apply(self.image,self.mask,i/30,1.)
            np.testing.assert_array_equal(treatment.apply(self.image,bad,.3,1.),self.image)
            report=treatment.report()
            self.assertEqual(report["decision"],"clean fallback")
            plan=[dict(layered_treatment="depth_focus",layer_review=report)]
            self.assertTrue(rejected_foregrounds(plan))
            self.assertNotIn("layered_treatment",plan[0])

    def test_only_one_motivated_foreground_and_no_stacked_reveal(self):
        from studio import director,composition
        plan=[dict(src=0,dur=1.2,zoom="push",face=True),dict(src=0,dur=1.2,zoom="push",face=True)]
        choices=director.effect_options(plan,[],"aura",{})
        self.assertIn("depth_focus",choices[0])
        cards=[dict(index=i,options=ops) for i,ops in choices.items()]
        reply=dict(adjustments=[dict(index=i,operation="depth_focus",reason="Reduce distraction") for i in range(2)])
        self.assertIsNone(director.validate_effects(reply,cards))
        director.apply_effects(plan,[reply["adjustments"][0]])
        composition.direct(plan,[dict(w=640,h=360)],[(.5,1.)],30,"aura",True)
        self.assertNotIn("reveal_s",plan[0])
        plan[1]["flash"]=True
        self.assertNotIn("depth_focus",director.effect_options(plan,[],"aura",{}).get(1,[]))

    def test_real_render_and_interrupted_matte_fallback(self):
        import subprocess
        import tempfile
        from pathlib import Path
        import editor_ai as editor
        from studio import director

        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            src=root/"source.mp4"
            # Silent synthetic picture fixture, with moving background and a
            # fixed known foreground. The matte is controlled, not real AI.
            frames=[]
            for i in range(45):
                im=np.roll(self.image,i,axis=1)
                im[36:92,43:85]=self.image[36:92,43:85]
                # Remove the shifted copy of the colored shape.
                away=(im[:,:,2]>180)&(self.mask==0)
                im[away]=[100,70,45]
                frames.append(im)
            subprocess.run(["ffmpeg","-v","error","-f","rawvideo","-pix_fmt","bgr24","-s","128x128","-r","30",
                            "-i","-","-c:v","libx264","-pix_fmt","yuv420p",str(src)],
                           input=np.array(frames).tobytes(),check=True)
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-t","1",
                            "-c:a","aac",str(root/"audio_master.m4a")],check=True)
            info=editor.media_info(str(src))
            style=dict(contrast=1.,sat=1.,grain=0.,loop=True,looks=False,grade=False,glow=0.,vignette=False,sharpen=0.)
            results={}
            reports={}
            def decode(path):
                raw=subprocess.check_output(["ffmpeg","-v","error","-i",str(path),"-f","rawvideo","-pix_fmt","bgr24","-"])
                return np.frombuffer(raw,np.uint8).reshape(-1,128,128,3)
            for mode in ("clean","depth_focus","unstable"):
                plan=[editor.shot(0,0.,1.,t0=0.,face=True,zoom="static",no_track=True)]
                if mode!="clean":
                    director.apply_effects(plan,[dict(index=0,operation="depth_focus",reason="Controlled test")])
                matte=mock.Mock()
                matte.mask.side_effect=lambda img,key,**kw: (None if mode=="unstable" and key[1]==15 else self.mask)
                with mock.patch.multiple(editor,W=128,H=128,FPS=30,_ENC="libx264"), \
                     mock.patch.object(editor,"PersonFX",return_value=matte), \
                     mock.patch.object(editor,"master_audio",return_value="audio_master.m4a"):
                    out=root/(mode+".mp4")
                    editor.render(plan,[str(src)],[info],root,"silent.wav",None,out,dict(style),"crop",None,None)
                results[mode]=decode(out)
                reports[mode]=plan[0].get("layer_review")
            self.assertEqual(reports["depth_focus"]["decision"],"applied")
            self.assertEqual(reports["unstable"]["decision"],"clean fallback")
            self.assertTrue(reports["unstable"]["rerendered"])
            for pair in results.values():
                self.assertEqual(len(pair),30)
            np.testing.assert_array_equal(results["clean"],results["unstable"])
            diff=np.abs(results["clean"][15].astype(float)-results["depth_focus"][15])
            self.assertLess(float(diff[45:80,50:78].mean()),3.)
            self.assertGreater(float(diff[:24].mean()),5.)
