# AGENTS.md — 使用与维护 charcoal-stroke-sketch

给安装、使用或修改本仓库的智能体看；人看 [README.md](README.md)。仓库根目录就是 Skill 本身，入口是 [SKILL.md](SKILL.md)，笔画 JSON 格式见 [references/stroke-format.md](references/stroke-format.md)。

## 使用

- 依赖只有 Python ≥ 3.9、`numpy`、`pillow`；用 `uv run scripts/sketch.py …` 会按脚本头自动装好。
- 按 `SKILL.md` 写笔画、渲染、看图再改，最多 2–3 轮。
- 画作和调试图写到仓库之外，不放进 `samples/`。

## 修改

- 测试：`uv run --with numpy --with pillow python -m unittest discover -s tests`。
- 旧的笔画 JSON 渲染结果必须逐像素不变；新能力只作为可选字段加入，并写进 `references/stroke-format.md`。
- 不调用图像生成模型，不做照片滤镜，不描摹他人作品。
- 发版：全部测试通过后打 `vX.Y.Z` 标签。
