# Instructions for coding agents

This repository holds `skein-tools`: the commands `skein init`, `skein make step`, `skein add driver` and `skein add steps` for [Skein](https://github.com/iRavenIO/Skein). Nothing is built yet: the plan is in `tasks/`.

## Where this fits

Across repositories (order of work, shared rules): see [../AGENTS.md](../AGENTS.md). The core must be at version 0.3.0 first (`../Core/tasks/STATUS.md`, Stage 14, all ticked): this package needs the entry point group `skein.commands`.

## Start here

1. Check that Stage 14 of `../Core/tasks/STATUS.md` is ticked and merged to the core's `main`. If not, stop.
2. Read `README.md`, `docs/commands.md`, `docs/catalog.md`, `docs/layout.md`, `docs/DECISIONS.md`. In the core: `docs/05-steps.md`, `docs/11-config-cli-api.md`, `docs/13-project-structure.md`, `docs/17-settings-and-services.md`, `docs/20-language-0.2.1.md`, `docs/21-run-controls.md`. In the drivers: `docs/files.md`, `docs/model.md`, `docs/search.md`, `docs/providers.md`. The docs are the specification.
3. Read `tasks/README.md` and follow it.
4. Take the first unchecked task in `tasks/STATUS.md`, do it, repeat until all are checked. Then stop.

## The short version of the rules

- One task at a time, in order. Done means its "Done when" commands pass.
- The docs decide. If code and docs disagree, the code is wrong.
- Tests first. Never weaken or delete a test to make it pass.
- No network outside tests marked `live`. `uv` and `git` are called through `skein_tools.runner.Runner`, which tests replace.
- Never write a secret to a file. Never run `uv lock --upgrade`.
- After each task: `make check`, tick it, write `tasks/reports/T<id>.md`. No git: commits are made outside the session.
- Unclear design: the smallest decision that fits the docs, recorded in `docs/DECISIONS.md`.

## Commands

```console
uv sync
make check
uv run pytest -q
uv run pytest -m live -q
```
