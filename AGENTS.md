# Development guide

Use Python 3.13. Run from the repository root. Use uv sync --locked for the replay or add --all-extras for the planned live integration. Keep uv.lock in sync with pyproject.toml.
Run pytest, ruff check and ruff format --check with uv run. Keep classroom text in Thai and Python identifiers in English.

- Keep offline examples deterministic and clearly labelled. Never use a live provider for default tests.
- Preserve source URLs, units and fiscal period boundaries. Q2 must work without reading Q3. Lock forecasts before evaluating them.
- Preserve the Chair and Risk reporting line. Evidence can support agreement, challenge or deferral.
- Keep model files, credentials, local runs and SQLite files outside Git. Do not send raw prompts or financial context to external traces by default.
