"""Actual authored JPEG sprites and offline mocked Stage-A evidence only."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import cv2
import numpy as np

import editor_ai as editor
from studio import preview_evidence as pv


IDENT = "abcdefghijk"
W, H, ROWS, COLS = 32, 24, 10, 10
URLS = [f"https://i.ytimg.com/sb/{IDENT}/storyboard3_L2/M{i}.jpg?sigh=fixture"
        for i in range(2)]


def cell(k):
    z = np.full((H, W, 3), 45, np.uint8)
    cv2.rectangle(z, (2, 2), (W-3, H-3), (int(k % 220)+20, 220, 40), -1)
    for i in range(7):
        if (k >> i) & 1:
            cv2.rectangle(z, (2+i*4, 4), (4+i*4, 13), (255,)*3, -1)
    return z


def jpeg(im):
    return cv2.imdecode(cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 100])[1],
                        cv2.IMREAD_COLOR)


def sprite(ids):
    raw = np.vstack([np.hstack([cell(k) for k in ids[r*COLS:(r+1)*COLS]])
                     for r in range(ROWS)])
    return jpeg(raw)


def fixture():
    # 125 occupied cells; all 75 final padding cells visibly populated with
    # a misleading marker, so simply skipping blank tiles would not solve it.
    return (sprite(list(range(100))), sprite(list(range(100, 125)) + [126]*75),
            jpeg(cell(127)))


def metadata():
    return dict(id=IDENT, duration=125,
                storyboard=dict(w=W, h=H, rows=ROWS, cols=COLS, fps=1,
                                frags=[dict(url=URLS[0], dur=100), dict(url=URLS[1], dur=25)]))


def entry(title="Example Subject interview"):
    return dict(id=IDENT, title=title, rel=1, duration=125, channel="report",
                url=f"https://www.youtube.com/watch?v={IDENT}")


def expected_tile(images, index):
    fi, k = divmod(index, ROWS*COLS)
    r, c = divmod(k, COLS)
    return images[fi][r*H:(r+1)*H, c*W:(c+1)*W]


class PreviewEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.images = fixture()
        self.a, self.b, self.auto = self.images
        self.meta = metadata()

    def obtain(self, meta=None, budget=24, images=None):
        a,b,auto = images or self.images
        with mock.patch.object(editor, "_get_image",
                              side_effect=lambda u: a if u==URLS[0] else b if u==URLS[1] else auto) as fetch:
            result = editor.preview_frames(entry(), self.meta if meta is None else meta, budget)
        return result, [c.args[0] for c in fetch.call_args_list]

    def test_partial_populated_sprite_actual_pixels_and_estimates_respect_budget(self):
        result, calls = self.obtain()
        story = [(t,im) for t,im,k in result if k == pv.STORYBOARD]
        auto = [(t,im) for t,im,k in result if k == pv.AUTO]
        indices = [round(i*124/20) for i in range(21)]
        self.assertEqual(len(result), 22)  # 21 occupied samples + one distinct repeated auto
        self.assertEqual([t for t,_ in story], [i+.5 for i in indices])
        self.assertEqual((story[0][0],story[-1][0]), (.5,124.5))
        self.assertEqual(len(auto), 1)
        self.assertIsNone(auto[0][0])
        for (t,image),i in zip(story,indices):
            self.assertTrue(np.array_equal(image,expected_tile(self.images,i)))
        self.assertEqual(calls[:2],URLS)
        self.assertEqual(len(calls),5)
        self.assertFalse(any("hqdefault" in u for u in calls))
        for cap in (0,1,2,7,24,80):
            rows,_ = self.obtain(budget=cap)
            self.assertLessEqual(len(rows), min(cap,pv.MAX_TILES))

    def test_old_cache_valid_multi_fragment_inference_no_unproven_one_sprite_times(self):
        old=deepcopy(self.meta);del old["storyboard"]["fps"]
        rows,_=self.obtain(old)
        self.assertEqual([t for t,_,k in rows if k==pv.STORYBOARD][-1],124.5)
        # One old fragment has no frame count/spacing and may be padded.
        old["duration"]=25
        old["storyboard"]["frags"]=[dict(url=URLS[1],dur=25)]
        rows,calls=self.obtain(old)
        self.assertEqual(len(rows),1)
        self.assertTrue(all(t is None and k==pv.AUTO for t,_,k in rows))
        self.assertFalse(any(u in URLS for u in calls))

    def test_mismatch_and_malformed_timing_no_fabricated_storyboard(self):
        changes=[]
        x=deepcopy(self.meta);x["id"]="lmnopqrstuv";changes.append(x)
        x=deepcopy(self.meta);x["storyboard"]["rows"]=0;changes.append(x)
        x=deepcopy(self.meta);x["storyboard"]["frags"][1]["dur"]=24.5;changes.append(x)
        x=deepcopy(self.meta);x["storyboard"]["fps"]=.99;changes.append(x)
        x=deepcopy(self.meta);x["storyboard"]["frags"][1]["url"]=URLS[0];changes.append(x)
        x=deepcopy(self.meta);x["storyboard"]["frags"][1]["url"]=URLS[1].replace(IDENT,"lmnopqrstuv");changes.append(x)
        x=deepcopy(self.meta);x["storyboard"]["frags"][0]["url"]="http://i.ytimg.com/sb/"+IDENT+"/bad.jpg";changes.append(x)
        for meta in changes:
            with self.subTest(meta=meta):
                rows,calls=self.obtain(meta)
                self.assertEqual(len(rows),1)
                self.assertTrue(all(t is None and k==pv.AUTO for t,_,k in rows))
                self.assertFalse(any(u in URLS for u in calls))

    def test_actual_grid_dimension_mismatch_and_valid_short_last_sprite(self):
        rows,_=self.obtain(images=(self.a[:-1],self.b[:,:-1],self.auto))
        self.assertTrue(all(t is None and k==pv.AUTO for t,_,k in rows))
        # Last sprite may physically omit unused bottom rows; never divide
        # its height by original 10 rows and distort tile geometry.
        rows,_=self.obtain(images=(self.a,self.b[:3*H],self.auto))
        last=next(im for t,im,k in rows if t==124.5 and k==pv.STORYBOARD)
        self.assertTrue(np.array_equal(last,expected_tile(self.images,124)))

    def test_exact_pixel_duplicate_prefers_timed_and_custom_auto_is_not_identity(self):
        c=jpeg(cell(42));d=jpeg(cell(43))
        rows=[(None,c,pv.AUTO),(22.5,c.copy(),pv.STORYBOARD),
              (None,d,pv.AUTO),(None,d.copy(),pv.AUTO)]
        actual=pv.unique_frames(rows)
        self.assertEqual([(t,k) for t,_,k in actual],[(22.5,pv.STORYBOARD),(None,pv.AUTO)])
        actual=pv.unique_frames(rows,custom=d)
        self.assertEqual([(t,k) for t,_,k in actual],[(22.5,pv.STORYBOARD)])
        # Within-candidate only; a second candidate is not globally discarded.
        self.assertEqual(len(pv.unique_frames([(None,d,pv.AUTO)])),1)
        self.assertIsNone(pv.pixel_key(np.full((24,32,3),(0,255,0),np.uint8)))

    def test_yt_meta_retains_extractor_storyboard_fps_without_media(self):
        m=dict(id=IDENT,title="Fixture",duration=125,formats=[
          dict(format_id="sb0",format_note="storyboard",width=W,height=H,rows=ROWS,
               columns=COLS,fps=1,fragments=[dict(url=URLS[0],duration=100),
                                           dict(url=URLS[1],duration=25)])])
        with tempfile.TemporaryDirectory() as td, mock.patch.object(editor,"CACHE",Path(td)), \
             mock.patch.object(editor,"_ytdlp",return_value=["mock"]), \
             mock.patch.object(editor,"sh",return_value=mock.Mock(stdout=json.dumps(m).encode())), \
             mock.patch.dict(editor.YT_BLOCK,{"bot":False}):
            got=editor.yt_meta(entry())
        self.assertEqual(got["storyboard"]["fps"],1)
        self.assertEqual(got["storyboard"]["frags"],metadata()["storyboard"]["frags"])

    def screen(self, frames, *, matched=True, custom=None, relevant=True):
        title="Example Subject interview" if relevant else "Unrelated interview"
        meta=dict(id=IDENT,title=title,duration=125,channel="report",max_h=1080,
                  tags=["Example Subject"] if relevant else [])
        ref={"emb":np.array([1.,0.])}
        emb=np.array([1.,0.]) if matched else np.array([0.,1.])
        with mock.patch.object(editor,"yt_meta",return_value=meta), \
             mock.patch.object(editor,"channel_known",return_value=None), \
             mock.patch.object(editor,"preview_frames",return_value=frames), \
             mock.patch.object(editor,"face_embeds",return_value=[emb]) as faces, \
             mock.patch.object(editor,"_get_image",return_value=custom):
            row=editor.prescreen([entry(title)],"Example Subject",ref)[0]
        return row,faces.call_count

    def test_repeated_auto_and_custom_cannot_inflate_timed_or_multiple_match(self):
        a,b=jpeg(cell(1)),jpeg(cell(2))
        frames=[(31.25,a,pv.AUTO),(62.5,a.copy(),pv.AUTO),(93.75,b,pv.AUTO)]
        row,calls=self.screen(frames)
        self.assertEqual(calls,2)
        self.assertEqual(row["preview_match_t"],[])
        self.assertEqual(row["preview_identity"]["untimed_matches"],2)
        self.assertEqual(row["preview_identity"]["storyboard_matches"],0)
        self.assertEqual(row["R"],.70)  # metadata .45 + at most single untimed advisory .25
        row,calls=self.screen([(None,a,pv.AUTO),(None,a.copy(),pv.AUTO)],custom=a)
        self.assertEqual(calls,0)
        self.assertEqual(row["preview_match_t"],[])
        self.assertEqual(row["R"],.45)
        self.assertEqual(row["cls"],"probably relevant")

    def test_distinct_occupied_storyboard_matches_keep_advisory_section_hints(self):
        a,b=jpeg(cell(1)),jpeg(cell(2))
        row,calls=self.screen([(10.5,a,pv.STORYBOARD),(70.5,b,pv.STORYBOARD),
                               (None,a.copy(),pv.AUTO)])
        self.assertEqual(calls,2)
        self.assertEqual(row["preview_match_t"],[10.5,70.5])
        self.assertEqual(row["preview_identity"]["storyboard_matches"],2)
        self.assertEqual(row["R"],.90)
        self.assertIn("estimated",row["preview_identity"]["timing"])

    def test_sparse_other_faces_not_veto_and_truly_irrelevant_stays_irrelevant(self):
        frames=[(20.5,jpeg(cell(3)),pv.STORYBOARD),(80.5,jpeg(cell(4)),pv.STORYBOARD)]
        relevant,calls=self.screen(frames,matched=False)
        self.assertEqual(calls,2)
        self.assertEqual(relevant["preview_match_t"],[])
        self.assertEqual(relevant["preview_identity"]["other_face_images"],2)
        self.assertEqual((relevant["R"],relevant["cls"]),(.45,"probably relevant"))
        self.assertIn("not exhaustive"," ".join(relevant["why"]))
        unrelated,_=self.screen(frames,matched=False,relevant=False)
        self.assertEqual((unrelated["R"],unrelated["cls"]),(0.,"irrelevant"))


if __name__=="__main__":
    unittest.main()
