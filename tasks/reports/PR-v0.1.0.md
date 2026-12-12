# skein-tools 0.1.0: init, make step, add driver, add steps

This is the first version of skein-tools. It adds four commands to `skein` through the core's entry point group `skein.commands` (skein 0.3.0). The specification is `docs/commands.md`, `docs/catalog.md` and `docs/layout.md`.

## What it adds

| Command | What it does |
|---|---|
| `skein init [<folder>]` | a project that runs at once, without a key: `skein.toml`, `hello.feature` and its step, a fake model, `.gitignore`, `README.md`, `.env.example`; `uv add` of the core, the step packages and their drivers, and skein-tools as a dev dependency |
| `skein make step <name>` | `steps/<name>.py` from a template (`--model` for a step that asks the model, `--test` for its test); checked with the core |
| `skein add driver <binding> --use <provider>` | `uv add` the driver, bind it, write `config/drivers/<binding>.yaml`; secrets go to `.env.example` only |
| `skein add steps <package>` | `uv add` a step package, add it to `[use] steps`, print the `add driver` lines it still needs |

Packages come from GitHub `main` of each iRavenIO repository; the project's `uv.lock` pins them. Files are edited, not rewritten: comments and order stay.

## Tasks

| Task | Result |
|---|---|
| T1.1 | the repository: `pyproject.toml`, `Makefile`, the source and lock tests |
| T1.2 | `catalog.py`, `runner.py` (`FakeRunner` for tests), `requirements.py`, `project.py` |
| T1.3 | `skein make step` and its templates |
| T1.4 | `skein init`; `settings.py` (read with `skein config --json`) |
| T1.5 | `skein add driver` |
| T1.6 | `skein add steps` |
| T1.7 | `CHANGELOG.md`, the live test, the README commands checked by a test |

Each task has its report in `tasks/reports/T1.*.md`; the decisions are rows of `docs/DECISIONS.md` marked T1.2 to T1.6.

## Tests

- 110 tests without the network. The commands run through the core's `skein.cli.main` with a `FakeRunner`, so no test calls `uv` or `git`. Recorded `skein config --json` answers of five drivers are in `tests/answers/`.
- `tests/test_live.py` (marker `live`): `skein init` with the real `uv`, `hello.feature` runs, `add driver model --use anthropic`. It can pass only once this branch is on `main`: `skein init` adds skein-tools from GitHub `main`.

## Before merging

- The core's 0.3.0 (iRavenIO/Skein#14) must be on its `main`. Then, on this branch: `uv lock`, `uv sync`, `make check` (with `tests/test_lock_file.py`), and commit `uv.lock`.
- After merging: `uv run pytest -m live -q`.
