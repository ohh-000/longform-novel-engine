# Longform Novel Engine Template

A public, sanitized template for building **long-context, multi-agent fiction writing workflows**.

This project is extracted from a real long-form Chinese webnovel engine, but all private story IP, chapters, character names, spoilers, and project-specific state have been replaced with placeholders.

## What it does

Longform Novel Engine coordinates multiple specialized agents:

1. **Director** — designs the chapter execution blueprint.
2. **Opening Audition** — creates and selects strong opening directions.
3. **Writer** — writes prose by executing the Director blueprint, not by inventing core plot.
4. **Critic** — audits blueprint adherence, reader retention, character logic, accessibility, and hooks.
5. **Patch Reviser** — applies local revisions when possible instead of regenerating the whole chapter.
6. **Reader Simulator** — estimates reader confusion, boredom, payoff, and next-chapter pull.
7. **Archivist** — extracts state changes from textual evidence.
8. **State Validator / Quality Gate** — prevents corrupted long-running story state.

## Why long context matters

A long novel cannot be controlled with a single prompt. Each chapter may depend on:

- volume outlines;
- recent chapter rhythm;
- protagonist and relationship state;
- hidden secrets that Writer should not always see;
- open foreshadowing;
- world rules;
- reader-retention promises;
- previous Critic and Reader Simulator feedback.

This makes the engine a strong fit for long-context models such as **Xiaomi MiMo V2.5**. A 1M-token context window can carry more active canon into Director and Critic passes, reducing summary loss and distant contradictions.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]

python -m pytest tests/engine -q
python -m engine.main_orchestrator --help
```

Build a context pack without calling any model:

```bash
python - <<'PY'
from engine.state_manager import build_context
ctx = build_context('Who: Protagonist\nWhere: opening location\nConflict: a visible problem forces a choice', target='director')
print(ctx[:1200])
PY
```

Run a chapter generation flow after configuring an OpenAI-compatible API:

```bash
export OPENAI_API_KEY="your-api-key"
export OPENAI_BASE_URL="https://api.openai.com/v1"
export NOVEL_ENGINE_MODEL="your-model"

python -m engine.main_orchestrator \
  --chapter 1 \
  --outline "Who: Protagonist. Where: opening location. Conflict: ordinary pressure becomes irreversible." \
  --strict-quality
```

## MiMo V2.5 application narrative

This template is suitable for MiMo 100T / long-context model evaluation because it demonstrates a real agentic workflow where context length directly improves quality:

- Director can inspect broad story state before designing a chapter.
- Critic can compare a draft against outline, state, world rules, and retention contracts.
- Archivist can extract state updates while validating against existing canon.
- Quality gates catch stale canon and role-boundary violations before they corrupt future chapters.

## Repository layout

```text
agents/                 Runtime prompts for Director, Writer, Critic, etc.
engine/                 Python orchestration, quality gates, state management
tests/engine/           Regression tests for agent contracts and safety behavior
state_db/               Placeholder long-memory state for a sample story
plot/vol1/              Placeholder outline and act beat files
chapters/               Generated chapter bodies go here
summary/                Generated summaries go here
docs/index.html         Static project website for GitHub Pages
```

## Configure your own story

Edit these files first:

- `state_db/characters.json`
- `state_db/world_lore.json`
- `state_db/plot_timeline.json`
- `plot/vol1/outline.md`
- `plot/vol1/act1.md`
- `agents/director.md`
- `agents/writer.md`
- `agents/critic.md`

Keep private generated chapters, backups, API keys, and real creative IP out of public repos unless you intentionally want to publish them.

## Verification

```bash
python -m compileall engine
python -m engine.main_orchestrator --help
python -m pytest tests/engine -q
git diff --check
```

## License

MIT
