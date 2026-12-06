# charcoal-stroke-sketch-skill

用代码笔触画浅灰纸上的炭笔素描：颗粒侧锋、干笔断边、收尖深线、灰抹与地面阴影。
它是一个智能体 Skill：智能体按题材写笔画 JSON，渲染、看图、再改，迭代出一张素描。

*A code-driven charcoal sketch tool packaged as an agent skill: the agent writes strokes as JSON, renders them on grey paper, looks at the result and revises.*

![四张样张](samples/contact-sheet.jpg)

麻雀、猫、野兔是编写本技能时画的；苍鹭是盲测：另开一个智能体，只给它 SKILL.md，让它画没见过的题材，一轮迭代后的成品。

> 受 [@fofrAI](https://x.com/fofrAI) 公开展示的 “Neon sketches with code, from custom stroke tooling”（Gemini 4 Neon 用自定义笔触工具画的素描）启发的**独立复现**。
> 原作者没有公开源码或 prompt，本仓库不是官方实现，代码与样张全部由本仓库自行编写和渲染。
> 这里的 “Neon” 是模型名，和霓虹灯效果无关。

## 安装

依赖只有 Python ≥ 3.9、`numpy`、`pillow`。

```bash
# 作为 Claude Code / 兼容 Agent Skills 的智能体技能安装
git clone https://github.com/jieyuexing/charcoal-stroke-sketch-skill ~/.claude/skills/charcoal-stroke-sketch
```

`scripts/sketch.py` 带 PEP 723 依赖声明，用 [uv](https://docs.astral.sh/uv/) 可直接运行；不用 uv 时先 `pip install numpy pillow`。

## 生成

```bash
cd ~/.claude/skills/charcoal-stroke-sketch
uv run scripts/sketch.py render examples/cat.json -o cat.jpg
uv run scripts/sketch.py render examples/cat.json -o cat-debug.png --debug --width 900  # 网格 + 笔画序号
uv run scripts/sketch.py board -o board.jpg                                           # 笔触测试板
```

让智能体画新题材：直接说「用 charcoal-stroke-sketch 画一只站在石头上的苍鹭」，它会按 [SKILL.md](SKILL.md) 的流程写笔画、渲染、自评、再改。笔画格式见 [references/stroke-format.md](references/stroke-format.md)。

## 怎么做出炭笔质感

- 每一笔先算覆盖场：沿平滑后的路径盖圆形印章，带起收笔压力、手抖和顺笔方向的干笔断裂。
- 写了 `clip` 的笔，覆盖场先乘上指定 `mass` 的形状，只在形状里显示。
- 覆盖场与随机颗粒场做阈值比较，覆盖越弱斑点越稀，边缘自然消融成颗粒；每粒深浅再随机一次。
- 每笔默认用透光率相乘叠加，重叠处变深；写了 `to` 的笔改为朝目标明度盖色，能把浅色盖在深色上。炭色下限约 RGB 20，不用纯黑。
- 纸面是暖/冷浅灰加低频斑驳、细纤维噪声和轻微暗角。

## 已知限制

- 颗粒是点状的，没有方向：每一笔最后都和同一张随机颗粒场比阈值，所以大面积调子放大看是一团团颗粒点，出不来炭条顺着笔走的拉丝。`dry` 只能让覆盖时浓时淡，改不了颗粒形状。以后如果加顺笔方向的颗粒，会作为新的可选字段，旧 JSON 不受影响。

## 目录

| 路径 | 内容 |
| --- | --- |
| `SKILL.md` | 技能说明：何时用、命令、分层画法、自评清单 |
| `scripts/sketch.py` | 渲染器（numpy + Pillow） |
| `references/stroke-format.md` | 笔画 JSON 格式 |
| `examples/*.json` | 麻雀、虎斑猫、野兔、苍鹭四份完整笔画 |
| `samples/` | 上述笔画与测试板的渲染结果 |
| `tests/` | 回归测试：样张逐像素不变、`clip` 语义；`uv run --with numpy --with pillow python -m unittest discover -s tests` |

## 许可

MIT
