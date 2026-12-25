"""Visual-only paired ground-truth and tiled seam controls."""
import unittest
import cv2
import numpy as np
from evaluation import upscale as u


class UpscaleProbeTests(unittest.TestCase):
    def setUp(self):
        self.original,self.rect=u.fixture()

    def test_exact_match_vs_wrong_dimensions(self):
        m=u.fidelity(self.original,self.original)
        self.assertTrue(m["exact_match"])
        self.assertEqual(m["mae"],0.)
        self.assertIsNone(m["psnr_db"])
        self.assertAlmostEqual(m["luma_ssim"],1.)
        with self.assertRaises(ValueError):
            u.fidelity(self.original,self.original[:,1:])
        for bad in (self.original.astype(float),self.original[...,0],np.zeros((20,20,4),np.uint8)):
            with self.assertRaises(ValueError):
                u.image(bad)

    def test_local_distortion_cannot_disappear_in_global_score(self):
        # Only the small text area is modified: all other original pixels stay
        # exact. This certifies the ROI statistic, not semantic OCR.
        altered=self.original.copy()
        cv2.putText(altered,"WRONG",(27,102),cv2.FONT_HERSHEY_SIMPLEX,1.3,(60,60,60),3)
        score=u.compare(self.original,altered,self.rect)
        self.assertGreater(score["regions"]["text"]["mae"],score["overall"]["mae"]*2)
        self.assertEqual(score["regions"]["face_proxy"]["mae"],0.)
        shifted=self.original.copy()
        x0,y0,x1,y1=self.rect["face_proxy"]
        shifted[y0:y1,x0:x1]=np.roll(shifted[y0:y1,x0:x1],4,axis=1)
        self.assertGreater(u.compare(self.original,shifted,self.rect)["regions"]["face_proxy"]["mae"],2.)
        for box in ((-1,0,20,30),(1,1,1,20),(0,0,513,50),(0.,0,20,20)):
            with self.assertRaises(ValueError):
                u.regions(self.original,shifted,{"invalid":box})

    def test_flat_reference_does_not_reward_invented_edges(self):
        flat=np.full((64,64,3),140,np.uint8)
        m=u.fidelity(flat,flat)
        self.assertIsNone(m["edge_f1"])
        fake=flat.copy()
        cv2.rectangle(fake,(12,12),(39,39),(245,245,245),2)
        m=u.fidelity(flat,fake)
        self.assertEqual(m["edge_f1"],0.)
        self.assertEqual(m["edge_precision"],0.)
        self.assertIsNone(m["edge_recall"])
        self.assertGreater(m["mae"],0.)

    def test_tile_overlap_removes_artificial_filter_seams(self):
        for scale in (2,4):
            lr=u.degrade(self.original,scale,"blur_jpeg")
            full=u.baseline(lr,scale,"lanczos4")
            raw=u.tiled_baseline(lr,scale,"lanczos4",32,0)
            padded=u.tiled_baseline(lr,scale,"lanczos4",32,4)
            no=u.tiled_seams(full,raw,32,scale)
            yes=u.tiled_seams(full,padded,32,scale)
            self.assertGreater(no["seam_band_mae"],.1)
            self.assertLess(yes["seam_band_mae"],.02)
            self.assertEqual(yes["max_absolute_difference"],0)

    def test_seam_metric_uses_same_filter_and_does_not_count_scene_edges(self):
        m=u.tiled_seams(self.original,self.original,32,4)
        self.assertEqual(m["seam_band_mae"],0.)
        damaged=self.original.copy()
        damaged[:,127:130]=0
        m2=u.tiled_seams(self.original,damaged,32,4)
        self.assertGreater(m2["seam_band_mae"],1.)
        self.assertEqual(m2["nonseam_mae"],0.)
        expected=u.tiled_seams(self.original,self.original,256,4)
        self.assertIsNone(expected["seam_band_mae"])

    def test_degradation_reuses_same_inputs_and_rejects_bad_scale(self):
        for scale in (2,4):
            for mode in ("area","blur_jpeg"):
                a=u.degrade(self.original,scale,mode)
                self.assertEqual(a.shape,(384//scale,512//scale,3))
                np.testing.assert_array_equal(a,u.degrade(self.original,scale,mode))
                for method in u.METHODS:
                    candidate=u.baseline(a,scale,method)
                    self.assertEqual(candidate.shape,self.original.shape)
                    self.assertFalse(u.fidelity(self.original,candidate)["exact_match"])
        for scale in (0,-1,3,2.,True):
            with self.assertRaises(ValueError):
                u.degrade(self.original,scale,"area")


if __name__=="__main__":
    unittest.main()
