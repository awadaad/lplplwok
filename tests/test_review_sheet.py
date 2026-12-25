"""Visual-only paired fixture: diagnostic labels must never hide video pixels."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch

import cv2
import numpy as np
from studio import competition,critic


def make_master(path,w,h):
    fps=12
    frames=[]
    for i in range(24):
        frame=np.full((h,w,3),(46,62,88),np.uint8)
        # A title-like row of white picture marks near the actual top edge.
        # These are part of the rendered video, not sheet annotations.
        for x in np.linspace(.59,.91,6):
            cv2.rectangle(frame,(round((x-.015)*w),round(.005*h)),
                          (round((x+.015)*w),round(.035*h)),(255,255,255),-1)
        # Asymmetric moving colored marker makes frame choice and orientation
        # independently measurable, instead of using identical stills.
        cx=round(w*(.15+.65*i/23))
        cy=round(h*(.55+.18*i/23))
        cv2.circle(frame,(cx,cy),max(4,round(.055*min(w,h))),(15,235,29),-1)
        frames.append(frame)
    subprocess.run(["ffmpeg","-v","error","-nostdin","-f","rawvideo","-pix_fmt","bgr24",
                    "-s",f"{w}x{h}","-r",str(fps),"-i","pipe:0","-an","-threads","1",
                    "-c:v","libx264","-pix_fmt","yuv420p",str(path)],
                   input=np.stack(frames).tobytes(),check=True,stderr=subprocess.PIPE,timeout=60)
    return fps


def old_tile(image,row):
    """The exact prior color-sheet in-picture metadata operation."""
    image=image.copy()
    cv2.rectangle(image,(0,0),(384,34),(0,0,0),-1)
    status=row["status"]
    cv2.putText(image,f"{row['t0']:.1f}s  {status}",(4,13),0,.42,
                (80,255,80) if status.startswith("CONFIRMED") else (40,40,255),1,cv2.LINE_AA)
    cv2.putText(image,row["source"][:46],(4,28),0,.36,(230,230,230),1,cv2.LINE_AA)
    return image


def measure(path,fps,root):
    rows=[dict(t0=i/3,dur=1/3,status="CONFIRMED 100%",source=f"fixture {i+1}") for i in range(6)]
    path_new=root/"new.jpg"
    assert critic.color_midpoint_sheet(path,rows,path_new,fps)==str(path_new)
    new=cv2.imread(str(path_new))
    cap=cv2.VideoCapture(str(path))
    expected=[]
    try:
        for row in rows:
            index=int((row["t0"]+row["dur"]/2)*fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES,index)
            ok,frame=cap.read()
            assert ok
            h,w=frame.shape[:2]
            expected.append(cv2.resize(frame,(384,int(384*h/w))))
    finally:
        cap.release()
    h,w=expected[0].shape[:2]
    legacy=[old_tile(frame,row) for frame,row in zip(expected,rows)]
    legacy.extend(np.zeros_like(legacy[0]) for _ in range(4))
    old_path=root/"old.jpg"
    cv2.imwrite(str(old_path),np.vstack([np.hstack(legacy[:5]),np.hstack(legacy[5:])]),
                [cv2.IMWRITE_JPEG_QUALITY,85])
    old=cv2.imread(str(old_path))
    result=dict(image_shape=[h,w],legacy_sheet_shape=list(old.shape[:2]),
                corrected_sheet_shape=list(new.shape[:2]),glyph_pixels=0,
                old_glyph_recalled=0,new_glyph_recalled=0,old_top_mae=[],new_top_mae=[],
                max_marker_error_px=0.,max_y_marker_error_px=0.)
    def center(image):
        good=(image[...,1]>155)&(image[...,1]>image[...,0].astype(np.int16)+50)&(image[...,1]>image[...,2].astype(np.int16)+50)
        y,x=np.where(good)
        return float(x.mean()),float(y.mean())
    for i,frame in enumerate(expected):
        r,c=divmod(i,5)
        reference=frame
        before=old[r*h:(r+1)*h,c*w:(c+1)*w]
        y0=r*(h+34)+34
        after=new[y0:y0+h,c*w:(c+1)*w]
        assert after.shape==reference.shape
        # All white picture pixels inside the region the old metadata bar
        # covered; reject label text by restricting to the title's true area.
        area=np.s_[0:35,210:370]
        glyph=np.all(reference[area]>228,axis=2)
        result["glyph_pixels"]+=int(glyph.sum())
        result["old_glyph_recalled"]+=int(np.sum(glyph & np.all(before[area]>228,axis=2)))
        result["new_glyph_recalled"]+=int(np.sum(glyph & np.all(after[area]>228,axis=2)))
        result["old_top_mae"].append(float(np.abs(before[:35].astype(np.int16)-reference[:35]).mean()))
        result["new_top_mae"].append(float(np.abs(after[:35].astype(np.int16)-reference[:35]).mean()))
        a,b=center(after),center(reference)
        result["max_marker_error_px"]=max(result["max_marker_error_px"],abs(a[0]-b[0]))
        result["max_y_marker_error_px"]=max(result["max_y_marker_error_px"],abs(a[1]-b[1]))
    for key in ("old_top_mae","new_top_mae"):
        result[key]=round(float(np.mean(result[key])),5)
    result["old_glyph_recall"]=round(result["old_glyph_recalled"]/result["glyph_pixels"],5)
    result["new_glyph_recall"]=round(result["new_glyph_recalled"]/result["glyph_pixels"],5)
    header=new[:34,:384]
    result["header_green_pixels"]=int(np.sum((header[...,1]>150)&(header[...,1]>header[...,2].astype(np.int16)+40)))
    result["source_label_pixels"]=int(np.sum(np.min(header[19:33],axis=2)>145))
    single=root/"single.jpg"
    assert critic.color_midpoint_sheet(path,rows[:1],single,fps)==str(single)
    result["single_sheet_shape"]=list(cv2.imread(str(single)).shape[:2])
    empty=new[h+34:2*(h+34),384:768]
    result["unused_picture_gray_mae"]=round(float(np.abs(empty[34:].astype(np.int16)-128).mean()),5)
    result["unused_header_marks"]=int(np.sum(np.min(empty[:34],axis=2)<90))
    # Confirm the actual comparison's image bytes and diagnostic-layout
    # warning, without pretending a mocked model proves a preference.
    ask=Mock(return_value={"winner":1,"reason":"fixture"})
    competition.compare_sheets({"sheet":path_new},{"sheet":path_new},{},ask)
    prompt=ask.call_args.args[0]
    result["review_receives_exact_sheet"]=base64.b64decode(ask.call_args.kwargs["images"][0])==path_new.read_bytes()
    result["review_layout_warning"]="diagnostic layout, not on-screen content" in prompt
    repair=Mock(return_value={"index":1,"action":"clean_transition","reason":"fixture"})
    competition.propose_repair({"sheet":path_new,"_motion_sheet":path_new,"pace":1.,
                                "timeline":[{"dur":1.},{"dur":1.}],"fps":fps},
                               {"watch":{"joins":[dict(index=1,kind="zoom",cost=.3,
                                                       accent=0.,detail_loss=.1)]}},
                               {},repair)
    result["repair_layout_warning"]="diagnostic layout, not on-screen content" in repair.call_args.args[0]
    return result


def run():
    results={}
    with tempfile.TemporaryDirectory(prefix="editor-color-sheet-") as directory:
        for name,w,h in (("portrait",180,320),("square",180,180),("landscape",320,180)):
            root=Path(directory)/name
            root.mkdir()
            path=root/"master.mp4"
            fps=make_master(path,w,h)
            results[name]=measure(path,fps,root)
    return results


class ColorReviewSheetTests(unittest.TestCase):
    def test_paired_encoded_silent_controls(self):
        for name,row in run().items():
            with self.subTest(format=name):
                h,w=row["image_shape"]
                self.assertEqual(row["corrected_sheet_shape"],[2*(h+34),5*w])
                self.assertEqual(w,384)
                self.assertGreater(row["glyph_pixels"],100)
                self.assertLess(row["old_glyph_recall"],.1)
                self.assertGreater(row["new_glyph_recall"],.93)
                self.assertLess(row["new_top_mae"],2.5)
                self.assertGreater(row["old_top_mae"],row["new_top_mae"]+20.)
                self.assertLess(row["max_marker_error_px"],.6)
                self.assertLess(row["max_y_marker_error_px"],.6)
                self.assertGreater(row["header_green_pixels"],10)
                self.assertGreater(row["source_label_pixels"],10)
                self.assertEqual(row["single_sheet_shape"],[h+34,w])
                self.assertLess(row["unused_picture_gray_mae"],.1)
                self.assertGreater(row["unused_header_marks"],10)
                self.assertTrue(row["review_receives_exact_sheet"])
                self.assertTrue(row["review_layout_warning"])
                self.assertTrue(row["repair_layout_warning"])

    def test_out_of_bounds_dimensions_omitted_and_capture_released(self):
        cap=Mock()
        cap.get.return_value=12
        cap.read.return_value=(True,np.zeros((100,5,3),np.uint8))
        with tempfile.TemporaryDirectory() as td,patch("cv2.VideoCapture",return_value=cap):
            dest=Path(td)/"sheet.jpg"
            self.assertIsNone(critic.color_midpoint_sheet("fixture.mp4",[dict(t0=0.,dur=1.)],dest))
            self.assertFalse(dest.exists())
        cap.release.assert_called_once()


if __name__=="__main__":
    if "--probe" in sys.argv:
        print(json.dumps(run(),indent=2))
    else:
        unittest.main()
