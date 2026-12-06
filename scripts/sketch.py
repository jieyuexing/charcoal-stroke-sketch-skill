#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = ["numpy>=1.24", "pillow>=10"]
# ///
"""炭笔笔触渲染器：把笔画 JSON 渲成浅灰纸上的颗粒炭笔素描。

坐标系：画布宽固定为 1000 个设计单位，高 = 1000 / 宽高比；原点在左上角。
用法：
    python sketch.py render drawing.json -o out.png [--width 1200] [--upto N] [--debug] [--ref ref.png]
    python sketch.py board -o board.png      # 笔触测试板
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

DESIGN_W = 1000.0
PAPERS = {"cool": (216, 217, 211), "warm": (223, 220, 213)}
INK = (20, 20, 22)

# 各笔种默认参数。w 单位是设计单位（直径）。
TOOL_DEFAULTS = {
    # 宽颗粒侧锋：主力笔
    "charcoal": dict(w=28, tone=0.6, grain=1.0, density=0.92, soft=0.45, dry=0.15, taper=[0.15, 0.25], jitter=0.6),
    # 收尖深线：轮廓、爪、眼、喙
    "line": dict(w=6, tone=0.9, grain=0.35, density=0.97, soft=0.45, dry=0.0, taper=[0.3, 0.45], jitter=0.4),
    # 平滑灰抹：颗粒下面的柔和深色
    "smudge": dict(w=30, tone=0.35, grain=0.0, density=1.0, soft=0.9, dry=0.0, taper=[0.2, 0.3], jitter=0.0, blur=0.35),
    # 多边形整块铺色：体积底色
    "mass": dict(tone=0.3, grain=1.0, density=0.85, soft=6, dry=0.0, jitter=0.0),
    # 椭圆地面阴影
    "shadow": dict(tone=0.38, grain=1.0, density=0.75, soft=0.45),
    # 橡皮提亮：把已有颜色擦掉一部分
    "erase": dict(w=20, tone=0.7, grain=0.6, density=0.9, soft=0.5, dry=0.0, taper=[0.1, 0.1], jitter=0.0),
    # 点：眼珠、高光点
    "dot": dict(w=8, tone=0.95, grain=0.0, density=1.0, soft=0.25),
}


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def catmull_rom(pts: np.ndarray, closed: bool = False, n: int = 12) -> np.ndarray:
    if len(pts) < 3:
        return pts
    p = np.vstack([pts[-1:], pts, pts[:2]]) if closed else np.vstack([pts[:1], pts, pts[-1:]])
    out = []
    segs = len(pts) if closed else len(pts) - 1
    t = np.linspace(0, 1, n, endpoint=False)[:, None]
    for i in range(segs):
        p0, p1, p2, p3 = p[i], p[i + 1], p[i + 2], p[i + 3]
        out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t ** 2
                          + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(p[-2:-1] if not closed else p[1:2])
    return np.vstack(out)


def resample(pts: np.ndarray, spacing: float):
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    total = s[-1]
    if total < 1e-6:
        return pts[:1], np.zeros(1), 0.0
    n = max(2, int(total / spacing) + 1)
    ss = np.linspace(0, total, n)
    x = np.interp(ss, s, pts[:, 0])
    y = np.interp(ss, s, pts[:, 1])
    return np.stack([x, y], 1), ss / total, total


def smooth_noise_1d(rng, n, cycles):
    k = rng.normal(size=int(cycles) + 3)
    xs = np.linspace(0, cycles, n)
    v = np.interp(xs, np.arange(len(k)), k)
    return (v - v.min()) / (np.ptp(v) + 1e-6)


class Canvas:
    def __init__(self, cfg: dict, width_px: int):
        aspect = cfg.get("aspect", 0.8)  # 宽/高，默认 4:5 竖幅
        self.W = int(width_px)
        self.H = int(round(width_px / aspect))
        self.s = self.W / DESIGN_W
        self.rng = np.random.default_rng(cfg.get("seed", 7))
        paper = cfg.get("paper", "cool")
        self.paper = np.array(PAPERS.get(paper, paper) if isinstance(paper, str) else paper, np.float32)
        self.ink = np.array(cfg.get("ink", INK), np.float32)
        self.grain_px = cfg.get("grain_size", 0.85) * max(1.0, self.s)
        self.T = np.ones((self.H, self.W), np.float32)  # 透光率，1 = 纸白
        self.bank = [self._grain_field() for _ in range(6)]
        self.masks = {}  # 带 id 的 mass 形状场，供后面的笔 clip

    def _grain_field(self):
        n = self.rng.random((self.H, self.W)).astype(np.float32)
        im = Image.fromarray((n * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(self.grain_px))
        a = np.asarray(im, np.float32)
        # 按秩归一化成均匀分布，阈值才有可预测的覆盖率
        flat = a.ravel()
        ranks = np.empty(flat.size, np.float32)
        ranks[np.argsort(flat, kind="stable")] = np.linspace(0, 1, flat.size, dtype=np.float32)
        return ranks.reshape(a.shape)

    def grain(self, y0, y1, x0, x1):
        g = self.bank[self.rng.integers(len(self.bank))]
        dy, dx = self.rng.integers(0, self.H), self.rng.integers(0, self.W)
        g = np.roll(g, (dy, dx), (0, 1))
        return g[y0:y1, x0:x1]

    # ---------- 覆盖场 ----------
    def path_field(self, st: dict):
        pts = np.asarray(st["pts"], np.float32) * self.s
        nin = len(pts)
        w_in = np.atleast_1d(np.asarray(st["w"], np.float32)) * self.s
        if len(pts) == 1:
            pts = np.vstack([pts, pts + 0.01])
        jit = st.get("jitter", 0) * self.s
        curve = catmull_rom(pts) if st.get("smooth", True) else pts  # smooth:false 保留折角
        R_max = float(w_in.max()) / 2
        P, t, length = resample(curve, max(0.6, 0.12 * R_max))
        if jit > 0 and length > 0:
            d = np.gradient(P, axis=0)
            nrm = np.stack([-d[:, 1], d[:, 0]], 1) / (np.linalg.norm(d, axis=1, keepdims=True) + 1e-6)
            P = P + nrm * (smooth_noise_1d(self.rng, len(P), max(2, length / (60 * self.s)))[:, None] - 0.5) * 2 * jit
        # 宽度沿笔画插值
        W = np.interp(t, np.linspace(0, 1, len(w_in)), w_in) if len(w_in) > 1 else np.full(len(t), w_in[0])
        # 压力：起笔、收笔渐变，可叠加自定义压力曲线
        a, b = st.get("taper", [0.15, 0.25])
        press = np.ones_like(t)
        if a > 0:
            press *= smoothstep(0, a, t) * 0.75 + 0.25
        if b > 0:
            press *= smoothstep(1, 1 - b, t) * 0.8 + 0.2
        if "pressure" in st:
            pr = np.asarray(st["pressure"], np.float32)
            press *= np.interp(t, np.linspace(0, 1, len(pr)), pr)
        # 手的力度起伏
        press *= 0.85 + 0.3 * smooth_noise_1d(self.rng, len(t), max(2, length / (120 * self.s)))
        # 收尖：宽度也随压力变细
        W = W * (0.45 + 0.55 * press)
        R = np.maximum(W / 2, 0.6)
        pad = int(R.max() * (1.2 + 2.5 * st.get("blur", 0))) + 3  # 灰抹要给模糊留边
        x0 = max(int(P[:, 0].min()) - pad, 0); x1 = min(int(P[:, 0].max()) + pad, self.W)
        y0 = max(int(P[:, 1].min()) - pad, 0); y1 = min(int(P[:, 1].max()) + pad, self.H)
        if x1 <= x0 or y1 <= y0:
            return None
        F = np.zeros((y1 - y0, x1 - x0), np.float32)
        soft = st.get("soft", 0.5)
        dry = st.get("dry", 0.0)
        bristle = smooth_noise_1d(self.rng, 128, 14)
        d = np.gradient(P, axis=0)
        dn = d / (np.linalg.norm(d, axis=1, keepdims=True) + 1e-6)
        for (cx, cy), r, p, (tx, ty), tt in zip(P, R, press, dn, t):
            rx0 = max(int(cx - r) - 1, x0); rx1 = min(int(cx + r) + 2, x1)
            ry0 = max(int(cy - r) - 1, y0); ry1 = min(int(cy + r) + 2, y1)
            if rx1 <= rx0 or ry1 <= ry0:
                continue
            yy, xx = np.mgrid[ry0:ry1, rx0:rx1].astype(np.float32)
            dx, dy = xx - cx, yy - cy
            rr = np.sqrt(dx * dx + dy * dy) / r
            prof = smoothstep(1.0, 1.0 - soft, rr)
            if dry > 0:
                lat = np.clip((dx * -ty + dy * tx) / r * 0.5 + 0.5, 0, 1)
                br = bristle[(lat * 127).astype(int)]
                prof = prof * (1 - dry * (0.4 + 0.6 * tt) * (1 - br) * 1.6).clip(0, 1)
            sl = F[ry0 - y0:ry1 - y0, rx0 - x0:rx1 - x0]
            np.maximum(sl, prof * p, out=sl)
        return F, (y0, y1, x0, x1)

    def poly_field(self, st: dict):
        pts = np.asarray(st["pts"], np.float32) * self.s
        if st.get("smooth", True) and len(pts) >= 3:
            pts = catmull_rom(pts, closed=True)
        return self._shape_field(lambda d, off: d.polygon([tuple(p - off) for p in pts], fill=255),
                                 pts[:, 0].min(), pts[:, 0].max(), pts[:, 1].min(), pts[:, 1].max(), st)

    def ellipse_field(self, st: dict):
        cx, cy = np.asarray(st["center"], np.float32) * self.s
        rx, ry = st["rx"] * self.s, st["ry"] * self.s
        st = dict(st, soft=st.get("soft", 0.45) * min(rx, ry) / self.s)
        return self._shape_field(lambda d, off: d.ellipse([cx - rx - off[0], cy - ry - off[1],
                                                           cx + rx - off[0], cy + ry - off[1]], fill=255),
                                 cx - rx, cx + rx, cy - ry, cy + ry, st)

    def _shape_field(self, draw_fn, xmin, xmax, ymin, ymax, st):
        soft = st.get("soft", 12) * self.s
        pad = int(soft * 2.5) + 3
        x0 = max(int(xmin) - pad, 0); x1 = min(int(xmax) + pad, self.W)
        y0 = max(int(ymin) - pad, 0); y1 = min(int(ymax) + pad, self.H)
        if x1 <= x0 or y1 <= y0:
            return None
        im = Image.new("L", (x1 - x0, y1 - y0), 0)
        draw_fn(ImageDraw.Draw(im), np.array([x0, y0], np.float32))
        if soft > 0:
            im = im.filter(ImageFilter.GaussianBlur(soft))
        F = np.asarray(im, np.float32) / 255.0
        # 边缘再加一层大颗粒起伏，避免轮廓过于规整
        wob = Image.fromarray((self.rng.random(F.shape) * 255).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(max(2.0, soft * 0.6)))
        wob = (np.asarray(wob, np.float32) / 255.0 - 0.5) * 2.5
        F = np.clip(F + wob * F * (1 - F) * 2, 0, 1)
        return F, (y0, y1, x0, x1)

    # ---------- 合成 ----------
    def add(self, st: dict, defaults: dict):
        tool = st.get("tool", "charcoal")
        if tool not in TOOL_DEFAULTS:
            raise ValueError(f"未知笔种 {tool!r}，可选：{', '.join(TOOL_DEFAULTS)}")
        st = {**TOOL_DEFAULTS[tool], **defaults.get(tool, {}), **st}
        if tool == "mass":
            res = self.poly_field(st)
        elif tool == "shadow":
            res = self.ellipse_field(st)
        elif tool == "dot":
            res = self.path_field(dict(st, pts=[st["at"]], taper=[0, 0], jitter=0))
        else:
            res = self.path_field(st)
        mask = None
        if "clip" in st:  # 只在前面某块 mass 的形状里显示，羽化跟随那块 mass 的 soft
            if not isinstance(st["clip"], str) or st["clip"] not in self.masks:
                raise ValueError(f"clip 引用的 {st['clip']!r} 不是前面带该 id 的 mass")
            mask = self.masks[st["clip"]]
        if tool == "mass" and isinstance(st.get("id"), str):  # 蒙版只取形状，不含 pressure；整块出画记为 None
            self.masks[st["id"]] = res
        if res is None or ("clip" in st and mask is None):
            return
        F, (y0, y1, x0, x1) = res
        if tool in ("mass", "shadow") and "pressure" in st:  # 从上到下的渐变 [顶, 底]
            pr = np.asarray(st["pressure"], np.float32)
            F = F * np.interp(np.linspace(0, 1, F.shape[0]), np.linspace(0, 1, len(pr)), pr)[:, None]
        if st.get("blur"):
            r = st["blur"] * float(np.max(st["w"])) * self.s / 2
            F = np.asarray(Image.fromarray((F * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r)),
                           np.float32) / 255
        if mask is not None:
            M, (my0, my1, mx0, mx1) = mask
            clip = np.zeros_like(F)
            oy0, oy1, ox0, ox1 = max(y0, my0), min(y1, my1), max(x0, mx0), min(x1, mx1)
            if oy1 > oy0 and ox1 > ox0:
                clip[oy0 - y0:oy1 - y0, ox0 - x0:ox1 - x0] = M[oy0 - my0:oy1 - my0, ox0 - mx0:ox1 - mx0]
            F = F * clip
        g = st["grain"]
        if g > 0:
            noise = self.grain(y0, y1, x0, x1)
            dep = smoothstep(0.0, 0.12, F * st["density"] - noise)
            # 每粒炭的深浅也不一样
            dep *= 0.62 + 0.38 * self.grain(y0, y1, x0, x1)
            alpha = g * dep + (1 - g) * F
        else:
            alpha = F * st["density"]
        alpha = np.clip(alpha * st["tone"], 0, 1)
        sl = self.T[y0:y1, x0:x1]
        to = st.get("to", 1.0 if tool == "erase" else None)
        if to is None:
            sl *= 1 - alpha
        else:  # 盖色：朝目标明度推（1 为纸白），能盖住已有的深色
            sl += (min(max(float(to), 0.0), 1.0) - sl) * alpha

    def image(self) -> Image.Image:
        H, W = self.H, self.W
        dark = 1 - self.T
        dark = np.asarray(Image.fromarray((dark * 255).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(0.55 * max(1.0, self.s))), np.float32) / 255.0
        # 纸：低频斑驳 + 细纤维 + 轻微暗角
        lo = Image.fromarray((self.rng.random((H // 16 + 2, W // 16 + 2)) * 255).astype(np.uint8))
        lo = np.asarray(lo.resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(20)), np.float32) / 255 - 0.5
        fine = self.rng.normal(0, 1, (H, W)).astype(np.float32)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        vig = ((xx / W - 0.5) ** 2 + (yy / H - 0.5) ** 2) * 2
        paper = self.paper[None, None, :] + (lo * 6 + fine * 1.6 - vig * 7)[..., None]
        img = paper * (1 - dark[..., None]) + self.ink[None, None, :] * dark[..., None]
        return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


def debug_overlay(img: Image.Image, strokes: list, s: float, ref: str | None = None) -> Image.Image:
    img = img.convert("RGB")
    if ref:  # 参考图只垫在调试图里，正式渲染不含参考像素
        r = Image.open(ref).convert("RGB").resize(img.size, Image.LANCZOS)
        img = Image.blend(img, r, 0.5)
    d = ImageDraw.Draw(img, "RGBA")
    W, H = img.size
    try:
        font = ImageFont.load_default(size=max(12, int(12 * s)))
    except TypeError:
        font = ImageFont.load_default()
    for v in range(0, int(DESIGN_W) + 1, 50):
        x = v * s
        d.line([(x, 0), (x, H)], fill=(0, 120, 255, 90 if v % 100 == 0 else 35))
        if v % 100 == 0:
            d.text((x + 2, 2), str(v), fill=(0, 90, 220, 255), font=font)
    for v in range(0, int(H / s) + 1, 50):
        y = v * s
        d.line([(0, y), (W, y)], fill=(0, 120, 255, 90 if v % 100 == 0 else 35))
        if v % 100 == 0:
            d.text((2, y + 2), str(v), fill=(0, 90, 220, 255), font=font)
    for i, st in enumerate(strokes):
        p = st.get("pts", [st.get("center") or st.get("at")])[0]
        d.text((p[0] * s + 3, p[1] * s - 6), str(st.get("id", i)), fill=(220, 30, 30, 255), font=font)
        d.ellipse([p[0] * s - 2, p[1] * s - 2, p[0] * s + 2, p[1] * s + 2], fill=(220, 30, 30, 255))
    return img


def transform(st: dict, tf: dict) -> dict:
    """整体缩放平移：pts' = (pts - origin) * scale + origin + offset，宽度同比缩放。"""
    k = tf.get("scale", 1.0)
    o = np.asarray(tf.get("origin", [500, 625]), np.float32)
    off = np.asarray(tf.get("offset", [0, 0]), np.float32)
    f = lambda p: ((np.asarray(p, np.float32) - o) * k + o + off).tolist()
    st = dict(st)
    for key in ("pts", "center", "at"):
        if key in st:
            st[key] = f(st[key])
    for key in ("w", "rx", "ry"):
        if key in st:
            st[key] = (np.asarray(st[key], np.float32) * k).tolist()
    if st.get("tool") == "mass" and "soft" in st:
        st["soft"] = st["soft"] * k
    return st


def render(doc: dict, width: int, upto: int | None = None, debug: bool = False,
           ref: str | None = None) -> Image.Image:
    cv = Canvas(doc.get("canvas", {}), width)
    strokes = [st for st in doc["strokes"] if isinstance(st, dict) and not st.get("skip")]
    if "transform" in doc and not ref:  # 垫参考图时用原始坐标，才能和参考对齐
        strokes = [transform(st, doc["transform"]) for st in strokes]
    if upto is not None:
        strokes = strokes[:upto]
    defaults = doc.get("defaults", {})
    for st in strokes:
        cv.add(st, defaults)
    img = cv.image()
    return debug_overlay(img, strokes, cv.s, ref) if debug else img


def board() -> dict:
    """笔触测试板：单笔、重叠、淡到浓、收尖深线、灰抹、橡皮、阴影。"""
    S = []
    for i, tone in enumerate([0.25, 0.45, 0.65, 0.85]):
        y = 120 + i * 70
        S.append({"tool": "charcoal", "pts": [[80, y], [260, y - 20], [440, y + 10]], "w": 40, "tone": tone})
    S += [{"tool": "charcoal", "pts": [[560, 120], [700, 260], [900, 300]], "w": 60, "tone": 0.5},
          {"tool": "charcoal", "pts": [[560, 320], [720, 200], [920, 140]], "w": 50, "tone": 0.5},
          {"tool": "charcoal", "pts": [[600, 380], [900, 420]], "w": 70, "tone": 0.55, "dry": 0.7}]
    for i in range(6):
        S.append({"tool": "line", "pts": [[90 + i * 60, 470], [110 + i * 60, 560], [80 + i * 60, 650]], "w": 3 + i * 1.5})
    S += [{"tool": "smudge", "pts": [[520, 500], [700, 560], [900, 520]], "w": 50, "tone": 0.6},
          {"tool": "charcoal", "pts": [[520, 600], [700, 640], [900, 600]], "w": 40, "tone": 0.5},
          {"tool": "mass", "pts": [[100, 760], [420, 720], [460, 940], [140, 980]], "tone": 0.35},
          {"tool": "erase", "pts": [[160, 800], [300, 900]], "w": 30},
          {"tool": "shadow", "center": [700, 900], "rx": 220, "ry": 45},
          {"tool": "dot", "at": [700, 800], "w": 14},
          {"tool": "charcoal", "pts": [[100, 1100], [500, 1060], [900, 1150]], "w": 90, "tone": 0.4, "dry": 0.4}]
    return {"canvas": {"seed": 3, "paper": "cool"}, "strokes": S}


def main(argv=None):
    ap = argparse.ArgumentParser(description="炭笔笔触素描渲染器")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("render", help="渲染笔画 JSON")
    r.add_argument("drawing")
    r.add_argument("-o", "--out", required=True)
    r.add_argument("--width", type=int, default=1200)
    r.add_argument("--upto", type=int, help="只渲前 N 笔，用于分层检查")
    r.add_argument("--debug", action="store_true", help="叠加坐标网格与笔画序号")
    r.add_argument("--seed", type=int, help="覆盖 canvas.seed，换一组颗粒")
    r.add_argument("--ref", help="调试时垫在下面的参考图（拉伸到画布大小，需配合 --debug）")
    b = sub.add_parser("board", help="渲染笔触测试板")
    b.add_argument("-o", "--out", required=True)
    b.add_argument("--width", type=int, default=1200)
    a = ap.parse_args(argv)
    if a.cmd == "board":
        render(board(), a.width).save(a.out)
    else:
        doc = json.loads(Path(a.drawing).read_text(encoding="utf-8"))
        if a.seed is not None:
            doc.setdefault("canvas", {})["seed"] = a.seed
        render(doc, a.width, a.upto, a.debug or bool(a.ref), a.ref).save(a.out)
    print(a.out)


if __name__ == "__main__":
    sys.exit(main())
