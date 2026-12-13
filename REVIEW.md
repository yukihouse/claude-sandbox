# Review guide

## What failure looks like here

- Game logic gives wrong collision, rotation, line clear or score.
- antarctica-viz parsers mis-read data (units, dates, missing values) and the chart lies.
- hyogen-no-hoka game rules or AI break (wrong combat, resources, win/lose), a change to the
  saved format silently resets players' progress (`src/save.ts`), or the PWA service worker serves a stale or broken build offline.
- version-checker mis-parses a PE file (wrong offsets, truncated or malformed input) and
  reports version info as present when it is not, or crashes; the Windows build relies on it.
- Build scripts or workflows pass without really checking anything.
- Tests pass without asserting behavior; README commands no longer work.

## Rules

- Give `file:line` and a concrete failing input as evidence, not a guess from a name.
- Tag each comment Important, Nit or Pre-existing. At most 3 Nits. Skip style ruff enforces.
- Do not repeat findings already posted; after the first round, review only new commits.
- `experiments/` is throwaway code with no tests by design: don't ask for tests, coverage
  or style fixes there. Flag only a README result the code does not support, secrets, or
  anything under `apps/` importing from `experiments/`.
- Start the summary with a count (e.g. `1 Important, 2 Nit`), or say `No issues found.`

## Skip

`apps/*/uv.lock`, `experiments/*/uv.lock`, `apps/antarctica-viz/tests/fixtures/`
