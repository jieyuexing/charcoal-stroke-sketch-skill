# 笔画 JSON 格式

```json
{
  "canvas": {"seed": 7, "paper": "cool", "aspect": 0.8, "grain_size": 0.85, "ink": [20, 20, 22]},
  "transform": {"scale": 1.2, "origin": [500, 625], "offset": [0, 0]},
  "defaults": {"line": {"tone": 0.8}},
  "strokes": [
    {"tool": "charcoal", "pts": [[300, 400], [420, 380], [520, 430]], "w": 30, "tone": 0.6}
  ]
}
```

## 顶层字段

| 字段 | 说明 |
| --- | --- |
| `canvas.seed` | 随机种子，决定颗粒、手抖与纸纹；同一 seed 结果可复现 |
| `canvas.paper` | `"cool"`（216,217,211）、`"warm"`（223,220,213）或 `[r,g,b]` |
| `canvas.aspect` | 宽/高，默认 0.8（4:5 竖幅）；设计坐标宽恒为 1000，高 = 1000 / aspect |
| `canvas.grain_size` | 颗粒尺度，默认 0.85，越大颗粒越粗 |
| `canvas.ink` | 炭色，默认 `[20,20,22]`，不用纯黑 |
| `transform` | 整体缩放平移：`pts' = (pts - origin) * scale + origin + offset`，笔宽同比缩放 |
| `defaults` | 按笔种覆盖默认参数 |
| `strokes` | 笔画数组，按顺序落笔；带 `"skip": true` 的笔画跳过；以 `_` 开头的键可写备注 |

## 笔种

所有笔种都可写 `tone`（0–1，深浅）、`grain`（0–1，颗粒占比，0 为平滑）、`density`（颗粒最大覆盖率）。

| tool | 必填 | 主要参数（默认值） | 用途 |
| --- | --- | --- | --- |
| `charcoal` | `pts` | `w` 28、`tone` 0.6、`soft` 0.45、`dry` 0.15、`taper` [0.15,0.25]、`jitter` 0.6 | 宽颗粒侧锋，主力笔 |
| `line` | `pts` | `w` 6、`tone` 0.9、`grain` 0.35、`taper` [0.3,0.45] | 收尖深线：轮廓、爪、喙、眼眶 |
| `smudge` | `pts` | `w` 30、`tone` 0.35、`blur` 0.35 | 平滑灰抹，放在暗部底层 |
| `mass` | `pts`（多边形） | `tone` 0.3、`soft` 6、`smooth` true | 体块底色；三角形设 `smooth:false` |
| `shadow` | `center`、`rx`、`ry` | `tone` 0.38、`soft` 0.45 | 地面椭圆阴影 |
| `erase` | `pts` | `w` 20、`tone` 0.7 | 提亮已有颜色（眼睛高光等） |
| `dot` | `at` | `w` 8、`tone` 0.95 | 实心小点 |

路径类笔画（charcoal / line / smudge / erase）的参数：

- `pts`：至少 2 个点，渲染时用 Catmull-Rom 平滑，3–5 个点足够描述一笔弧线。
- `w`：笔宽（直径），可以是数字，也可以是与 `pts` 等长或任意长度的数组（沿笔画插值）。
- `taper`：[起笔渐入比例, 收笔渐出比例]，越大越尖。
- `pressure`：可选压力曲线数组，沿笔画插值后乘到压力上。
- `dry`：0–1，干笔程度，越往笔尾越干，出现顺笔方向的断裂。
- `soft`：边缘柔化比例（0–1），越大颗粒消融带越宽。
- `jitter`：手抖幅度（设计单位）。

`mass` 的 `pressure` 是从上到下的竖向渐变，例如 `[1, 0.3]` 上深下浅。

## 命令行参数

| 参数 | 说明 |
| --- | --- |
| `--width` | 输出宽度像素，默认 1200 |
| `--upto N` | 只渲前 N 笔 |
| `--debug` | 叠加 50 单位网格与笔画序号 |
| `--seed` | 覆盖 `canvas.seed` |
| `--ref 图片` | 把参考图半透明垫在调试图下（隐含 `--debug`，并忽略 `transform`）；正式渲染不含参考像素 |
