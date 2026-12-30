# version-checker

A small CLI tool that checks whether a Windows `.exe` (PE) file has
version information embedded in it (the `VS_VERSION_INFO` resource that
tools like `resourcehacker` or Windows Explorer's "Details" tab read),
without any external dependencies.

- Prints `ok` and exits with status `0` if version info is embedded.
- Prints `ng` and exits with status `1` if it is not.
- Prints an error to stderr and exits with status `2` if the file cannot
  be read or is not a valid PE file.

## Development

This project uses [uv](https://docs.astral.sh/uv/) for dependency management.

```bash
uv sync --dev
uv run coverage run -m unittest discover -s tests -t .
uv run coverage report -m
uv run version-checker path/to/app.exe
```

## Coverage in CI

The [`version-checker-coverage.yml`](../../.github/workflows/version-checker-coverage.yml)
workflow runs this project's test suite with coverage whenever a pull
request or push to `main` touches `apps/version-checker/`. It fails below 100%
coverage and shows the coverage table in the run's job summary.
