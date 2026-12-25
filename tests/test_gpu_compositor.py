"""Visual-only controls; optional real EGL/GLSL execution is explicit."""
import os
import unittest
from unittest.mock import patch

import numpy as np

from studio.gpu_compositor import Layer,LayerCompositor,CompositorUnavailable,cpu_composite,opaque_layer
from evaluation.gpu_compositor_probe import run


class CompositorTests(unittest.TestCase):
    def test_default_off_missing_dependency_never_installs(self):
        with patch.dict('sys.modules',{'moderngl':None}):
            with self.assertRaisesRegex(CompositorUnavailable,'disabled'):
                LayerCompositor()
            with self.assertRaisesRegex(CompositorUnavailable,'unavailable'):
                LayerCompositor(enabled=True)

    def test_reject_invalid_layer_data_and_transforms(self):
        bg=np.zeros((7,9,3),np.uint8)
        rgba=np.zeros((5,6,4),np.uint8)
        layer=Layer(rgba,np.eye(3))
        for bad in ([],[layer]*4,[Layer(rgba,np.zeros((3,3)))],
                    [Layer(rgba,np.full((3,3),np.nan))],[Layer(rgba,np.eye(2))],
                    [Layer(rgba,np.eye(3),float('inf'))],[Layer(rgba,np.eye(3),-1)],
                    [Layer(rgba,np.eye(3),True)],[Layer(rgba,np.eye(3),'invalid')],
                    [Layer(rgba.astype(np.float32),np.eye(3))]):
            with self.subTest(case=type(bad)),self.assertRaises(ValueError):
                cpu_composite(bg,bad)
        with self.assertRaises(ValueError):
            cpu_composite(np.zeros((1,4097,3),np.uint8),[layer])

    def test_hidden_rgb_is_not_visible_and_alpha_applied_once(self):
        bg=np.full((2,4,3),(10,20,30),np.uint8)
        rgba=np.array([[[250,200,100,255],[0,255,255,0]]],np.uint8)
        transform=np.eye(3)
        transform[0,2]=.5
        result=cpu_composite(bg,[Layer(rgba,transform,.6)])
        # Half of opaque source with 60% layer opacity => 30% coverage.
        np.testing.assert_array_equal(result[0,0],[82,74,51])
        np.testing.assert_array_equal(result[0,1],[82,74,51])
        np.testing.assert_array_equal(result[0,2],bg[0,2])
        np.testing.assert_array_equal(bg[0,0],[10,20,30])
        np.testing.assert_array_equal(rgba[0,1],[0,255,255,0])

    def test_paired_cpu_shape_color_and_motion_controls(self):
        rows=run()
        for name in ('portrait','square','landscape'):
            row=rows[name]
            self.assertGreater(row['edge_pixels'],100)
            self.assertGreater(row['legacy_edge']['mae'],20.)
            self.assertEqual(row['cpu_edge']['max'],0)
            self.assertLessEqual(row['minimal_cpu_edge']['max'],2)
            self.assertLessEqual(row['cpu_mask']['max'],5)
            self.assertLess(row['cpu_mask']['mae'],.03)
        eye=rows['eye_strip']
        self.assertGreater(eye['edge_pixels'],1000)
        self.assertGreater(eye['legacy']['mae'],10)
        self.assertLess(eye['minimal_cpu']['mae'],1.)
        self.assertLessEqual(eye['minimal_cpu']['max'],4)
        self.assertLess(eye['cpu']['mae'],.4)
        self.assertLess(rows['motion']['cpu']['max_center_error_px'],.035)
        self.assertLess(rows['motion']['cpu']['max_step_error_px'],.03)

    @unittest.skipUnless(os.environ.get('EDITOR_TEST_MODERNGL')=='1','Optional GL test not requested')
    def test_real_gl_context_against_independent_reference(self):
        with LayerCompositor(enabled=True,backend=os.environ.get('EDITOR_TEST_GL_BACKEND') or None) as c:
            rows=run(c)
            for name,w,h in (('portrait',192,320),('square',240,240),('landscape',320,192)):
                row=rows[name]
                self.assertEqual(row['shape'],[h,w,3])
                self.assertEqual(row['gl_edge']['max'],0)
                self.assertLessEqual(row['gl_mask']['max'],2)
                self.assertEqual(row['gl_mask']['over_2'],0)
                self.assertLess(row['gl_mask']['mae'],.01)
            self.assertLessEqual(rows['eye_strip']['gl']['max'],2)
            self.assertLess(rows['motion']['gl']['max_center_error_px'],.02)
            self.assertLess(rows['motion']['gl']['max_step_error_px'],.02)
            self.assertGreaterEqual(c.backend['version_code'],330)
        with self.assertRaises(CompositorUnavailable):
            c.render(np.zeros((2,2,3),np.uint8),[opaque_layer(np.zeros((2,2,3),np.uint8),np.eye(3))])
