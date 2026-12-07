# charcoal-stroke-sketch-skill

**English** | [中文](README.zh-CN.md)

**Code-driven charcoal sketches on grey paper — packaged as an Agent Skill (zero diffusion models, zero photo filters).**

The coding agent writes strokes as declarative JSON (broad grainy charcoal passes, dry-brush breaks, tapered dark contours, smudges, and ground shadows), `scripts/sketch.py` renders them with `numpy` + `Pillow`, and the agent inspects the image and iterates 2–3 rounds to finish the drawing.

![Four rendered charcoal sketch examples: sparrow, tabby cat, hare, and a blind-test heron](samples/contact-sheet.jpg)

<sub>The sparrow, cat, and hare were drawn while authoring the skill; the **heron** (bottom-right) is a blind test — a fresh agent given only `SKILL.md` and an unseen subject, after one visual self-critique round.</sub>

> Independent open-source reproduction inspired by [@fofrAI](https://x.com/fofrAI)'s public post *"Neon sketches with code, from custom stroke tooling"* (charcoal sketches drawn by Gemini 4 Neon via custom stroke tooling). The original author did not release code or prompts; this repository is unaffiliated and all code, prompts, and sample sketches here were authored and rendered from scratch. ("Neon" refers to the model name, not neon lighting.)

## Install

Requires only Python >= 3.9, `numpy`, and `pillow` (`scripts/sketch.py` includes PEP 723 inline metadata so `uv run` handles dependencies automatically):

```bash
# Install into Claude Code, Codex, Cursor, Gemini CLI, OpenCode, etc.
npx skills add jieyuexing/charcoal-stroke-sketch-skill
```

Or clone directly into your agent's skill directory:

```bash
git clone https://github.com/jieyuexing/charcoal-stroke-sketch-skill ~/.claude/skills/charcoal-stroke-sketch
```

Without [uv](https://docs.astral.sh/uv/), install dependencies once with `pip install numpy pillow`.

## Render & use

```bash
uv run scripts/sketch.py render examples/cat.json -o cat.jpg
uv run scripts/sketch.py render examples/cat.json -o cat-debug.png --debug --width 900  # 50-unit grid + stroke indices
uv run scripts/sketch.py board -o board.jpg                                           # brush test board
```

Ask your coding agent for a new subject (e.g. *"Use charcoal-stroke-sketch to draw a heron standing on a rock"*). It will follow [SKILL.md](SKILL.md) to compose strokes, render a debug grid, inspect the output, and refine it. Full JSON schema: [references/stroke-format.md](references/stroke-format.md).

## How the charcoal texture works

- **Coverage field per stroke:** stamps circular brush footprints along smoothed paths with tapered start/end pressure, hand jitter, and directional dry-brush gaps.
- **Shape clipping (`clip`):** multiplies a stroke's coverage field by a named `mass` silhouette so shading stays cleanly inside the form.
- **Paper grain threshold:** compares coverage against a random grain field so faint edges dissolve naturally into speckles, with per-grain tone variation.
- **Multiplicative & opaque layering:** strokes darken multiplicatively by default; strokes with `to` paint toward a target luminance so lighter strokes can lift over dark areas. Charcoal floor sits around RGB 20 (never flat pure black) over warm/cool textured paper with subtle vignette.

## Known limitations

- **Isotropic dot grain:** every stroke thresholds against the same non-directional grain field, so large shaded patches show clustered speckles up close rather than directional charcoal streaks along the stroke path. `dry` modulates stroke density along the path, not grain shape. If directional grain is added later, it will be an optional field keeping existing JSON backwards-compatible.

## Repository layout

| Path | Role |
| --- | --- |
| `SKILL.md` | Agent skill workflow, layered sketching rules, and self-critique checklist (Chinese) |
| `scripts/sketch.py` | Stroke renderer (`numpy` + `Pillow`, PEP 723) |
| `references/stroke-format.md` | Stroke JSON schema reference |
| `examples/*.json` | Four complete stroke drawings (sparrow, cat, hare, heron) |
| `samples/` | Rendered examples and brush test board |
| `tests/` | Pixel-exact regression & `clip` tests: `uv run --with numpy --with pillow python -m unittest discover -s tests` |

## License

[MIT](LICENSE)
