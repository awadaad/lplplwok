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


if __name__=='__main__':
    unittest.main()
