"""渲染器回归测试：旧样张逐像素不变，clip 的语义与边界情况。

运行：uv run --with numpy --with pillow python -m unittest discover -s tests
"""
import importlib.util
import io
import json
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("sketch", ROOT / "scripts" / "sketch.py")
sketch = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sketch)

BOX = [[300, 300], [700, 300], [700, 700], [300, 700]]
FULL = [[0, 0], [1000, 0], [1000, 1000], [0, 1000]]
SOLID = dict(soft=0, tone=1, grain=0, density=1, smooth=False)  # 完全盖住、不带颗粒


def canvas(*strokes, width=400):
    cv = sketch.Canvas({"aspect": 1, "seed": 1}, width)
    for st in strokes:
        cv.add(st, {})
    return cv


def mask(id_="m", pts=BOX, **kw):
    return dict(tool="mass", id=id_, pts=pts, soft=0, tone=0, smooth=False, **kw)


def depth(cv):
    return 1 - cv.T


class SamplesUnchanged(unittest.TestCase):
    """兼容约定：examples/ 四份笔画与测试板出图必须与 samples/ 逐像素一致。"""

    def check(self, doc, sample):
        buf = io.BytesIO()
        sketch.render(doc, 1200).save(buf, "JPEG")  # 与命令行 -o *.jpg 相同的默认编码
        got = np.asarray(Image.open(buf), np.int16)
        want = np.asarray(Image.open(ROOT / "samples" / sample), np.int16)
        self.assertEqual(got.shape, want.shape)
        self.assertEqual(int(np.abs(got - want).max()), 0)

    def test_examples(self):
        for name in ("cat", "hare", "heron", "sparrow"):
            with self.subTest(name):
                self.check(json.loads((ROOT / "examples" / f"{name}.json").read_text()), f"{name}.jpg")

    def test_board(self):
        self.check(sketch.board(), "stroke-board.jpg")


class Clip(unittest.TestCase):
    def test_every_tool_stays_inside(self):
        wide = {"pts": [[0, 500], [1000, 500]]}
        strokes = {
            "charcoal": dict(wide, w=300), "line": dict(wide, w=40), "smudge": dict(wide, w=300, tone=0.8),
            "erase": dict(wide, w=300), "mass": dict(pts=FULL, soft=2, tone=0.8),
            "shadow": dict(center=[500, 500], rx=500, ry=150, tone=0.8), "dot": dict(at=[310, 500], w=200),
        }
        for tool, st in strokes.items():
            with self.subTest(tool):
                pre = [dict(tool="mass", pts=FULL, to=0.3, **SOLID)] if tool == "erase" else []
                cv = canvas(*pre, mask(), dict(st, tool=tool, clip="m"))
                ref = canvas(*pre)
                diff = np.abs(cv.T - ref.T)
                self.assertEqual(float(diff[:, :118].max()), 0.0)   # 框左外
                self.assertEqual(float(diff[:, 282:].max()), 0.0)   # 框右外
                self.assertGreater(float(diff[130:270, 130:270].max()), 0.0)

    def test_invisible_mask_leaves_canvas(self):
        self.assertEqual(float(canvas(mask()).T.min()), 1.0)

    def test_mask_ignores_its_pressure(self):
        cv = canvas(mask(pressure=[1, 0]), dict(tool="mass", pts=FULL, clip="m", **SOLID))
        self.assertAlmostEqual(float(depth(cv)[260:275, 150:250].mean()), 1.0, places=3)

    def test_mask_off_canvas_draws_nothing(self):
        off = [[2000, 2000], [2100, 2000], [2100, 2100]]
        cv = canvas(mask(pts=off), dict(tool="charcoal", pts=[[0, 500], [1000, 500]], clip="m"))
        self.assertEqual(float(cv.T.min()), 1.0)

    def test_same_id_uses_previous_mask(self):
        left = [[0, 0], [500, 0], [500, 1000], [0, 1000]]
        band = [[0, 400], [1000, 400], [1000, 600], [0, 600]]
        cv = canvas(mask("a", left), dict(tool="mass", id="a", clip="a", pts=band, **SOLID))
        d = depth(cv)
        self.assertAlmostEqual(float(d[180:220, 20:190].mean()), 1.0, places=3)
        self.assertEqual(float(d[180:220, 210:380].max()), 0.0)

    def test_non_string_id_still_renders(self):
        sketch.render({"strokes": [{"tool": "mass", "id": ["a"], "pts": BOX}]}, 200)

    def test_bad_reference_raises(self):
        cases = {
            "未定义": [dict(tool="charcoal", pts=[[0, 0], [100, 100]], clip="zz")],
            "非字符串": [dict(tool="charcoal", pts=[[0, 0], [100, 100]], clip=["m"])],
            "不是 mass": [dict(tool="shadow", id="s", center=[500, 500], rx=100, ry=50),
                          dict(tool="charcoal", pts=[[0, 0], [100, 100]], clip="s")],
            "蒙版被 skip": [dict(mask(), skip=True), dict(tool="charcoal", pts=[[0, 0], [100, 100]], clip="m")],
        }
        for name, strokes in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                sketch.render({"strokes": strokes}, 200)


if __name__ == "__main__":
    unittest.main()
