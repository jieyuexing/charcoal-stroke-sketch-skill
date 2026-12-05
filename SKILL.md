---
name: charcoal-stroke-sketch
description: 用代码笔触画浅灰纸上的炭笔/铅笔素描（颗粒侧锋、干笔断边、收尖深线、灰抹、地面阴影）。当用户要“炭笔素描”“铅笔速写”“手绘风动物/静物插图”，且希望由智能体自己落笔、可复现、不用图像生成模型也不用照片滤镜时使用。智能体按题材写笔画 JSON，渲染后看图再改，迭代 2–3 轮。
---

# 炭笔笔触素描（charcoal-stroke-sketch）

画的人是你（智能体）：你决定构图和每一笔，`scripts/sketch.py` 只负责把笔画变成炭笔质感。
不调用图像生成模型，不对照片做滤镜，也不要描摹别人的作品。

## 依赖

- Python ≥ 3.9，`numpy`、`pillow`（脚本带 PEP 723 头，`uv run` 会自动装；或 `pip install numpy pillow`）。
- 1200×1500 一张约 2–5 秒（M 系列 Mac）。已装好依赖时也可以直接 `python3 scripts/sketch.py ...`。

## 命令

```bash
S=<本 skill 目录>
uv run $S/scripts/sketch.py render drawing.json -o out.jpg            # 正式渲染，默认 1200 宽
uv run $S/scripts/sketch.py render drawing.json -o dbg.png --debug --width 900   # 叠加 50 单位网格与笔画序号
uv run $S/scripts/sketch.py render drawing.json -o layer.png --upto 12           # 只渲前 12 笔，分层检查
uv run $S/scripts/sketch.py render drawing.json -o alt.jpg --seed 9              # 换一组颗粒
uv run $S/scripts/sketch.py render drawing.json -o ref.png --ref photo.png --width 900  # 参考图垫底的调试图
uv run $S/scripts/sketch.py board -o board.jpg                                   # 笔触测试板
```

输入：笔画 JSON（格式见 `references/stroke-format.md`）。输出：PNG/JPEG（按扩展名）。

## 工作流程

1. **定构图**：画布宽 1000 设计单位、默认 4:5 竖幅（高 1250）。主体外接框的长边占画面对应边的 55–70%（细高主体按高度算），重心略低于中线，四周留白。先在心里（或草稿里）列出主体的几块大形：头、躯干、四肢/翅/尾，每块给出大致中心和尺寸。
2. **按层写笔画**（JSON 里从上到下就是落笔顺序，后画的压在先画的上面）：
   1. `mass` 铺浅色体块（tone 0.15–0.3），给主体一个统一的灰底。
   2. `charcoal` 宽笔顺着形体结构走（背脊、腿、翅、毛流方向），tone 0.35–0.7。暗面多叠一两笔；高光处**留白**，不靠橡皮。不要把几条等宽的宽笔并排铺满一块面，会出斑马条；整块暗面先用 `mass`（可加 `pressure` 渐变），再压一两笔宽窄不一的 `charcoal`。
   3. `charcoal` 深色重点（tone 0.75–0.9）：投影一侧、深色斑纹、飞羽尖。`dry` 0.3–0.6 出干裂断边。
   4. `line` 收尖深线：只在关键轮廓、关节、爪、喙、眼眶下笔，故意断开，不要把整个外形描一圈。
   5. 五官：眼、鼻用小 `mass`（`grain` 0.15）或 `dot`，需要高光点时用小 `erase`。
   6. `smudge` 在暗部底下加柔和灰抹；`shadow` 画地面椭圆阴影；枝叶、草等环境只点到为止。
3. **渲染并看图**：先 `--debug --width 900` 看构图和比例，再正式渲染，裁局部放大看质感。
4. **自评并改**，每轮至少检查：
   - 一眼能不能认出题材；比例（头身比、四肢长度）是否可信。
   - 主体是否太小、太偏或出画；用顶层 `transform` 整体缩放平移，别逐点改。
   - 明暗是否有三层（纸白、中灰、深黑重点）；整体太浅就提 tone 或加叠笔。
   - 线是否太多太“卡通”：素描靠块面，线只做点睛。
   - 有无多余的灰团、硬切边、穿帮的笔画。用 `--upto` 定位是哪一笔。
5. 迭代 2–3 轮，交付最终图片和 JSON。如实说明还不满意的地方。

## 照参考写生（`--ref`）

用户给了自己有权使用的参考图（自家角色、照片）时，可以用 `--ref` 把参考拉伸到画布大小、半透明垫在调试图下面，对照着定位落笔：

- 只出现在调试图里（自动开启 `--debug`），正式渲染不含参考的任何像素。
- 垫参考时忽略顶层 `transform`，笔画坐标与参考一一对应；写完后再用 `transform` 留边。
- 仍然由你逐笔落笔；不要从参考里自动提取轮廓或色块。别人的作品不要拿来描。
- 贴脸裁切的头像：头发、肩膀直接画出画布，不要把画框边当轮廓；脸不铺底色，纸白就是亮面，暗面用小块 `mass`（`grain` 0.3–0.5、`soft` 15–25）按眼窝、鼻侧、背光颊、唇下、颌下铺。

## 示例

`examples/` 里有三份完整笔画，可直接渲染或当写法参考：

- `sparrow.json`：枝上麻雀（暖纸），宽笔翅羽 + 干笔飞羽 + 深线腿爪。
- `cat.json`：侧坐虎斑猫（冷纸），体块 + 斑纹 + 尾巴绕爪 + 地面阴影。
- `hare.json`：伏地野兔，大块面、长耳、草丛点缀。

对应渲染结果在 `samples/`。

## 常见坑

- 坐标是设计单位，不是像素；`w` 也是设计单位的笔宽（直径）。
- `mass` 默认会对多边形做平滑闭合，三角形（耳朵、喙）请加 `"smooth": false`。
- `smudge` 无颗粒、会模糊，大面积用会显得“脏”，只用在暗部底层。
- 想要更粗的颗粒改 `canvas.grain_size`（默认 0.85），不要放大笔宽。
