# Changelog

## Unreleased

### Fixed

- `skein init` adds `pytest` as a dev dependency: `uv run pytest` in the new project used a pytest outside it, without skein. `make step --test` says how to add it when it is missing.

### Changed

- `hello.feature` and the feature of a `make step --test` file have their line at the root of the feature, as the 0.2.1 language does; no `SCENARIO: Main`.
- `hello.py` takes `{name}` ("Say hello to a name."); a step from `make step` starts its docstring with a full sentence, which `describe` and the catalog show.

## 0.1.0

The first version. It needs skein 0.3.0 or later (the entry point group `skein.commands`). Not published to PyPI: install it from GitHub (README). The reports are `tasks/reports/T1.*.md`.

### Added

- `skein init [<folder>] [--steps <list>] [--model <provider>] [--python <version>]`: a project that runs at once, without a key (a fake model by default). (T1.4)
- `skein make step <name> [--given|--when|--then] [--model] [--test]`: a project step, and its test, from a template. (T1.3)
- `skein add driver <binding> --use <provider> [--model <name>]`: install a driver, bind it, write its settings; secrets go to `.env.example` only. (T1.5)
- `skein add steps <package>`: install a step package, use it, and name the drivers it still needs. (T1.6)
- The catalog of the iRavenIO packages, requirement strings from GitHub `main`, and edits of `skein.toml`, YAML, `.env.example` and `.gitignore` that keep comments and order. (T1.2)
