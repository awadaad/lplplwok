"""Model evidence contact grids must preserve actual subject geometry."""
import base64
import unittest

import cv2
import numpy as np

import editor_ai as editor


def frame(h, w):
    im = np.full((h, w, 3), 72, np.uint8)
    cv2.circle(im, (w // 2, h // 2), min(h, w) // 4, (255, 255, 255), -1)
    # Colored edge evidence outside square center, to catch a crop masquerading as fit.
    cv2.rectangle(im, (2, 2), (min(w-2, 11), min(h-2, 11)), (0, 0, 245), -1)
    cv2.rectangle(im, (w-12, h-12), (w-3, h-3), (0, 245, 0), -1)
    return im


def decode(s):
    return cv2.imdecode(np.frombuffer(base64.b64decode(s), np.uint8), cv2.IMREAD_COLOR)


def legacy(frames, labels=None, cols=3, tw=320, annotate=True):
    """Frozen exact pre-fix grid processing, not a second production path."""
    h0, w0 = frames[0].shape[:2]
    th = editor.even(tw * h0 / w0)
    rows = (len(frames) + cols - 1) // cols
    img = np.zeros((rows * th, cols * tw, 3), np.uint8)
    for k, f in enumerate(frames):
        t = cv2.resize(f, (tw, th), interpolation=cv2.INTER_AREA)
        lab = str(labels[k]) if labels else str(k + 1)
        if annotate:
            cv2.rectangle(t, (0, 0), (18 + 14 * len(lab), 30), (0, 0, 0), -1)
            cv2.putText(t, lab, (6, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 2)
        r, c = divmod(k, cols)
        img[r * th:(r + 1) * th, c * tw:(c + 1) * tw] = t
    return base64.b64encode(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()).decode()


def circle_aspect(tile):
    y, x = np.where(np.min(tile, axis=2) > 220)
    return (int(x.max()-x.min()+1) / int(y.max()-y.min()+1))


def visible_edges(tile):
    b, g, r = (tile[:, :, i].astype(np.int16) for i in range(3))
    return (int(np.sum((r>150) & (r-g>70) & (r-b>70))),
            int(np.sum((g>150) & (g-r>70) & (g-b>70))))


class GridAspectTests(unittest.TestCase):
    def test_decoded_three_aspects_all_first_tile_orders_canvas_and_marker(self):
        for dims in (((90,160),(160,90),(120,120)),
                     ((160,90),(90,160),(120,120)),
                     ((120,120),(160,90),(90,160))):
            with self.subTest(dims=dims):
                frames = [frame(*d) for d in dims]
                old = decode(legacy(frames, annotate=False))
                new = decode(editor.grid_jpeg(frames, annotate=False))
                self.assertEqual(new.shape, old.shape)
                before, after = [], []
                for i in range(3):
                    a, b = old[:, i*320:(i+1)*320], new[:, i*320:(i+1)*320]
                    before.append(circle_aspect(a))
                    after.append(circle_aspect(b))
                    self.assertGreater(min(visible_edges(b)), 12)
                self.assertGreater(max(abs(v-1) for v in before), .40)
                self.assertLess(max(abs(v-1) for v in after), .035)
                # First-tile interior preserves exact decoded pixels; JPEG
                # chroma upsampling may bleed only across the adjoining edge.
                self.assertEqual(np.abs(old[:,:312].astype(int)-new[:,:312].astype(int)).max(), 0)
                self.assertLessEqual(np.abs(old[:,:320].astype(int)-new[:,:320].astype(int)).max(), 8)

    def test_same_aspect_exact_jpeg_bytes_with_labels_and_partial_last_row(self):
        for dims in (((90,160),(180,320),(45,80)),
                     ((160,90),(320,180),(80,45)), ((120,120),(240,240),(60,60))):
            frames = [frame(*d) for d in dims]
            for annotate in True, False:
                args = dict(labels=["A7", "C19", "B4"], cols=2, tw=220, annotate=annotate)
                self.assertEqual(editor.grid_jpeg(frames, **args), legacy(frames, **args))

    def test_mixed_labels_and_empty_trailing_cell_preserve_order(self):
        frames = [frame(90,160), frame(160,90), frame(120,120)]
        labels = ["A7", "C19", "B4"]
        old = decode(legacy(frames, labels=labels, cols=2))
        new = decode(editor.grid_jpeg(frames, labels=labels, cols=2))
        self.assertEqual(old.shape, new.shape)
        th = new.shape[0]//2
        for i in range(3):
            y, x = (i//2)*th, (i%2)*320
            a, b = old[y:y+30,x:x+75], new[y:y+30,x:x+75]
            # Annotation stays in its original top-left cell area.
            aa = np.min(a,axis=2)>220
            bb = np.min(b,axis=2)>220
            self.assertGreater(int(bb.sum()), 30)
            self.assertGreater(np.logical_and(aa,bb).sum()/np.logical_or(aa,bb).sum(), .97)
        self.assertLessEqual(int(new[th+16:,336:].max()), 2)


if __name__ == "__main__":
    unittest.main()
