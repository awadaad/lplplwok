"""Visual-only decoded continuity at consecutive joins (no audio streams)."""
import json
from pathlib import Path
import random
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

W, H, FPS = 320, 180, 60
N = 48


def source(path, i):
    frames = []
    for t in range(72):
        # Distinguishable shots with a known horizontal landmark, moving
        # vertically so actual source progression remains visible.
        f = np.full((H, W, 3), 56 + 8*i, np.uint8)
        cv2.rectangle(f, (W//2-11, 12+t//2), (W//2+11, 112+t//2), (230,230,230), -1)
        cv2.rectangle(f, (35+10*i, 150), (50+10*i, 165), (110,110,110), -1)
        frames.append(f)
    subprocess.run(['ffmpeg','-v','error','-nostdin','-f','rawvideo','-pix_fmt','bgr24',
                    '-s',f'{W}x{H}','-r',str(FPS),'-i','pipe:0','-an','-threads','1',
                    '-c:v','libx264','-crf','12','-pix_fmt','yuv420p',str(path)],
                   input=np.stack(frames).tobytes(),check=True,stderr=subprocess.PIPE,timeout=60)


def legacy_pair(previous, current, direction):
    """The audited base used one mutable direction for both halves."""
    previous['tdir'] = current['tdir'] = direction or 1


def plans(editor, dirs, kinds):
    result = []
    for i, (direction, kind) in enumerate(zip((1, *dirs), ('hard', *kinds))):
        p = editor.shot(i, .10, N/FPS, t0=i*N/FPS, tdir=direction, no_track=True)
        # Exercise the actual template planner, including its direction
        # preference inherited from the ordinary motion-matching planner.
        desc = dict(move='static', speed='normal', tin=kind, lab_mean=[128]*3, lab_std=[20]*3,
                    cprof=dict(mv=5, xin=.166*.25, xout=.166*.25))
        editor.apply_template_shot(p, desc, result[-1] if result else None, {}, random.Random(5))
        # Keep unrelated grading/animation identical between both variants.
        p.update(grade=None, zoom='static', zi=0.)
        result.append(p)
    return result


def render_visual(editor, root, srcs, infos, plan, name):
    """Actual renderer/reader/shutter/encoder except for the audio mux boundary."""
    popen = editor.subprocess.Popen
    reader = editor.ShotReader
    traces, muxes = [], []
    class Reader(reader):
        def get(self, *args, **kwargs):
            value = super().get(*args, **kwargs)
            traces.append(self.sample_time)
            return value
    def visual_mux(cmd, *args, **kwargs):
        cmd = list(cmd)
        if '-map' in cmd and '1:a' in cmd:
            index = cmd.index('-i', cmd.index('-i')+1)
            del cmd[index:index+2]
            for flag, value in (('-map','1:a'), ('-c:a','copy')):
                index = next(i for i in range(len(cmd)-1) if cmd[i:i+2]==[flag,value])
                del cmd[index:index+2]
            cmd.insert(-1, '-an')
            assert 'unused-no-audio' not in cmd and '1:a' not in cmd
            muxes.append(True)
        return popen(cmd,*args,**kwargs)
    style = dict(contrast=1.,sat=1.,looks=False,grade=False,sharpen=0.,vignette=False,grain=0.,loop=True,glow=0.)
    out = root/(name+'.mp4')
    with patch.object(editor,'master_audio',return_value='unused-no-audio'), \
         patch.object(editor,'pick_encoder',return_value='libx264'), patch.object(editor,'ShotReader',Reader), \
         patch.object(editor.subprocess,'Popen',side_effect=visual_mux):
        editor.render(plan,srcs,infos,root,None,None,out,style,'crop',None,None)
    assert len(muxes)==1 and len(traces)==N*3 and all(t is not None for t in traces)
    data = subprocess.check_output(['ffmpeg','-v','error','-nostdin','-i',str(out),'-an',
                                   '-f','rawvideo','-pix_fmt','bgr24','pipe:1'], timeout=60)
    frames = np.frombuffer(data,np.uint8).reshape(-1,H,W,3)
    assert len(frames)==len(traces)
    return frames, traces


def marker_x(frames):
    # Bright landmark's luminance-weighted horizontal center, robust to
    # subframe streaks and encoder rounding. Secondary markers are outside the ROI.
    weights = np.maximum(0., frames[:,15:130].mean(axis=-1)-85.)
    totals=weights.sum((1,2))
    assert np.all(totals>0), "The landmark must remain measurable on every frame."
    return (weights*np.arange(W)[None,None,:]).sum((1,2))/totals


def joins(frames):
    x = marker_x(frames)
    return [(float(x[k-1]-x[k-5]), float(x[k+4]-x[k])) for k in (N,2*N)]


class TransitionDirectionTests(unittest.TestCase):
    def test_pairing_preserves_both_sides_and_legacy_compatibility(self):
        import editor_ai as editor
        a,b,c = [editor.shot(i,0.,.8,zoom='static',zi=0.) for i in range(3)]
        a['tout']=b['tin']=b['tout']=c['tin']='whip'
        editor.pair_transition_direction(a,b,-1)
        editor.pair_transition_direction(b,c,1)
        self.assertEqual((a['tdir_out'], b['tdir_in'], b['tdir_out'], c['tdir_in']),(-1,-1,1,1))
        for p, side, t in ((a,'out',.75),(b,'in',.05),(b,'out',.75),(c,'in',.05)):
            legacy=dict(p,tdir=p['tdir_'+side]);legacy.pop('tdir_in',None);legacy.pop('tdir_out',None)
            self.assertEqual(editor.camera(p,t,.8,0),editor.camera(legacy,t,.8,0))
            self.assertEqual(editor.camera(dict(legacy,tdir_in=None,tdir_out=None),t,.8,0),
                             editor.camera(legacy,t,.8,0))

    def test_ordinary_planner_routes_preserve_previous_join(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as tmp:
            analyses=[]
            for i in range(3):
                path=Path(tmp)/f'source{i}.mp4';source(path,i)
                info=editor.media_info(str(path))
                self.assertFalse(info['has_audio'])
                with patch.object(editor,'face_detector',return_value=None), \
                     patch.object(editor,'person_segmenter',return_value=None), \
                     patch.object(editor,'person_size',return_value=None):
                    analyses.append(editor.analyze(str(path),info,None))
            # Controlled decisions, real planning inputs, no audio signal or
            # media/model acquisition. Exercise the normal reference-vote and
            # heuristic paths, including a non-directional second join.
            for reference,second in ((True,'whip'),(False,'whip'),(True,'flash')):
                with self.subTest(reference=reference, second=second):
                    style=editor.make_style('montage','normal',None,rng=random.Random(3))
                    style.update(zoom=0.,cards=0,repeat=0,end_card=False,doodle=0,fx3d=0,slowmo=False,ramps=0)
                    db=Mock(ok=reference);db.style_for.return_value=({'whip':1},None);db.repeat_rate.return_value=.44
                    with patch.object(editor,'montage_cuts',return_value=([0,.8,1.6,2.4],[1.]*4)), \
                         patch.object(editor,'load_ref_db',return_value=db), \
                         patch.object(editor,'motion_dir',side_effect=[1,1,-1]), \
                         patch.object(editor,'pick_transition_db',side_effect=[('whip',None,[]),(second,None,[])]), \
                         patch.object(editor,'pick_transition',side_effect=['whip','whip',second,second]):
                        p,_=editor.plan_montage(analyses,style,2.4,None,random.Random(3))
                    self.assertEqual((p[0]['tout'],p[1]['tin'],p[2]['tin']),('whip','whip',second))
                    self.assertEqual((p[0]['tdir_out'],p[1]['tdir_in'],p[1]['tdir_out'],p[2]['tdir_in']),(1,1,-1,-1))
            # A drop can override the next join's decision. Use event metadata
            # only (no audio array or audio file), and preserve both halves.
            style=editor.make_style('montage','normal',None,rng=random.Random(3))
            style.update(zoom=0.,cards=0,repeat=0,end_card=False,doodle=0,fx3d=0,slowmo=False,ramps=0)
            music=dict(L=2.4,drop=.8,start=0.,period=.5,rms=np.zeros(5),beats=[])
            db=Mock(ok=True);db.style_for.return_value=({'whip':1},None);db.repeat_rate.return_value=.44
            with patch.object(editor,'montage_cuts',return_value=([0,.8,1.6,2.4],[1.]*4)), \
                 patch.object(editor,'load_ref_db',return_value=db), \
                 patch.object(editor,'motion_dir',side_effect=[1,1,-1]), \
                 patch.object(editor,'pick_transition_db',return_value=('whip',None,[])):
                p,_=editor.plan_montage(analyses,style,2.4,music,random.Random(3))
            self.assertTrue(p[1]['is_drop'])
            self.assertEqual((p[0]['tout'],p[1]['tin'],p[2]['tin']),('whip','whip','whip'))
            self.assertEqual((p[0]['tdir_out'],p[1]['tdir_in'],p[1]['tdir_out'],p[2]['tdir_in']),(1,1,-1,-1))

    def test_decoded_whip_direction_not_overwritten_by_next_join(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as tmp, patch.multiple(editor,W=W,H=H,FPS=FPS):
            root=Path(tmp);srcs=[]
            for i in range(3):
                path=root/f'source{i}.mp4';source(path,i);srcs.append(str(path))
            infos=[editor.media_info(p) for p in srcs]
            for dirs,kinds in (((1,-1),('whip','whip')),((-1,1),('whip','whip')),
                               ((1,1),('whip','whip')),((1,-1),('hard','flash'))):
                with self.subTest(directions=dirs,kinds=kinds):
                    revised=plans(editor,dirs,kinds)
                    with patch.object(editor,'pair_transition_direction',side_effect=legacy_pair):
                        original=plans(editor,dirs,kinds)
                    left,t0=render_visual(editor,root,srcs,infos,original,'old')
                    right,t1=render_visual(editor,root,srcs,infos,revised,'new')
                    self.assertEqual(t0,t1)
                    # No held frames; native timing and cut locations agree.
                    for i in range(3):
                        np.testing.assert_allclose(t1[i*N:(i+1)*N],np.arange(N)/FPS,atol=1/FPS)
                    old,new=joins(left),joins(right)
                    print(json.dumps(dict(dirs=dirs,kinds=kinds,old=old,new=new,
                                          frame_count=len(right),source_t=[t1[0],t1[-1]],
                                          unchanged=bool(np.array_equal(left,right)))))
                    if dirs[0]!=dirs[1] and kinds==('whip','whip'):
                        # The two sides of each intended whip must move in
                        # the same screen direction, which reverses with the
                        # next independently planned whip.
                        self.assertLess(old[0][0]*old[0][1],-20)
                        self.assertGreater(new[0][0]*new[0][1],20)
                        self.assertGreater(new[1][0]*new[1][1],20)
                        self.assertLess(new[0][0]*new[1][0],-20)
                        np.testing.assert_allclose(old[1],new[1],atol=1.)
                    else:
                        np.testing.assert_array_equal(left,right)


if __name__=='__main__':
    unittest.main()


class MeasuredAccentTransitionTests(unittest.TestCase):
    """Numerical music evidence with real silent visual planning inputs only."""

    def test_final_cut_accent_uses_actual_excerpt_evidence_not_labels_or_nearby_crest(self):
        from studio.timing import cut_accent_strengths
        rms=np.full(32,-12.)
        rms[24]=-95.  # full recording bin [12,12.5), not excerpt clock
        music=dict(start=10.,beats=[.8,1.6,2.4,3.2,4.],strength=[1.]*5,
                   beats_abs=[10.8,11.5,12.4,13.2,14.],strength_abs=[.01,1.,.95,.85,.01],
                   rms=rms,acc=dict(events=[(10.81,'kick',.77),(11.6,'hat',1.),(12.4,'snare',1.)]),
                   moments=dict(vocal_entries=[5.],bass_hits=[5.]),drop=5.,phrases=[5.])
        np.testing.assert_allclose(cut_accent_strengths(music,[.8,1.6,2.4,3.2,4.,5.],30,
                                                         attacks=[(4.,.7),(5.045,1.)]),
                                   [.77,0.,0.,.85,.7,0.])
        self.assertFalse(np.any(cut_accent_strengths(None,[0.,1.],30)))

    def test_reference_flash_prior_respects_real_accent_and_quiet_or_explicit_choice(self):
        import editor_ai as e
        db=Mock(ok=True)
        context=dict(_mix={'flash':1.,'hard':0.},_timed_music=True,hit=.01,_quiet_section=True)
        with patch.object(e,'load_ref_db',return_value=db),patch.object(e,'feedback_weights',return_value={}):
            def choose(**updates):
                ctx=dict(context,**updates)
                return e.pick_transition_db({}, {}, ctx, None,np.random.default_rng(42),True)[0]
            self.assertIsNone(choose())
            self.assertIsNone(choose(hit=.54,_quiet_section=False))
            self.assertIsNone(choose(hit=.95))
            self.assertEqual(choose(hit=.95,_quiet_section=False),'flash')
            self.assertEqual(choose(hit=.95,_explicit_flicker=True),'flash')
            self.assertEqual(choose(_timed_music=False),'flash')  # visual-only creative transition
            self.assertEqual(choose(_mix={'flash':100.,'zoom':1.}),'zoom')
            self.assertIsNone(choose(hit=float('nan'),_quiet_section=False))

    def test_real_planner_weak_breakdown_stays_clean_and_actual_accent_keeps_flash(self):
        import editor_ai as e
        from studio import competition
        import copy,os
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);analyses=[];srcs=[];infos=[]
            for i in range(6):
                path=root/f'visual{i}.mp4';source(path,i)
                info=e.media_info(str(path));self.assertFalse(info['has_audio'])
                srcs.append(str(path));infos.append(info)
                with patch.object(e,'face_detector',return_value=None), \
                     patch.object(e,'person_segmenter',return_value=None), \
                     patch.object(e,'person_size',return_value=None):
                    analyses.append(e.analyze(str(path),info,None))
            for kind in ('weak','medium','genuine','drop'):
                with self.subTest(kind=kind):
                    st=e.make_style('montage','normal',None,rng=random.Random(3))
                    st.update(shot=.4,slow_pace=True,zoom=0.,cards=0,repeat=0,end_card=False,doodle=0,
                              fx3d=0,slowmo=False,ramps=0,fast_flow=False,flicker=False,flash=.35,hits=0)
                    relative=np.arange(0.,4.8,.4);strength=np.full(len(relative),.01);start=4.
                    sections=[(0.,4.8,'breakdown')] if kind=='weak' else [(0.,1.6,'breakdown'),(1.6,4.8,'mid')]
                    if kind=='genuine':strength[4]=.95
                    if kind=='medium':strength[4]=.4
                    music=dict(L=4.8,drop=1.6 if kind=='drop' else None,fixed=True,start=start,period=.4,bpm=150.,
                               rms=np.full(24,-45.),beats=relative,strength=strength,beats_abs=relative+start,
                               strength_abs=strength,sections=sections,acc=dict(events=[],energy=np.zeros(900)))
                    db=Mock(ok=True);db.style_for.return_value=({'flash':1.},'fixture');db.repeat_rate.return_value=.44
                    with patch.object(e,'load_ref_db',return_value=db),patch.object(e,'feedback_weights',return_value={}):
                        plan,_=e.plan_montage(analyses,st,4.8,music,random.Random(3))
                    flash=[round(p['t0'],3) for p in plan if p.get('tin')=='flash']
                    strong=[round(p['t0'],3) for p in plan if p.get('_strong_hit')]
                    if kind=='weak':
                        self.assertEqual(len(plan),6)
                        self.assertEqual(st['_roles'],['breathe']*5+['outro'])
                        self.assertEqual((strong,flash),([],[]))
                        self.assertTrue(all(not p.get('sfx') for p in plan))
                        # Matched visual-only control: restore precisely the
                        # three old reference flashes at .8, 1.6 and 2.4 s.
                        # No soundtrack or effects are synthesized; both
                        # renders copy the identical silent AAC input.
                        legacy=copy.deepcopy(plan)
                        joins=(.8,1.6,2.4)
                        for shot in legacy:
                            if any(abs(shot['t0']-t)<1e-6 for t in joins):
                                shot.update(tin='flash',sfx='hit')
                        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','anullsrc=r=48000:cl=stereo',
                                        '-t','4.8','-c:a','aac',str(root/'audio_master.m4a')],check=True)
                        neutral=dict(contrast=1.,sat=1.,looks=False,grade=False,sharpen=0.,vignette=False,
                                     grain=0.,loop=True,glow=0.)
                        frames=[];hashes=[]
                        for name,trial in (('legacy',legacy),('clean',copy.deepcopy(plan))):
                            out=root/f'{name}.mp4'
                            with patch.multiple(e,W=96,H=54,FPS=30,_ENC='libx264'), \
                                 patch.dict(os.environ,EDITOR_RIFE='off'), \
                                 patch.object(e,'master_audio',return_value='audio_master.m4a'):
                                e.render(trial,srcs,infos,root,'silent.wav',None,out,dict(neutral),'crop',None,None)
                            frame=np.frombuffer(competition.decode_video(str(out)),np.uint8).reshape(-1,54,96)
                            m=competition.inspect_render(dict(path=str(out),fps=30,duration=4.8,timeline=trial,
                                                              qc={},intentional_silence=True))
                            self.assertTrue(m['silent']);self.assertEqual(len(frame),144)
                            frames.append(frame);hashes.append(m['audio_hash'])
                        self.assertEqual(hashes[0],hashes[1])
                        levels=[(float(frames[0][round(t*30)].mean()),float(frames[1][round(t*30)].mean())) for t in joins]
                        self.assertTrue(all(a-b>85. for a,b in levels),levels)
                        print('Quiet-section flash frame luminance:',[(round(a,2),round(b,2)) for a,b in levels])
                    elif kind=='medium':
                        self.assertEqual((strong,flash),([],[]))  # moderate onset can guide ordinary motion, not flash
                    elif kind=='genuine':
                        self.assertEqual((strong,flash),([1.6],[1.6]))
                        self.assertEqual([round(p['t0'],3) for p in plan if p.get('sfx')=='hit'],[1.6])
                    else:
                        # A structural drop retains creative emphasis without
                        # claiming a strong measured beat that was absent.
                        self.assertEqual((strong,flash),([],[]))
                        target=next(p for p in plan if p.get('is_drop'))
                        self.assertAlmostEqual(target['t0'],1.6)
                        self.assertTrue(target['flash'])
                        self.assertEqual(target['tin'],'whip')
                    self.assertAlmostEqual(sum(p['dur'] for p in plan),4.8)


# Frozen authored visual-only controls. Histograms are observations, not
# verified flashes, effects or musical alignment. Numeric timing fixtures
# contain no PCM, recording or music; only exact source-clock event metadata.
REFERENCE_HISTOGRAM_CONTROLS_JSON = '''{
  "schema":1,
  "protocol":"Actual authored silent visual-only 60fps controls; the legacy reference hit rate is an observed short histogram-event density, not a supervised flash, audio or beat effect label. Different semantic events may share it. No thresholds tuned after observing output. Use exact full stream ffprobe, source-frame event schedule, 10fps production measure_clip. No music, protected content or model. The two palettes/scenes leave distinct held-out events; this establishes feature ambiguity, not effect quality.",
  "duration":6.0,
  "fps":60,
  "calibration":[
    {"id":"cal-full-flash","palette":0,"mode":"flash","events":[[60,6],[180,6]],"label":"deliberately inserted full-frame flash"},
    {"id":"cal-hard-insert","palette":0,"mode":"insert","events":[[60,6],[180,6]],"label":"ordinary brief cutaway to distinct scene; no flash effect"},
    {"id":"cal-occluder","palette":0,"mode":"occlusion","events":[[60,6],[180,6]],"label":"one continuous authored camera view temporarily occluded by an object; no edit effect"},
    {"id":"cal-hold","palette":0,"mode":"none","events":[],"label":"ordinary continuous view, no flash"}
  ],
  "holdout":[
    {"id":"other-full-flash","palette":1,"mode":"flash","events":[[66,6],[162,6],[258,6]],"label":"three deliberately inserted full-frame flashes"},
    {"id":"other-hard-insert","palette":1,"mode":"insert","events":[[66,6],[162,6],[258,6]],"label":"three ordinary brief cutaways to distinct scene; no flash effect"},
    {"id":"other-occluder","palette":1,"mode":"occlusion","events":[[66,6],[162,6],[258,6]],"label":"three brief occlusions in one continuous view; no flash effect"},
    {"id":"long-normal-insert","palette":1,"mode":"insert","events":[[66,24],[162,24],[258,24]],"label":"ordinary longer cutaways; no flash effect"},
    {"id":"single-native-frame-aligned","palette":2,"mode":"flash","events":[[60,1],[180,1]],"label":"two one-native-frame flashes at exact frame indices"},
    {"id":"single-native-frame-shifted","palette":2,"mode":"flash","events":[[62,1],[182,1]],"label":"same two one-native-frame flashes shifted only 2 frames"},
    {"id":"local-subject-flash","palette":2,"mode":"localized","events":[[60,6],[180,6]],"label":"two localized visual flashes on the subject, no whole-field flash"},
    {"id":"different-continuous-hold","palette":2,"mode":"none","events":[],"label":"ordinary continuous view, no flash"}
  ]
}
'''

INTERIOR_REFERENCE_CONTROLS_JSON = '''{
  "schema":1,
  "source_commit":"8c6f56a811ab0d96629fac811b42407a49cf899b",
  "protocol":"Freeze before any planning comparison. Use actual decoded authored silent visual clips, identical fixed picture cut schedule and synthetic numeric timing-evidence fixtures (not audio, no music creation or render). Inspect plan_montage decorative hits at targeted second shot, same face/subject, source, join and duration. All strong-cut and interior accent strengths are control metadata, not claims about any actual recording. Candidate may only restrict automatic non-flicker interior decorations to independently supported exact interior frames at >= existing strong threshold .55, strongest then earliest; never increase prior n_h, retain explicit flicker route, preserve all other source/cut decisions. No claim aesthetic superiority.",
  "duration":8.64,
  "step":0.36,
  "cut_step":1.44,
  "target_shot":1,
  "cases":[
    {"id":"join-only-max-real68","hits":0.185185,"join":0.95,"interior":[],"flicker":false,"quiet":false},
    {"id":"later-supported-max-real68","hits":0.185185,"join":0.95,"interior":[6],"flicker":false,"quiet":false},
    {"id":"first-supported-max-real68","hits":0.185185,"join":0.95,"interior":[5],"flicker":false,"quiet":false},
    {"id":"no-interior-higher-visual-control","hits":0.25,"join":0.95,"interior":[],"flicker":false,"quiet":false},
    {"id":"later-supported-higher-visual-control","hits":0.25,"join":0.95,"interior":[6],"flicker":false,"quiet":false},
    {"id":"later-stronger-than-first","hits":0.25,"join":0.95,"interior":[5,6],"flicker":false,"quiet":false},
    {"id":"weak-joins-no-admit","hits":0.25,"join":0.02,"interior":[6],"flicker":false,"quiet":false},
    {"id":"explicit-flicker-retain","hits":0.25,"join":0.95,"interior":[],"flicker":true,"quiet":false},
    {"id":"quiet-metadata-abstain","hits":0.25,"join":0.95,"interior":[6],"flicker":false,"quiet":true},
    {"id":"low-prior-no-new-hit","hits":0.1,"join":0.95,"interior":[6],"flicker":false,"quiet":false}
  ]
}
'''


def evaluate_reference_histogram_controls():
    import hashlib
    import editor_ai as e
    raw=REFERENCE_HISTOGRAM_CONTROLS_JSON.encode();controls=json.loads(raw);h=hashlib.sha256(raw).hexdigest()
    assert h=="5fc2db0c177abeab4bdd32215ba9812be7586d7735d9362c971a8f81a8c00c08"  # pragma: allowlist secret
    assert controls['fps']==60 and controls['duration']==6
    w,ht=160,90;fps=60;frames=360
    base_colors=[(25,60,185),(185,45,20),(25,160,110)]
    insert_colors=[(165,20,25),(20,165,25),(155,25,155)]

    def encode(case,path):
     idx=case['palette'];shape=np.empty((frames,ht,w,3),np.uint8)
     for i in range(frames):
      fr=shape[i];fr[:]=base_colors[idx]
      # Stable visible detail, small continuous motion. It must not be a
      # uniformly colored control that lacks a discernible subject entirely.
      x=12+int(35*(np.sin(i*.027+idx)+1)/2)
      cv2.rectangle(fr,(x,30),(x+31,62),(42+idx*15,42,42),-1)
      cv2.circle(fr,(118,30+int(5*np.sin(i*.018))),12,(90,110,110),-1)
      mode=case['mode']
      for start,length in case['events']:
       if mode=='occlusion' and start-2<=i<start+length+2:
        # A continuous opaque foreground panel sweeps over the unchanged view.
        coverage=min(1.,(i-(start-2)+1)/2,((start+length+2)-i)/2)
        cv2.rectangle(fr,(0,0),(round((w-1)*coverage),ht-1),insert_colors[idx],-1)
       if not start<=i<start+length:continue
       if mode=='flash':fr[:]=(247,247,247)
       elif mode=='insert':
        fr[:]=insert_colors[idx];cv2.rectangle(fr,(67,18),(130,70),(12,12,12),-1);cv2.circle(fr,(29,30),18,(92,80,40),-1)
       elif mode=='localized':cv2.rectangle(fr,(x,30),(x+31,62),(247,247,247),-1)
     out=subprocess.run(['ffmpeg','-nostdin','-v','error','-f','rawvideo','-pix_fmt','bgr24','-s',f'{w}x{ht}','-r',str(fps),'-i','-','-an','-c:v','libx264','-threads','1','-preset','ultrafast','-crf','15','-pix_fmt','yuv420p','-y',str(path)],input=shape.tobytes(),capture_output=True,timeout=60)
     assert out.returncode==0,out.stderr.decode('utf-8','replace')[-200:]
     del shape
     probe=subprocess.run(['ffprobe','-v','error','-show_streams','-of','json',str(path)],capture_output=True,check=True,timeout=15)
     stream=json.loads(probe.stdout)['streams'];assert len(stream)==1 and stream[0]['codec_type']=='video' and stream[0]['nb_frames']=='360'
     assert float(stream[0]['duration'])==6 and stream[0]['r_frame_rate']=='60/1'
     return hashlib.sha256(path.read_bytes()).hexdigest()

    output={}
    for section in ('calibration','holdout'):
     rows=[]
     for case in controls[section]:
      with tempfile.TemporaryDirectory(prefix='authored-hits-') as td:
       path=Path(td)/'source.mp4';sha=encode(case,path)
       st=e.measure_clip(path,visual_only=True,max_sec=6.,thumbs=False)
       assert st and abs(st['dur']-6)<.01
       rows.append(dict(id=case['id'],label=case['label'],source_frames=case['events'],digest=sha,
          dur=st['dur'],histogram_boundaries=st['_cuts'],hits_rate=st['hits'],
          mapped_legacy_snare_propensity=e.clamp(st['hits']/2,.1,.9)))
     output[section]=rows
    seed=json.loads((Path(e.__file__).parent/'studio/reference_seed.json').read_text(encoding='utf-8'))['records']
    assert len(seed)==68
    rates=[x['profile']['hits'] for x in seed]
    result=dict(frozen_controls_sha256=h,scope='synthetic authored silent 60fps exact controls and frozen actual seed metadata; no effect-quality verdict',
                no_network=True,audio_streams=0,model_calls=0,media_retained=False,
                seed_summary=dict(count=68,zero_hits=sum(x==0 for x in rates),positive_hits=sum(x>0 for x in rates),max_hits=max(rates),
                  legacy_hit_min=min(e.clamp(x/2,.1,.9) for x in rates),legacy_hit_max=max(e.clamp(x/2,.1,.9) for x in rates)),**output)
    return result


def evaluate_interior_reference_controls():
    import copy,hashlib
    from contextlib import ExitStack
    from unittest import mock
    import editor_ai as e
    from studio import timing
    raw=INTERIOR_REFERENCE_CONTROLS_JSON.encode();c=json.loads(raw);digest=hashlib.sha256(raw).hexdigest()
    assert digest=="c9c1278fb68036d3833feaa5e50e7436feac07ade37b536dc70d8d24f34eec8c"  # pragma: allowlist secret
    L=c['duration'];period=c['step'];cuts=np.arange(7,dtype=float)*c['cut_step'];assert abs(cuts[-1]-L)<1e-8

    def make_source(path,j):
     w,h,fps,n=160,90,30,180
     frames=[]
     for i in range(n):
      im=np.full((h,w,3),(30+28*j,55+8*j,85+9*j),np.uint8)
      x=10+int(30*(1+np.sin(i*.085+j)))
      cv2.rectangle(im,(x,20),(x+18,69),(170,180,185),-1)
      cv2.rectangle(im,(117-5*j,12),(140-5*j,30),(45,60,130),-1)
      frames.append(im)
     subprocess.run(['ffmpeg','-nostdin','-v','error','-f','rawvideo','-pix_fmt','bgr24','-s',f'{w}x{h}','-r',str(fps),'-i','-','-an','-threads','1','-c:v','libx264','-preset','ultrafast','-crf','15','-pix_fmt','yuv420p','-y',str(path)],
       input=np.stack(frames).tobytes(),capture_output=True,check=True,timeout=60)
     p=subprocess.run(['ffprobe','-v','error','-show_streams','-of','json',str(path)],capture_output=True,check=True,timeout=15)
     s=json.loads(p.stdout)['streams'];assert len(s)==1 and s[0]['codec_type']=='video' and int(s[0]['nb_frames'])==n
     return hashlib.sha256(path.read_bytes()).hexdigest()

    with tempfile.TemporaryDirectory(prefix='silent-interior-reference-') as td, ExitStack() as stack:
     root=Path(td);analyses=[];sources=[]
     for fn in ('face_detector','person_segmenter','person_size','vision_describe','aesthetic_scores'):
      stack.enter_context(mock.patch.object(e,fn,return_value=None))
     stack.enter_context(mock.patch.dict(e.AI,{'ok':False}))
     stack.enter_context(mock.patch.object(e,'load_ref_db',return_value=mock.Mock(ok=False)))
     stack.enter_context(mock.patch.object(e,'feedback_weights',return_value={}))
     stack.enter_context(mock.patch.object(e,'montage_cuts',return_value=(cuts.tolist(),[.95]*len(cuts))))
     for j in range(3):
      p=root/f'authored{j}.mp4';sources.append(make_source(p,j));inf=e.media_info(str(p));assert not inf['has_audio'];analyses.append(e.analyze(str(p),inf,None));assert len(analyses[-1]['motion'])>5
     rows=[]
     for case in c['cases']:
      beat=np.arange(25)*period;start=0.;strength=np.full(len(beat),.02);strength[::4]=case['join']
      for i in case['interior']:strength[i]=.75 if i==5 else .95
      rms=np.full(24,-66. if case['quiet'] else -42.);rms[3:6]=-65. if case['quiet'] else -4.
      music=dict(L=L,drop=None,fixed=True,start=start,period=period,bpm=60/period,rms=rms,beats=beat,strength=strength,
          beats_abs=beat+start,strength_abs=strength,sections=[(0.,L,'high')],kinds=['snare']*len(beat),
          acc=dict(events=[(float(beat[i]+start),'snare',float(strength[i])) for i in case['interior']],energy=np.full(900,.8)))
      style=e.make_style('montage','normal',None,rng=random.Random(3));style.update(zoom=0.,cards=0,repeat=0,end_card=False,doodle=0,fx3d=0,slowmo=False,ramps=0,slow_pace=False,fast_flow=False,teaser=False,
          flicker=case['flicker'],hits=case['hits'],glow=0.,shake=0.,trans=0.,flash=.0,lead=None,name='montage')
      plan,_=e.plan_montage(copy.deepcopy(analyses),style,L,music,random.Random(3));assert len(plan)==6 and abs(sum(p['dur'] for p in plan)-L)<.001
      p=plan[c['target_shot']];assert abs(p['t0']-cuts[1])<.001;hs=p.get('hits') or []
      out=dict(id=case['id'],roles=style['_roles'],energies=[round(float(p.get('energy',0)),6) for p in plan],
          timeline=[(int(q['src']),round(float(q['s']),6),round(float(q['dur']),6),q.get('tin'),q.get('tout')) for q in plan],
          target_join_strength=float(timing.cut_accent_strengths(music,[p['t0']],e.FPS)[0]),
          target_hits=[dict(time=round(float(p['t0']+h[0]),6),kind=h[1],strength=float(timing.cut_accent_strengths(music,[p['t0']+h[0]],e.FPS)[0])) for h in hs],
          all_interior_hits=int(sum(sum(h[0]>0 for h in q.get('hits',[])) for q in plan)))
      rows.append(out)
    result=dict(frozen_controls_sha256=digest,source_digests=sources,source_audio_streams=0,numeric_timing_fixture_only=True,no_audio_render=True,results=rows)
    return result


class ReferenceInteriorEffectsTests(unittest.TestCase):
    def test_histogram_short_intervals_do_not_identify_authored_flash(self):
        proof=evaluate_reference_histogram_controls()
        for section in ('calibration','holdout'):
            rows=proof[section];self.assertEqual(rows[0]['histogram_boundaries'],rows[1]['histogram_boundaries'])
            self.assertEqual(rows[0]['histogram_boundaries'],rows[2]['histogram_boundaries'])
            self.assertGreater(rows[0]['hits_rate'],0)
            self.assertEqual(rows[0]['hits_rate'],rows[1]['hits_rate'])
            self.assertEqual(rows[0]['hits_rate'],rows[2]['hits_rate'])
        rows={r['id']:r for r in proof['holdout']}
        # A true native one-frame or localized flash may not be observed
        # at the legacy 10Hz sampling clock; phase is not authored quality.
        self.assertTrue(any(rows[k]['hits_rate']==0 for k in ('single-native-frame-aligned','single-native-frame-shifted')))
        self.assertEqual(rows['local-subject-flash']['hits_rate'],0)
        self.assertEqual(rows['long-normal-insert']['hits_rate'],0)
        self.assertEqual(proof['seed_summary'],dict(count=68,zero_hits=60,positive_hits=8,max_hits=.37037,legacy_hit_min=.1,legacy_hit_max=.185185))
        self.assertEqual(proof['audio_streams'],0)

    def test_actual_plan_automatic_interior_decorations_require_their_own_accent(self):
        proof=evaluate_interior_reference_controls();rows={r['id']:r for r in proof['results']}
        expected={'join-only-max-real68':[],'later-supported-max-real68':[(2.16,.95)],
            'first-supported-max-real68':[(1.8,.75)],'no-interior-higher-visual-control':[],
            'later-supported-higher-visual-control':[(2.16,.95)],'later-stronger-than-first':[(2.16,.95)],
            'weak-joins-no-admit':[],'explicit-flicker-retain':[(1.8,.02)],'quiet-metadata-abstain':[],
            'low-prior-no-new-hit':[]}
        for name,events in expected.items():
            with self.subTest(name=name):
                got=rows[name];self.assertEqual([(h['time'],h['strength']) for h in got['target_hits']],events)
                self.assertEqual(got['roles'][1],'high')
                self.assertEqual(got['all_interior_hits'],len(events))
        self.assertEqual(proof['source_audio_streams'],0)
        self.assertTrue(proof['numeric_timing_fixture_only'] and proof['no_audio_render'])
