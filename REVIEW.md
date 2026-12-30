# Review guide

## Important

Anything that breaks behavior, loses data or opens a security hole. In this repository:

- Game logic gives wrong collision, rotation, line clear or score.
- antarctica-viz parsers mis-read data (units, dates, missing values) and the chart lies.
- hyogen-no-hoka game rules or AI break (wrong combat, resources, win/lose), a change to the
  saved format silently resets players' progress (`src/save.ts`), or the PWA service worker
  serves a stale or broken build offline.
- version-checker mis-parses a PE file (wrong offsets, truncated or malformed input) and
  reports version info as present when it is not, or crashes; the Windows build relies on it.
- Build scripts or workflows pass without really checking anything.
- Tests pass without asserting behavior.
- Secrets in code, unsafe subprocess or shell use, workflow permission or injection risks.

## Rules

- Give `file:line` and a concrete failing input as evidence, not a guess from a name.
- Tag each comment Important, Nit or Pre-existing. At most 3 Nits.
- Flag a change that makes a line in `CLAUDE.md` or a README wrong, including commands.
- Skip style, cleanup and anything CI already checks (ruff, types, coverage).
- Do not repeat findings already posted; after the first round, review only new commits.
- `experiments/` is throwaway code with no tests by design. Flag only a README result the
  code does not support, secrets, or anything under `apps/` importing from `experiments/`.
- Start the summary with a count (e.g. `1 Important, 2 Nit`), or say `No issues found.`

## Skip

`uv.lock` and `package-lock.json` files, `apps/antarctica-viz/tests/fixtures/`
