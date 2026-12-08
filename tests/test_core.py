"""核心逻辑的单元测试（不依赖 PDF 与 Qt）。

运行： python -m unittest discover -s tests -v
"""
from __future__ import annotations

import math
import os
import shutil
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from reclarify.imaging import (  # noqa: E402
    analysis_image, apply_levels, auto_levels, build_lut, histogram_luma, jpeg_bytes, luma,
)
from reclarify.model import (  # noqa: E402
    LevelsParams, Project, load_project, project_path_for, save_project,
)


class TestLut(unittest.TestCase):
    def test_identity(self):
        lut = build_lut(LevelsParams())
        self.assertTrue(np.array_equal(lut, np.arange(256, dtype=np.uint8)))

    def test_black_point_clips(self):
        lut = build_lut(LevelsParams(black=50))
        self.assertEqual(int(lut[0]), 0)
        self.assertEqual(int(lut[50]), 0)
        self.assertGreater(int(lut[51]), 0)
        self.assertEqual(int(lut[255]), 255)

    def test_white_point_clips(self):
        lut = build_lut(LevelsParams(white=200))
        self.assertEqual(int(lut[200]), 255)
        self.assertEqual(int(lut[255]), 255)
        self.assertLess(int(lut[199]), 255)

    def test_gamma_brightens(self):
        lut = build_lut(LevelsParams(gamma=2.0))
        self.assertGreater(int(lut[128]), 128)
        lut_dark = build_lut(LevelsParams(gamma=0.5))
        self.assertLess(int(lut_dark[128]), 128)

    def test_gamma_extremes_stay_monotonic(self):
        for g in (0.01, 9.99):
            lut = build_lut(LevelsParams(gamma=g))
            self.assertEqual(lut[0], 0)
            self.assertEqual(lut[255], 255)
            self.assertTrue(all(lut[i] <= lut[i + 1] for i in range(255)))


class TestApplyLevels(unittest.TestCase):
    def test_default_is_passthrough(self):
        rgb = np.random.randint(0, 256, (17, 13, 3), dtype=np.uint8)
        out = apply_levels(rgb, LevelsParams())
        self.assertTrue(np.array_equal(out, rgb))

    def test_black_point_makes_dark_pixels_black(self):
        rgb = np.full((4, 4, 3), 40, dtype=np.uint8)
        out = apply_levels(rgb, LevelsParams(black=50))
        self.assertTrue(np.all(out == 0))

    def test_white_point_makes_bright_pixels_white(self):
        rgb = np.full((4, 4, 3), 210, dtype=np.uint8)
        out = apply_levels(rgb, LevelsParams(white=200))
        self.assertTrue(np.all(out == 255))

    def test_hue_is_preserved(self):
        rgb = np.full((1, 1, 3), (100, 150, 200), dtype=np.uint8)
        out = apply_levels(rgb, LevelsParams(black=10, white=240, gamma=1.5))[0, 0]
        base = rgb[0, 0].astype(float)
        got = out.astype(float)
        ratios_in = base / base.sum()
        ratios_out = got / got.sum()
        self.assertLess(float(np.abs(ratios_in - ratios_out).max()), 0.01)

    def test_tiling_matches_single_pass(self):
        rgb = np.random.randint(0, 256, (37, 11, 3), dtype=np.uint8)
        p = LevelsParams(black=20, white=230, gamma=0.8)
        self.assertTrue(np.array_equal(apply_levels(rgb, p, strip=8), apply_levels(rgb, p)))


class TestHistogramAndAuto(unittest.TestCase):
    def test_histogram_sums_to_pixel_count(self):
        rgb = np.random.randint(0, 256, (20, 30, 3), dtype=np.uint8)
        self.assertEqual(int(histogram_luma(rgb).sum()), 20 * 30)

    def test_auto_levels_on_gradient(self):
        ramp = np.linspace(0, 255, 256, dtype=np.uint8)
        rgb = np.repeat(ramp[None, :, None], 50, axis=0)
        rgb = np.repeat(rgb, 3, axis=2)
        p = auto_levels(rgb)
        self.assertLessEqual(p.black, 2)
        self.assertGreaterEqual(p.white, 253)

    def test_auto_levels_trims_tails(self):
        # 像素值集中在 60..200，两端各留一点极值
        values = np.concatenate([
            np.full(2000, 60, dtype=np.uint8),
            np.arange(60, 200, dtype=np.uint8),
            np.full(2000, 200, dtype=np.uint8),
        ])
        rgb = np.repeat(values[None, :, None], 3, axis=2)
        p = auto_levels(rgb)
        self.assertGreaterEqual(p.black, 55)
        self.assertLessEqual(p.white, 205)
        self.assertGreaterEqual(p.white - p.black, 8)

    def test_auto_keeps_gamma(self):
        rgb = np.random.randint(0, 256, (10, 10, 3), dtype=np.uint8)
        self.assertAlmostEqual(auto_levels(rgb, gamma=1.7).gamma, 1.7, places=3)


class TestAnalysisAndEncode(unittest.TestCase):
    def test_analysis_long_side(self):
        rgb = np.zeros((3000, 2000, 3), dtype=np.uint8)
        out = analysis_image(rgb, long_side=500)
        self.assertEqual(max(out.shape[:2]), 500)
        self.assertEqual(out.shape[2], 3)

    def test_analysis_keeps_small_images(self):
        rgb = np.zeros((100, 80, 3), dtype=np.uint8)
        self.assertEqual(analysis_image(rgb, long_side=500).shape, rgb.shape)

    def test_jpeg_header(self):
        data = jpeg_bytes(np.zeros((16, 16, 3), dtype=np.uint8))
        self.assertTrue(data.startswith(b"\xff\xd8"))
        self.assertTrue(data.endswith(b"\xff\xd9"))


class TestParams(unittest.TestCase):
    def test_black_cannot_reach_white(self):
        p = LevelsParams().with_white(200).with_black(999)
        self.assertAlmostEqual(p.black, 192.0, places=3)
        self.assertEqual(p.white, 200.0)

    def test_white_cannot_reach_black(self):
        p = LevelsParams().with_black(100).with_white(5)
        self.assertAlmostEqual(p.white, 108.0, places=3)

    def test_gamma_clamped(self):
        self.assertAlmostEqual(LevelsParams().with_gamma(99).gamma, 9.99)
        self.assertAlmostEqual(LevelsParams().with_gamma(0).gamma, 0.01)
        self.assertAlmostEqual(LevelsParams().with_gamma(9.99).gamma, 9.99)
        self.assertAlmostEqual(LevelsParams().with_gamma(0.01).gamma, 0.01)

    def test_gamma_mapping_roundtrip(self):
        # 与 Photoshop 一致：position = 0.5 ** gamma
        def pos(g):
            return 0.5 ** g

        def back(p):
            return math.log(max(p, 1e-6)) / math.log(0.5)

        for g in (0.01, 0.25, 1.0, 2.0, 9.99):
            self.assertAlmostEqual(back(pos(g)), g, places=6)
        self.assertLess(pos(2.0), 0.5)      # γ 越大越靠左（左 = 提亮）
        self.assertGreater(pos(0.5), 0.5)

    def test_coerce_repairs_bad_values(self):
        p = LevelsParams.coerce(300, 20, 1.0)
        self.assertGreaterEqual(p.white - p.black, 8)
        self.assertLessEqual(p.black, 254)
        self.assertGreaterEqual(p.white, 1)


class TestProject(unittest.TestCase):
    def test_override_lifecycle(self):
        pr = Project("x.pdf", page_count=3)
        custom = LevelsParams(black=10)
        pr.set_params(1, custom)
        self.assertTrue(pr.is_overridden(1))
        self.assertEqual(pr.params_for(1), custom)

        # 改回与全局一致 → 覆盖自动消失
        pr.set_params(1, pr.global_params)
        self.assertFalse(pr.is_overridden(1))

    def test_apply_to_all_clears_overrides(self):
        pr = Project("x.pdf", page_count=3)
        pr.set_params(0, LevelsParams(black=5))
        pr.set_params(1, LevelsParams(black=6))
        new = LevelsParams(black=20, white=200, gamma=1.2)
        pr.apply_to_all(new)
        self.assertEqual(pr.overrides, {})
        self.assertEqual(pr.global_params, new)

    def test_roundtrip_in_temp_home(self):
        old_home = os.environ.get("RECLARIFY_HOME")
        tmp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_tmp_roundtrip")
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp, exist_ok=True)
        os.environ["RECLARIFY_HOME"] = tmp
        try:
            src = os.path.join(tmp, "src.pdf")
            with open(src, "wb") as fp:
                fp.write(b"%PDF-1.4 fake")
            st = os.stat(src)
            pr = Project(src, st.st_size, st.st_mtime, page_count=2)
            pr.set_params(1, LevelsParams(black=12, white=230, gamma=1.1))
            save_project(pr)

            loaded = load_project(src)
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded.params_for(1), pr.params_for(1))
            self.assertTrue(loaded.source_matches())

            # 源文件变了就不能复用
            with open(src, "ab") as fp:
                fp.write(b"more")
            self.assertIsNone(load_project(src))
            self.assertTrue(os.path.exists(project_path_for(src)))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
            if old_home is None:
                os.environ.pop("RECLARIFY_HOME", None)
            else:
                os.environ["RECLARIFY_HOME"] = old_home


if __name__ == "__main__":
    unittest.main(verbosity=2)
