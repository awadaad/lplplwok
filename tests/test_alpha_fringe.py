"""Actual effect-body replay, silent synthetic pixels, no model initialization.

Use --probe for metrics before/after. The face-detector fixture provides
geometry only; it is not an identity or real-face test.
"""
import ast
import json
import math
from pathlib import Path
import sys
import unittest

import cv2
import numpy as np


SOURCE=Path(__file__).resolve().parents[1]/"editor_ai.py"


class Capture:
    def __init__(self):
        self.warps=[]
        self.polygon=None
        self.shadow=None

    def __getattr__(self,key):
        return getattr(cv2,key)

    def warpAffine(self,pixels,matrix,size,**kw):
        output=cv2.warpAffine(pixels,matrix,size,**kw)
        self.warps.append((pixels.copy(),matrix.copy(),output.copy()))
        return output

    def warpPerspective(self,pixels,matrix,size,**kw):
        output=cv2.warpPerspective(pixels,matrix,size,**kw)
        self.warps.append((pixels.copy(),matrix.copy(),output.copy()))
        return output

    def fillConvexPoly(self,image,points,color):
        out=cv2.fillConvexPoly(image,points,color)
        self.shadow=out.copy()
        return out

    def polylines(self,image,points,closed,color,thickness,line_type):
        self.polygon=(points,closed,color,thickness,line_type)
        return cv2.polylines(image,*self.polygon)


def effect(name,cap,w,h):
    # Compile just the exact production function from the checkout, bypassing
    # bot/model startup. The independent reference below never calls it.
    function=next(x for x in ast.parse(SOURCE.read_text(encoding="utf-8")).body
                  if isinstance(x,ast.FunctionDef) and x.name==name)
    class Detector:
        def detect(self,_):
            return None,np.float32([[0,0,180,180,self.sw*.39,self.sh*.48,self.sw*.61,self.sh*.48,
                                    0,0,0,0,0,0,.99]])
    def detector(sw,sh):
        d=Detector()
        d.sw,d.sh=sw,sh
        return d
    env=dict(np=np,cv2=cap,math=math,W=w,H=h,even=lambda value:2*round(value/2),face_detector=detector)
    exec(compile(ast.Module(body=[function],type_ignores=[]),str(SOURCE),"exec"),env)
    return env[name]


def exact_warp(source,matrix,w,h):
    # Bilinear premultiplied RGB and geometric coverage, using the exact
    # inverse homography and four separate double-precision tent contributions.
    # No OpenCV color warp or preinterpolated value is reused.
    matrix=np.vstack((matrix,[0,0,1.])) if matrix.shape==(2,3) else matrix
    yy,xx=np.indices((h,w),dtype=np.float64)
    positions=np.stack((xx,yy,np.ones_like(xx)),axis=-1)@np.linalg.inv(matrix).T
    sx,sy=positions[...,0]/positions[...,2],positions[...,1]/positions[...,2]
    bx,by=np.floor(sx).astype(np.int32),np.floor(sy).astype(np.int32)
    sh,sw=source.shape[:2]
    color=np.zeros((h,w,3),np.float64)
    coverage=np.zeros((h,w),np.float64)
    for dx,dy in ((0,0),(1,0),(0,1),(1,1)):
        x,y=bx+dx,by+dy
        inside=(x>=0)&(x<sw)&(y>=0)&(y<sh)
        weight=np.maximum(0,1-np.abs(sx-x))*np.maximum(0,1-np.abs(sy-y))*inside
        color+=source[y.clip(0,sh-1),x.clip(0,sw-1)]*weight[...,None]
        coverage+=weight
    return color,coverage


def metric(actual,expected,edge):
    diff=np.abs(actual.astype(np.int16)-expected.astype(np.int16))
    return dict(shape=list(actual.shape),edge_pixels=int(edge.sum()),
                edge_mae=round(float(diff[edge].mean()),5),edge_max=int(diff[edge].max()),
                full_mae=round(float(diff.mean()),5),full_max=int(diff.max()))


def measure(w,h):
    yy,xx=np.indices((h,w))
    img=np.stack((160+xx%78,120+yy%117,80+(xx+3*yy)%163),axis=-1).astype(np.uint8)
    cap=Capture()
    observed=effect("fx_eyestrip",cap,w,h)(img,(255,204,120),.31)
    expected=cv2.addWeighted(np.full((h,w,3),228,np.uint8),.85,cv2.GaussianBlur(img,(0,0),25),.15,0)
    edge=np.zeros((h,w),bool)
    assert len(cap.warps)==6
    for i in range(0,6,2):
        pixels,matrix,_=cap.warps[i]
        _,mask_matrix,sampled_mask=cap.warps[i+1]
        assert np.array_equal(matrix,mask_matrix)
        premul,coverage=exact_warp(pixels,matrix,w,h)
        shadow=cv2.GaussianBlur(sampled_mask,(0,0),12)[...,None]
        shaded=expected.astype(np.float32)*(1-.25*shadow)
        expected=np.clip(shaded*(1-coverage[...,None])+premul,0,255).astype(np.uint8)
        edge|=(sampled_mask>0)&(sampled_mask<1)
    eye=metric(observed,expected,edge)

    cap=Capture()
    observed=effect("fx_card",cap,w,h)(img,.37,1.,1)
    picture,matrix,_=cap.warps[0]
    _,mask_matrix,sampled_mask=cap.warps[1]
    assert np.array_equal(matrix,mask_matrix)
    premul,coverage=exact_warp(picture,matrix,w,h)
    shadow=cv2.GaussianBlur(cap.shadow,(0,0),w*.012).astype(np.float32)[...,None]/255
    backdrop=cv2.GaussianBlur(cv2.resize(img,(w//8,h//8),interpolation=cv2.INTER_AREA),(0,0),3)
    backdrop=(cv2.resize(backdrop,(w,h))*.35).astype(np.uint8)
    shaded=(backdrop.astype(np.float32)*(1-.75*shadow)).astype(np.uint8)
    expected=np.clip(shaded*(1-coverage[...,None])+premul,0,255).astype(np.uint8)
    cv2.polylines(expected,*cap.polygon)
    edge=(sampled_mask>0)&(sampled_mask<255)
    return dict(eye_strip=eye,card=metric(observed,expected,edge))


def run():
    return {name:measure(w,h) for name,w,h in (("portrait",192,320),("square",240,240),("landscape",320,192))}


class AlphaFringeTests(unittest.TestCase):
    def test_exact_effect_geometry_and_single_alpha_application(self):
        for name,row in run().items():
            with self.subTest(format=name):
                self.assertGreater(row["eye_strip"]["edge_pixels"],100)
                self.assertLess(row["eye_strip"]["edge_mae"],1.5)
                self.assertLessEqual(row["eye_strip"]["edge_max"],9)
                self.assertLess(row["eye_strip"]["full_mae"],.4)
                self.assertLess(row["card"]["full_mae"],.5)
                self.assertLessEqual(row["card"]["full_max"],9)
                self.assertEqual(row["card"]["shape"],row["eye_strip"]["shape"])


if __name__=="__main__":
    if "--probe" in sys.argv:
        print(json.dumps(run(),indent=2))
    else:
        unittest.main()
