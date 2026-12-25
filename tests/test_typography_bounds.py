"""Decoded visual-only typography block retention using actual TypeLayer bodies."""
import ast
import copy
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import cv2
import numpy as np
from PIL import ImageFont


SOURCE=Path(__file__).resolve().parents[1]/"editor_ai.py"
COLORS=[(255,32,32),(32,255,32),(32,32,255)]


def layer_class(font):
    # Execute only the production font/layout/effect bodies, no bot/model startup.
    nodes=ast.parse(SOURCE.read_text(encoding="utf-8")).body
    selected=[node for node in nodes if getattr(node,"name",None) in ("clamp","back_out","TypeLayer","UserError")]
    scope=dict(np=np,cv2=cv2,math=math,_font_file=lambda _:str(font),log=lambda *args:None)
    exec(compile(ast.Module(body=selected,type_ignores=[]),str(SOURCE),"exec"),scope)
    return scope["TypeLayer"]


def event(center):
    words=["RISE","ABOVE","LIMITS"]
    return dict(t0=0.,t1=1.2,size=.14,ref_ar=9/16,cx=.5,cy=center,
                line_cy=[center-.10,center,center+.10],pop=True,glow=0.,
                font="condensed",color=(255,255,255),
                lines=[[dict(w=word,color=color,t=.15)] for word,color in zip(words,COLORS)])


def render(cls,e,w,h):
    layer=cls([copy.deepcopy(e)],w,h)
    assert layer.ok
    layer.prepare()
    frames=[layer.apply(np.full((h,w,3),20,np.uint8),i/12) for i in range(12)]
    return np.stack(frames),layer.events[0]


def roundtrip(frames,path):
    n,h,w,_=frames.shape
    subprocess.run(["ffmpeg","-v","error","-nostdin","-f","rawvideo","-pix_fmt","bgr24",
                    "-s",f"{w}x{h}","-r","12","-i","pipe:0","-an","-threads","1",
                    "-c:v","libx264","-crf","12","-pix_fmt","yuv420p",str(path)],
                   input=frames.tobytes(),check=True,stderr=subprocess.PIPE,timeout=60)
    data=subprocess.check_output(["ffmpeg","-v","error","-nostdin","-i",str(path),"-an",
                                  "-f","rawvideo","-pix_fmt","bgr24","pipe:1"],timeout=60)
    return np.frombuffer(data,np.uint8).reshape(n,h,w,3)


def core(frames,index):
    # Distinct text colors permit a count and centroid per actual decoded word
    # without OCR, protected content, captions supplied by a recording, or
    # treating dark padding as missing glyphs.
    a=frames.astype(np.int16)
    c=2-index
    rest=np.max(a[..., [i for i in range(3) if i!=c]],axis=-1)
    return (a[...,c]>145)&(a[...,c]>rest+55)


def measure(cls,root,w,h):
    class Legacy(cls):
        def _fit_vertical(self,e,px):
            return px
    control=event(.50);edge=event(.86)
    reference,ref_e=render(Legacy,control,w,h)
    safe,safe_e=render(cls,control,w,h)
    before,old_e=render(Legacy,edge,w,h)
    after,new_e=render(cls,edge,w,h)
    ref=roundtrip(reference,root/"reference.mp4")
    old=roundtrip(before,root/"old.mp4")
    new=roundtrip(after,root/"new.mp4")
    result=dict(width=w,height=h,old_px=old_e["_px"],new_px=new_e["_px"],
                safe_unchanged=bool(np.array_equal(reference,safe)),words=[],
                old_centers=old_e.get("line_cy"),new_centers=new_e.get("line_cy"),
                word_times_unchanged=all(a.get("t")==b.get("t") for x,y in zip(old_e["lines"],new_e["lines"])
                                        for a,b in zip(x,y)))
    for i,word in enumerate(("RISE","ABOVE","LIMITS")):
        target=core(ref,i).sum((1,2))
        a=core(old,i).sum((1,2));b=core(new,i).sum((1,2))
        eligible=target>=50
        assert eligible.any()
        result["words"].append(dict(word=word,reference_peak=int(target.max()),
                old_peak=int(a.max()),new_peak=int(b.max()),
                old_min_retention=round(float(np.min(a[eligible]/target[eligible])),4),
                new_min_retention=round(float(np.min(b[eligible]/target[eligible])),4)))
    # All words' simultaneous visible core masks must remain ordered and
    # inside the frame after the block move, even during the pop animation.
    report=[]
    for t in (.18,.19,.20,.25,.5):
        e=copy.deepcopy(edge)
        layer=cls([e],w,h)
        # Capture actual per-word alpha geometry before clipping, independent
        # of its final composited color. Derive scaled raster as apply does.
        captured=[]
        original=layer._blend
        def blend(frame,im,cx,cy,sc,al):
            alpha=im["a"]
            if abs(sc-1.)>.01:
                alpha=cv2.resize(alpha,None,fx=sc,fy=sc)
            yy,xx=np.where(alpha>.5)
            if len(yy):
                y0=int(cy-alpha.shape[0]/2)
                captured.append((y0+int(yy.min()),y0+int(yy.max())))
            return original(frame,im,cx,cy,sc,al)
        layer._blend=blend
        layer.apply(np.full((h,w,3),20,np.uint8),t)
        report.append(captured)
    result["animated_core_fits"]=all(len(r)==3 and all(0<=a<=b<h for a,b in r) for r in report)
    result["animated_core_disjoint"]=all(all(a[1]<b[0] for a,b in zip(r,r[1:])) for r in report)
    return result


def run():
    with tempfile.TemporaryDirectory(prefix="editor-type-bounds-") as directory:
        root=Path(directory)
        # Pillow ships this small font; no font download or platform-specific
        # typeface lookup. This is a glyph geometry test, not a style ranking.
        font=root/"fixture.ttf"
        font.write_bytes(ImageFont.load_default(size=24).font_bytes)
        cls=layer_class(font)
        result={}
        for name,w,h in (("portrait",180,320),("square",240,240),("landscape",320,180)):
            dest=root/name;dest.mkdir()
            result[name]=measure(cls,dest,w,h)
        return result




class TypographyBoundsTests(unittest.TestCase):
    def test_decoded_picture_retains_all_words_with_safe_control_unchanged(self):
        for name,row in run().items():
            with self.subTest(format=name):
                self.assertEqual(row["old_px"],row["new_px"])
                self.assertTrue(row["safe_unchanged"])
                self.assertTrue(row["word_times_unchanged"])
                self.assertTrue(row["animated_core_fits"])
                self.assertTrue(row["animated_core_disjoint"])
                self.assertLess(row["words"][-1]["old_min_retention"],.8)
                for word in row["words"]:
                    self.assertGreater(word["new_min_retention"],.95)
                old=[int(y*row["height"]) for y in row["old_centers"]]
                new=[int(y*row["height"]) for y in row["new_centers"]]
                self.assertEqual(np.diff(old).tolist(),np.diff(new).tolist())

    def test_font_floor_compacts_or_fails_explicitly_without_clipped_output(self):
        with tempfile.TemporaryDirectory() as td:
            font=Path(td)/"fixture.ttf"
            font.write_bytes(ImageFont.load_default(size=24).font_bytes)
            cls=layer_class(font)
            # Tiny output, deliberately widely spaced reference lines,
            # minimum-sized glyphs. Fit them without reducing readability.
            compact=event(.5)
            compact["line_cy"]=[.01,.50,.99]
            layer=cls([compact],80,52)
            size=layer._layout(compact,12)
            self.assertEqual(size,12)
            image=layer.apply(np.full((52,80,3),20,np.uint8),.6)
            bands=[]
            for i in range(3):
                y,x=np.where(core(image[None],i)[0])
                self.assertGreater(len(y),2)
                self.assertGreaterEqual(int(y.min()),1)
                self.assertLess(int(y.max()),51)
                bands.append((int(y.min()),int(y.max())))
            self.assertTrue(all(a[1]<b[0] for a,b in zip(bands,bands[1:])))
            # This many separately readable rows cannot fit in 32 pixels at
            # the existing font floor, even with compact safe line spacing.
            impossible=event(.5)
            impossible["lines"]=[[dict(w="WORD",t=.0)] for _ in range(9)]
            impossible["line_cy"]=None
            layer=cls([impossible],80,32)
            for _ in range(2):
                with self.assertRaisesRegex(Exception,"Typography block cannot fit"):
                    layer.prepare()
                self.assertNotIn("_px",impossible)

    def test_normal_vertical_master_glyph_bounds_and_safe_identity(self):
        with tempfile.TemporaryDirectory() as td:
            font=Path(td)/"fixture.ttf"
            font.write_bytes(ImageFont.load_default(size=24).font_bytes)
            cls=layer_class(font)
            class Legacy(cls):
                def _fit_vertical(self,e,px):
                    return px
            w,h=1080,1920
            base=np.full((h,w,3),20,np.uint8)
            control=event(.5)
            old=Legacy([copy.deepcopy(control)],w,h);old.prepare()
            new=cls([copy.deepcopy(control)],w,h);new.prepare()
            np.testing.assert_array_equal(new.apply(base.copy(),.6),old.apply(base.copy(),.6))
            for center in (.14,.86):
                layer=cls([event(center)],w,h)
                layer.prepare()
                frame=layer.apply(base.copy(),.6)
                bands=[]
                for i in range(3):
                    y,x=np.where(core(frame[None],i)[0])
                    self.assertGreater(len(y),100)
                    self.assertGreaterEqual(int(y.min()),1)
                    self.assertLess(int(y.max()),h-1)
                    bands.append((int(y.min()),int(y.max())))
                self.assertTrue(all(a[1]<b[0] for a,b in zip(bands,bands[1:])))


if __name__=="__main__":
    if "--probe" in sys.argv:
        print(json.dumps(run(),indent=2))
    else:
        unittest.main()
