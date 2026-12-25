"""Actual libass/encoded visual-only kinetic-caption viewport checks."""
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

import numpy as np


def caption(editor,path,width,height,cx,words,legacy=False):
    p=editor.shot(0,0.,2.,t0=0.,cx=cx,dialogue=True)
    ans=[dict(words=[dict(w=word,s=.1+i,e=1.0+i,prob=.99) for i,word in enumerate(words)])]
    with patch.multiple(editor,W=width,H=height):
        start=time.perf_counter()
        if legacy:
            # Original position and scale (the rest of the real event is
            # identical, including the text, word sizes and reveal timing).
            with patch.object(editor,'_kinetic_extents',side_effect=lambda rows,h:[r['estimate'] for r in rows]), \
                 patch.object(editor,'_kinetic_fit',side_effect=lambda row,extent:(row['x'],row['y'],100)):
                editor.build_ass(path,[p],ans,'',True,2.,mode='talk',cap_style='cinematic')
        else:
            editor.build_ass(path,[p],ans,'',True,2.,mode='talk',cap_style='cinematic')
        return time.perf_counter()-start


def expanded(source,target,w,h):
    """Independent unclipped ground truth at the event's actual font scale."""
    text=source.read_text('utf-8').replace(f'PlayResX: {w}\n',f'PlayResX: {3*w}\n')
    # Same font pixel scale and vertical placement, wide enough to show all
    # actual glyphs. Explicit line breaks match the authored caption.
    text=re.sub(r'\\pos\(\d+,(\d+)\)(?:\\q2)?',lambda m:f'\\pos({3*w//2},{m[1]})\\q2',text)
    target.write_text(text,'utf-8')


def render(editor,ass,w,h,t):
    """Actual libass filter and libx264 final picture; no source/audio assets."""
    out=ass.with_suffix('.mp4')
    subprocess.run([editor.FFMPEG,'-v','error','-nostdin','-y','-f','lavfi','-i',
                    f'color=0x202020:s={w}x{h}:r=10:d=2','-vf',f'subtitles={ass.name}',
                    '-ss',str(t),'-frames:v','1','-an','-threads','1','-c:v','libx264','-preset','ultrafast','-crf','12',
                    '-pix_fmt','yuv420p',str(out)],cwd=ass.parent,check=True,stderr=subprocess.PIPE,timeout=60)
    data=subprocess.check_output([editor.FFMPEG,'-v','error','-nostdin','-i',str(out),'-an',
                                  '-f','rawvideo','-pix_fmt','bgr24','pipe:1'],timeout=60)
    return np.frombuffer(data,np.uint8).reshape(h,w,3)


def inks(frame):
    f=frame.astype(np.int16)
    # White earlier word and the red emphasized word remain distinct.
    white=f.min(axis=-1)>115
    red=(f[...,2]>115)&(f[...,2]-f[...,1]>55)&(f[...,2]-f[...,0]>55)
    return white,red


def metrics(frame):
    masks=inks(frame);m=masks[0]|masks[1];yy,xx=np.where(m)
    assert len(xx)>100
    return dict(bbox=[int(xx.min()),int(yy.min()),int(xx.max()),int(yy.max())],
                ink=[int(x.sum()) for x in masks],
                edge=int(m[:,0].sum()+m[:,-1].sum()+m[0].sum()+m[-1].sum()))


def events(path):
    return [s for s in path.read_text('utf-8').splitlines() if s.startswith('Dialogue:')]


class KineticViewportTests(unittest.TestCase):
    def test_decoded_long_caption_preserves_glyphs_and_reveal(self):
        import editor_ai as editor
        # Long authored placeholder words, not lyrics. Arial Black is a wide
        # common Windows font; on Linux libass may choose its local fallback.
        words=('Uncharacteristically','Electroencephalographically')
        cases=((1920,1080,.1),(1920,1080,.9),(1080,1920,.1))
        with tempfile.TemporaryDirectory() as tmp,patch.object(editor,'TITLE_FONT','Arial Black'):
            root=Path(tmp)
            for w,h,cx in cases:
                with self.subTest(w=w,h=h,cx=cx):
                    old,new=root/'old.ass',root/'new.ass'
                    t0=caption(editor,old,w,h,cx,words,legacy=True)
                    t1=caption(editor,new,w,h,cx,words)
                    a,b=events(old)[0],events(new)[0]
                    self.assertEqual(a.split('{',1)[0],b.split('{',1)[0])
                    self.assertEqual(a.split('}',1)[1],b.split('}',1)[1])
                    for source,name in ((old,'old-reference'),(new,'new-reference')):
                        expanded(source,root/(name+'.ass'),w,h)
                    original,corrected=render(editor,old,w,h,1.4),render(editor,new,w,h,1.4)
                    ref0=render(editor,root/'old-reference.ass',3*w,h,1.4)
                    ref1=render(editor,root/'new-reference.ass',3*w,h,1.4)
                    before,after=metrics(original),metrics(corrected)
                    full0,full1=metrics(ref0),metrics(ref1)
                    retain0=np.array(before['ink'])/np.array(full0['ink'])
                    retain1=np.array(after['ink'])/np.array(full1['ink'])
                    self.assertLess(float(retain0.min()),.94)
                    pct=int(re.search(r'\\t\(0,\d+,\\fscx(\d+)',b)[1])
                    # No gratuitous font reduction when translation alone fits.
                    if full0['bbox'][2]-full0['bbox'][0] < w-70:
                        self.assertEqual(pct,100)
                    else:
                        self.assertGreater(pct,40)
                        self.assertLessEqual(pct,100)
                    self.assertGreater(float(retain1.min()),.96)
                    self.assertLess(float(retain1.max()),1.04)
                    self.assertEqual(after['edge'],0)
                    self.assertGreaterEqual(after['bbox'][0],8)
                    self.assertLess(after['bbox'][2],w-8)
                    self.assertGreaterEqual(after['bbox'][1],8)
                    self.assertLess(after['bbox'][3],h-8)
                    # Text ready for its own reveal, not prematurely shown.
                    early=metrics(render(editor,new,w,h,.4))
                    self.assertGreater(early['ink'][0],100)
                    self.assertEqual(early['ink'][1],0)
                    late=metrics(render(editor,new,w,h,1.9))
                    self.assertEqual(late['edge'],0)
                    self.assertGreaterEqual(late['bbox'][0],8)
                    self.assertLess(late['bbox'][2],w-8)
                    print(json.dumps(dict(width=w,height=h,cx=cx,before=before,after=after,
                                          retention_before=retain0.tolist(),retention_after=retain1.tolist(),scale_pct=pct,
                                          layout_ms=round((t1-t0)*1000,1))))

    def test_safe_captions_and_classic_are_unchanged(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for w,h,cx in ((1920,1080,.1),(1080,1920,.9)):
                old,new=root/'old.ass',root/'new.ass'
                caption(editor,old,w,h,cx,('Good','Day'),legacy=True)
                with patch.object(editor,'sh',wraps=editor.sh) as probe:
                    caption(editor,new,w,h,cx,('Good','Day'))
                probe.assert_not_called()
                self.assertEqual(old.read_bytes(),new.read_bytes())
                np.testing.assert_array_equal(render(editor,old,w,h,1.4),render(editor,new,w,h,1.4))
            with patch.multiple(editor,W=1080,H=1920),patch.object(editor,'_kinetic_extents') as probe:
                p=editor.shot(0,0.,2.,t0=0.,dialogue=True)
                ans=[dict(words=[dict(w='Hello',s=.1,e=.6,prob=.99)])]
                self.assertTrue(editor.build_ass(root/'classic.ass',[p],ans,'',True,2.,mode='talk',cap_style='classic'))
                probe.assert_not_called()
                self.assertIn(',Cap,',events(root/'classic.ass')[0])

    def test_probe_failure_uses_visible_conservative_fallback(self):
        import editor_ai as editor
        with tempfile.TemporaryDirectory() as tmp,patch.object(editor,'TITLE_FONT','Arial Black'):
            root=Path(tmp);ass=root/'fallback.ass'
            with patch.object(editor,'sh',side_effect=OSError('unavailable probe')):
                caption(editor,ass,1080,1920,.1,('Uncharacteristically','Electroencephalographically'))
            m=metrics(render(editor,ass,1080,1920,1.4))
            self.assertGreater(min(m['ink']),100)
            self.assertEqual(m['edge'],0)
            print('Conservative fallback bbox',m['bbox'])


class OptionalLyricOccupancyTests(unittest.TestCase):
    """Authored placeholder words only, no soundtrack or downloaded input."""

    @staticmethod
    def select(e, plan, busy):
        words=e.LyrList([(.10,.43,"GLOW"),(.44,.90,"QUARTZ")])
        words.line_starts=(.10,)
        selected=e.select_lyric_moments(words,plan,dict(drop=None),busy,2)
        assert list(selected)==list(words)  # sung word intervals do not overlap
        return words,selected

    def test_decoded_punch_tail_cannot_occlude_an_explicit_title(self):
        import copy
        from PIL import ImageFont
        import editor_ai as e
        w,h,fps=480,854,30
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            font=root/"fixture.ttf"
            font.write_bytes(ImageFont.load_default(size=24).font_bytes)
            titles=[(1.0,2.1,"ARRIVAL")]
            plan=[e.shot(0,0.,3.,t0=0.)]
            words,selected=self.select(e,plan,[(a,b) for a,b,_ in titles])
            style=dict(ev_builds=0.,ev_dur=1.2,main=[255,32,32],ev_cx=.5,ev_cy=.36,
                       ev_size=.08,glow=0.,font="condensed",spread_x=.1)
            with patch.multiple(e,W=w,H=h,FPS=fps),patch.object(e,"face_detector",return_value=None), \
                    patch.object(e,"_font_file",return_value=str(font)), \
                    patch.object(e,"find_font_file",return_value=str(font)), \
                    patch.object(e,"ensure_pkg",return_value=True):
                with patch.object(e,"_lyric_reserved_end",side_effect=lambda words,a,b:b):
                    old=e.lyric_punch_events(selected,style,3.)
                new=e.lyric_punch_events(selected,style,3.)
                self.assertEqual(len(old),len(new))
                self.assertEqual(len(new),1)
                self.assertEqual(new[0]["t0"],.44)
                self.assertAlmostEqual(old[0]["t1"],1.64)
                self.assertEqual(new[0]["t1"],1.)
                self.assertEqual(dict(old[0],t1=1.),new[0])  # only optional dwell changed
                def clip(label,events_):
                    layer=e.TypeLayer(copy.deepcopy(events_),w,h)
                    layer.prepare()
                    title=e.TitleFX(titles,"film")
                    self.assertTrue(title.ok)
                    frames=[]
                    for i in range(66):
                        t=i/fps
                        im=title.apply(np.full((h,w,3),24,np.uint8),t)
                        frames.append(layer.apply(im,t))
                    out=root/(label+".mp4")
                    subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","rawvideo","-pix_fmt","bgr24",
                      "-s",f"{w}x{h}","-r",str(fps),"-i","pipe:0","-an","-threads","1","-c:v","libx264",
                      "-crf","12","-pix_fmt","yuv420p",str(out)],input=np.stack(frames).tobytes(),
                      check=True,stderr=subprocess.PIPE,timeout=60)
                    self.assertFalse(subprocess.check_output([e.FFPROBE,"-v","error","-select_streams","a",
                        "-show_entries","stream=index","-of","csv=p=0",str(out)]).strip())
                    return np.frombuffer(subprocess.check_output([e.FFMPEG,"-v","error","-i",str(out),"-an",
                      "-f","rawvideo","-pix_fmt","bgr24","pipe:1"],timeout=60),np.uint8).reshape(-1,h,w,3)
                before=clip("old",old); after=clip("new",new); title_only=clip("title-only",[])
            self.assertEqual(len(before),66)
            self.assertEqual(len(after),66)
            self.assertEqual(len(title_only),66)
            # The separately rendered title's actual white glyph pixels are
            # an independent target. Red optional words must not erase them.
            def white(f): return f.min(axis=-1)>145
            def red(f):
                f=f.astype(np.int16)
                return (f[...,2]>145)&(f[...,2]>np.max(f[...,:2],axis=-1)+55)
            for i in (36,39,42,45,48):
                target=white(title_only[i])
                self.assertGreater(int(target.sum()),1000)
                lost0=int((target&~white(before[i])).sum())
                lost1=int((target&~white(after[i])).sum())
                self.assertGreater(lost0/target.sum(),.15)
                self.assertLess(lost1/target.sum(),.03)
                self.assertGreater(int(red(before[i]).sum()),3000)
                self.assertLess(abs(int(red(after[i]).sum())-int(red(title_only[i]).sum())),30)
            # Preserve the selected punch word from its original reveal through
            # the last unreserved displayed frame; no changed font or position.
            for i in (20,27,29):
                count0=int(red(before[i]).sum());count1=int(red(after[i]).sum())
                self.assertGreater(count0,1000)
                self.assertGreater(count1/count0,.96)
                self.assertLess(count1/count0,1.04)
            self.assertEqual(int(red(after[9]).sum()),0)
            print("Decoded title glyph retention at 1.3s:",
                  float((white(title_only[39])&white(before[39])).sum()/white(title_only[39]).sum()),
                  float((white(title_only[39])&white(after[39])).sum()/white(title_only[39]).sum()))

    def test_libass_optional_tail_does_not_follow_into_spoken_caption(self):
        import editor_ai as e
        w,h=480,854
        with tempfile.TemporaryDirectory() as td,patch.multiple(e,W=w,H=h):
            root=Path(td)
            plan=[e.shot(0,0.,1.003,t0=0.),e.shot(1,0.,.997,t0=1.003,dialogue=True)]
            ans=[dict(words=[]),dict(words=[dict(w="Arrival",s=0.,e=.8,prob=.99)])]
            full,selected=self.select(e,plan,[(1.003,2.)])
            old,new,clean=root/"old.ass",root/"new.ass",root/"clean.ass"
            def build(path,words):
                e.build_ass(path,plan,ans,"",True,2.,mode="montage",cap_style="classic",
                            lyrics=words,lyric_mode="phrase")
            with patch.object(e,"_lyric_reserved_end",side_effect=lambda words,a,b:b):
                build(old,selected)
            build(new,selected);build(clean,[])
            # The exact mixed-layer boundary is rounded inward to ASS time.
            old_lyrics=[s for s in events(old) if ",LyrP," in s]
            new_lyrics=[s for s in events(new) if ",LyrP," in s]
            self.assertEqual(old_lyrics[0],new_lyrics[0])
            self.assertIn("0:00:01.20,LyrP",old_lyrics[-1])
            self.assertIn("0:00:01.00,LyrP",new_lyrics[-1])
            self.assertEqual(old_lyrics[-1].split(",",3)[3],new_lyrics[-1].split(",",3)[3])
            self.assertEqual([x for x in events(old) if ",Cap," in x],[x for x in events(new) if ",Cap," in x])
            a,b,c=(render(e,p,w,h,1.1) for p in (old,new,clean))
            self.assertGreater(int((np.max(np.abs(a.astype(np.int16)-c.astype(np.int16)),axis=-1)>20).sum()),100)
            np.testing.assert_array_equal(b,c)
            # Full requested lyrics and an unreserved optional phrase keep
            # their prior display schedule; no blanket shortening or removal.
            with patch.object(e,"_lyric_reserved_end",side_effect=lambda words,a,b:b):
                expected=e.lyric_phrase_events(full,False)
            self.assertEqual(e.lyric_phrase_events(full,False),expected)
            _,safe=self.select(e,plan,[(1.35,2.)])
            self.assertEqual(e.lyric_phrase_events(safe,False),expected)
            # Even a dwell that nominally stops just before a fractional
            # boundary must not round outward across the next raster title.
            _,near=self.select(e,plan,[(1.0155,2.)])
            self.assertEqual(e._lyric_reserved_end(near,.44,1.0154),1.01)
            self.assertEqual(e._lyric_reserved_end(full,.44,1.0154),1.0154)


class ContinuingTitleJoinTests(unittest.TestCase):
    """Actual silent portrait writer with a continuing explicit intro word."""

    W,H,FPS=480,854,30

    @classmethod
    def source(cls,e,path,y,background=24,ambiguous=False):
        import cv2
        w,h,fps=cls.W,cls.H,cls.FPS
        frames=[]
        for i in range(35):
            fr=np.full((h,w,3),background,np.uint8)
            centers=(90+i%13-6,390+i%13-6) if ambiguous else (240+i%13-6,)
            radius=40 if ambiguous else 90
            for x in centers:
                cv2.rectangle(fr,(x-radius,y-55),(x+radius,y+55),(30,214,44),-1)
                cv2.circle(fr,(x-30,y-12),7,(20,25,20),-1)
                cv2.circle(fr,(x+30,y-12),7,(20,25,20),-1)
                cv2.rectangle(fr,(x-35,y+21),(x+35,y+26),(20,25,20),-1)
            frames.append(fr)
        subprocess.run([e.FFMPEG,"-v","error","-nostdin","-f","rawvideo","-pix_fmt","bgr24",
                        "-s",f"{w}x{h}","-r",str(fps),"-i","pipe:0","-an","-threads","1",
                        "-c:v","ffv1","-pix_fmt","bgr0",str(path)],input=np.stack(frames).tobytes(),
                       check=True,stderr=subprocess.PIPE,timeout=60)
        return str(path)

    @staticmethod
    def green(fr):
        q=fr.astype(np.int16)
        return (q[...,1]>100)&(q[...,1]>q[...,0]+45)&(q[...,1]>q[...,2]+45)

    @staticmethod
    def white(fr):
        return fr.min(-1)>145

    @classmethod
    def actual_render(cls,e,root,srcs,label,*,prior=False,title=True,transition=False,
                      detector=None,reuse=None):
        import copy
        w,h,fps=cls.W,cls.H,cls.FPS
        plan=[e.shot(si,0.,.7,t0=j*.7,zoom="static",base=1.,zi=0.,no_track=True)
              for j,si in enumerate((0,1))]
        if transition:
            plan[1].update(tin="zoom",tr_in=.20)
        infos=[e.media_info(p) for p in srcs]
        assert not any(info["has_audio"] for info in infos)
        style=dict(contrast=1.,sat=1.,looks=True,grade=False,sharpen=0.,
                   vignette=False,grain=0.,loop=True,glow=0.)
        popen,reader=e.subprocess.Popen,e.ShotReader
        times,muxes,positions,shifts,detector_calls=[],[],[],[],[]
        class Reader(reader):
            def get(self,*a,**kw):
                fr=super().get(*a,**kw)
                times.append(self.sample_time)
                return fr
        def mux(cmd,*args,**kwargs):
            cmd=list(cmd)
            if "-map" in cmd and "1:a" in cmd:
                pos=cmd.index("-i",cmd.index("-i")+1)
                del cmd[pos:pos+2]
                for flag,val in (("-map","1:a"),("-c:a","copy")):
                    i=next(i for i in range(len(cmd)-1) if cmd[i:i+2]==[flag,val])
                    del cmd[i:i+2]
                cmd.insert(-1,"-an")
                assert "unused-no-audio" not in cmd
                muxes.append(True)
            return popen(cmd,*args,**kwargs)
        def local_detector(*args,**kwargs):
            detector_calls.append(kwargs.get("download",True))
            return detector
        out=root/(label+".mp4")
        with patch.object(e,"master_audio",return_value="unused-no-audio"), \
             patch.object(e,"pick_encoder",return_value="libx264"),patch.object(e,"ShotReader",Reader), \
             patch.object(e.subprocess,"Popen",side_effect=mux), \
             patch.object(e,"face_detector",side_effect=local_detector), \
             patch.object(e,"find_font_file",return_value=str(root/"fixture.ttf")), \
             patch.object(e,"ensure_pkg",return_value=True),patch.dict(e.os.environ,EDITOR_RIFE="off",EDITOR_TITLE_INFRONT="0"):
            tfx=(reuse or e.TitleFX([(0.,1.4,"ARRIVAL")],None)) if title else None
            if tfx is not None:
                assert tfx.ok
                raw_apply,join=tfx.apply,tfx._join_shift
                def traced_apply(img,gt,**kwargs):
                    fr=raw_apply(img,gt,**kwargs)
                    positions.append(tfx.place_for[(0.,"ARRIVAL")])
                    return fr
                def traced_join(*args,**kwargs):
                    dy=0 if prior else join(*args,**kwargs)
                    shifts.append(dy)
                    return dy
                with patch.object(tfx,"apply",side_effect=traced_apply),patch.object(tfx,"_join_shift",side_effect=traced_join):
                    e.render(copy.deepcopy(plan),srcs,infos,root,None,None,out,dict(style),"crop",None,None,titles=tfx)
            else:
                e.render(copy.deepcopy(plan),srcs,infos,root,None,None,out,dict(style),"crop",None,None)
        assert muxes==[True]
        assert not subprocess.check_output([e.FFPROBE,"-v","error","-select_streams","a",
            "-show_entries","stream=index","-of","csv=p=0",str(out)]).strip()
        data=subprocess.check_output([e.FFMPEG,"-v","error","-i",str(out),"-an","-f","rawvideo",
                                      "-pix_fmt","bgr24","pipe:1"],timeout=60)
        frames=np.frombuffer(data,np.uint8).reshape(-1,h,w,3)
        assert len(frames)==len(times)==42 and all(t is not None for t in times)
        return dict(frames=frames,times=times,positions=positions,shifts=shifts,
                    detector_calls=detector_calls,title=tfx)

    def test_decoded_continuing_word_avoids_unique_subject_at_plain_join(self):
        import hashlib
        from PIL import ImageFont
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td,patch.multiple(e,W=self.W,H=self.H,FPS=self.FPS):
            root=Path(td)
            (root/"fixture.ttf").write_bytes(ImageFont.load_default(size=24).font_bytes)
            srcs=[self.source(e,root/"low.mkv",560,background=34),
                  self.source(e,root/"high.mkv",307)]
            hashes=[hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in srcs]
            clean=self.actual_render(e,root,srcs,"clean",title=False)
            old=self.actual_render(e,root,srcs,"before",prior=True)
            new=self.actual_render(e,root,srcs,"after")
            self.assertEqual(clean["times"],old["times"])
            self.assertEqual(old["times"],new["times"])
            self.assertEqual(hashes,[hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in srcs])
            self.assertEqual(old["positions"],[.36]*42)
            self.assertEqual(new["positions"][:21],[.36]*21)
            self.assertEqual(len(set(new["positions"][21:])),1)  # stability, not frame-by-frame movement
            self.assertAlmostEqual(new["positions"][21],.24,delta=.002)
            self.assertEqual(new["shifts"],[-102])
            self.assertEqual(new["detector_calls"],[True,False])  # no new model fetch
            old_ret,new_ret,old_core,new_core,old_overlap,new_overlap=[],[],[],[],[],[]
            for i in range(21,39):
                target=self.green(clean["frames"][i])
                self.assertGreater(int(target.sum()),19000)
                old_mask=self.green(old["frames"][i]);new_mask=self.green(new["frames"][i])
                old_white=self.white(old["frames"][i]);new_white=self.white(new["frames"][i])
                old_ret.append(float((old_mask&target).sum()/target.sum()))
                new_ret.append(float((new_mask&target).sum()/target.sum()))
                old_core.append(int(old_white.sum()));new_core.append(int(new_white.sum()))
                old_overlap.append(int((old_white&target).sum()))
                new_overlap.append(int((new_white&target).sum()))
                self.assertGreater(old_overlap[-1],3000)
                self.assertLessEqual(new_overlap[-1],max(3,int(.0002*target.sum())))  # codec edge rounding
            self.assertLess(max(old_ret),.85)
            self.assertGreater(min(new_ret),.995)
            self.assertGreater(min(np.asarray(new_core)/old_core),.985)
            self.assertLess(float(np.abs(old["frames"][:21].astype(np.int16)-new["frames"][:21]).mean()),.2)
            # A second render on the same title object must start from the
            # first shot's geometry, not inherit the moved band from the prior pass.
            again=self.actual_render(e,root,srcs,"after-repeat",reuse=new["title"])
            self.assertEqual(again["positions"],new["positions"])
            self.assertEqual(again["shifts"],new["shifts"])
            np.testing.assert_array_equal(again["frames"],new["frames"])
            print(json.dumps(dict(old_subject_retention=min(old_ret),new_subject_retention=min(new_ret),
                     min_glyph_retention=float(min(np.asarray(new_core)/old_core)),
                     max_old_core_overlap=max(old_overlap),max_new_core_overlap=max(new_overlap),
                     frame_count=len(new["times"]),position=new["positions"][21],rerender_identical=True)))

    def test_actual_safe_ambiguous_intentional_join_and_annotated_local_face_controls(self):
        from PIL import ImageFont
        import editor_ai as e
        with tempfile.TemporaryDirectory() as td,patch.multiple(e,W=self.W,H=self.H,FPS=self.FPS):
            root=Path(td)
            (root/"fixture.ttf").write_bytes(ImageFont.load_default(size=24).font_bytes)
            low=self.source(e,root/"low.mkv",560,background=34)
            safe=self.source(e,root/"safe.mkv",600)
            ambiguous=self.source(e,root/"ambiguous.mkv",307,ambiguous=True)
            high=self.source(e,root/"high.mkv",307)
            for name,src,transition,expected in (("safe",safe,False,[0]),
                                                ("ambiguous",ambiguous,False,[0]),
                                                ("intentional-zoom",high,True,[])):
                with self.subTest(case=name):
                    before=self.actual_render(e,root,[low,src],name+"-before",prior=True,transition=transition)
                    after=self.actual_render(e,root,[low,src],name+"-after",transition=transition)
                    self.assertEqual(after["shifts"],expected)
                    self.assertEqual(before["positions"],after["positions"])
                    self.assertEqual(before["times"],after["times"])
                    np.testing.assert_array_equal(before["frames"],after["frames"])
            # Mid-gray surroundings deliberately make the sparse-scene
            # detector abstain. Only an injected local detector's precise
            # annotated target geometry is supplied, no inference claim.
            class Annotated:
                def detect(self,im):
                    mask=ContinuingTitleJoinTests.green(im)
                    yy,xx=np.where(mask)
                    if not len(xx):
                        return None,None
                    row=np.zeros(15,np.float32)
                    row[:4]=(xx.min(),yy.min(),xx.max()-xx.min()+1,yy.max()-yy.min()+1)
                    row[-1]=.95
                    return None,row[None]
            midlow=self.source(e,root/"midlow.mkv",560,background=120)
            midhigh=self.source(e,root/"midhigh.mkv",307,background=120)
            paths=[midlow,midhigh]
            no_detector=self.actual_render(e,root,paths,"face-no-detector")
            self.assertEqual(no_detector["shifts"],[0])
            old=self.actual_render(e,root,paths,"face-before",prior=True,detector=Annotated())
            new=self.actual_render(e,root,paths,"face-after",detector=Annotated())
            clean=self.actual_render(e,root,paths,"face-clean",title=False)
            self.assertEqual(new["detector_calls"],[True,False])
            self.assertEqual(new["times"],old["times"])
            self.assertGreater(new["shifts"][0],0)  # conservative expanded face geometry leaves the lower band
            for i in (21,24,30,36):
                m=self.green(clean["frames"][i])
                self.assertGreater(int((self.white(old["frames"][i])&m).sum()),3000)
                self.assertEqual(int((self.white(new["frames"][i])&m).sum()),0)
                self.assertGreater(float((self.green(new["frames"][i])&m).sum()/m.sum()),.99)
                self.assertGreater(float(self.white(new["frames"][i]).sum()/self.white(old["frames"][i]).sum()),.98)
            # An explicitly requested in-front matte retains its own
            # compositing semantics, not an automatic position rewrite.
            with patch.object(e,"find_font_file",return_value=str(root/"fixture.ttf")), \
                 patch.object(e,"ensure_pkg",return_value=True),patch.dict(e.os.environ,EDITOR_TITLE_INFRONT="0"):
                tfx=e.TitleFX([(0.,1.4,"ARRIVAL")],None)
                tfx.seg=lambda _:None
                self.assertEqual(tfx._join_shift(clean["frames"][21],np.ones((self.H,self.W),np.float32),.36),0)
            print("Actual no-overlap, ambiguous region, intentional zoom unchanged; annotated-face overlap restored.")


if __name__=='__main__':
    unittest.main()
