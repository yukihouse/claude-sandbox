# claude-sandbox

Monorepo: every app lives under `apps/<name>/`. Python apps are standalone uv
projects (no root `pyproject.toml`, not a uv workspace): `apps/tetris/`
(Tetris game), `apps/antarctica-viz/` (Streamlit data viewer) and
`apps/version-checker/` (Windows exe version checker). They use `unittest` and
ruff (shared root `ruff.toml`), with 100% coverage required.
`apps/hyogen-no-hoka/` is a TypeScript + Vite browser game (npm, Vitest; 100%
coverage of the files listed in `vite.config.ts`), deployed to GitHub Pages from main.

Throwaway verification code goes in `experiments/<name>/`, not `apps/`, and follows
[`experiments/README.md`](experiments/README.md) instead of the checks below.

## Checks (run inside each app you touched and show the output)

- `apps/tetris/`: `uv run ruff check . && uv run ruff format --check . && uv run coverage run -m unittest discover -s tests && uv run coverage report -m`
- `apps/antarctica-viz/`, `apps/version-checker/`: `uv run ruff check . && uv run ruff format --check . && uv run coverage run -m unittest discover -s tests -t . && uv run coverage report -m`
- `apps/hyogen-no-hoka/`: `npm ci && npm run coverage && npm run build` (the build type-checks first)

Claude reviews every PR in CI, so run `/code-review` before opening one only for large
changes: a new feature, page or module, a new data source or parser, or roughly 300+
changed lines outside tests.
