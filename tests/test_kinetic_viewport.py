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


if __name__=='__main__':
    unittest.main()
