# experiments/

Throwaway verification code: one folder per experiment, `experiments/<name>/`.
Use it to check how a library or tool behaves, not to build something to maintain.

Rules (unlike `apps/`):

- No tests and no coverage requirement. Ruff is not enforced and CI does not run here.
- Each experiment has a `README.md` saying what was checked, how to run it, the
  environment (versions) and the result, so the conclusion can be re-checked.
- Python experiments may be a uv project (`pyproject.toml` with pinned versions and
  `uv.lock`, `[tool.uv] package = false`) or plain scripts. Don't add a dev group.
- Nothing under `apps/` imports from `experiments/`. Promote code worth keeping to
  `apps/` and give it tests there.
- An experiment may be deleted any time; nothing depends on it.

| Experiment | What it checks |
|---|---|
| [`gradio-shutdown-signals/`](gradio-shutdown-signals/) | What happens to a running Gradio event handler (writing into a `TemporaryDirectory`) on Ctrl+C, `kill` and `kill -9`, how to shut it down cleanly from the main thread, and cleaning up after `kill -9` at the next start |
| [`litellm-screen-transitions/`](litellm-screen-transitions/) | Whether an LLM called through LiteLLM tool calling can answer "where can this screen go" from a SQLite screen-transition table (from/to screen, trigger, condition), and that the tool loop works without a framework |
