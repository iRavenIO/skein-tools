# Layout

```text
skein-tools/
├── pyproject.toml          # package skein-tools, module skein_tools; entry points skein.commands
├── Makefile                # make check: ruff, ruff format --check, mypy --strict, pytest
├── src/skein_tools/
│   ├── __init__.py         # __version__
│   ├── catalog.py          # docs/catalog.md as data
│   ├── runner.py           # Runner: runs uv, git, docker and podman; FakeRunner for tests
│   ├── project.py          # find the project; edit skein.toml, pyproject.toml, YAML, .env.example, .gitignore
│   ├── shown.py            # what the commands say, through skein.look of the core
│   ├── requirements.py     # build "name[extra]>=version"; move old git addresses
│   ├── templates/          # step.py, step_model.py, step_otherwise.py, test_step.py, test_step_otherwise.py, hello.skein, README.md, github.yml, gitlab.yml, Dockerfile, executor_docker.toml, store_s3.toml, tracing_otlp.toml, service.toml, model.yaml, Dockerfile.full (string.Template)
│   ├── init.py             # command: init
│   ├── make.py             # command: make (step)
│   ├── add.py              # command: add (driver, steps, editor)
│   ├── platform.py         # add executor, add store, add tracer
│   ├── service.py          # add service
│   ├── installing.py       # what every form of add does first
│   ├── settings.py         # reads the settings of a driver and writes its file
│   ├── upgrade.py          # command: upgrade
│   ├── ci.py               # command: ci (init)
│   ├── ci_flows.py         # the jobs that ci init writes
│   ├── image.py            # command: image (build)
│   ├── doctor.py           # command: doctor
│   └── trigger.py          # command: trigger (init)
└── tests/
```

`pyproject.toml`:

```toml
[project]
name = "skein-tools"
version = "0.7.3"
requires-python = ">=3.11"
dependencies = ["skein-core>=0.11.1,<2", "tomlkit>=0.13", "PyYAML>=6"]

[project.entry-points."skein.commands"]
init = "skein_tools.init:command"
make = "skein_tools.make:command"
add = "skein_tools.add:command"
upgrade = "skein_tools.upgrade:command"
ci = "skein_tools.ci:command"
image = "skein_tools.image:command"
doctor = "skein_tools.doctor:command"
trigger = "skein_tools.trigger:command"

[tool.uv.sources]
skein-core = { git = "https://github.com/iRavenIO/Skein", branch = "main" }
```

The source is for the environment of this repository only; the released package asks for `skein-core` from PyPI. No source is a path outside the repository (`tests/test_install_sources.py`), and `uv.lock` holds public PyPI and the public iRavenIO repositories only (`tests/test_lock_file.py`).

Tests:
- Unit tests use `FakeRunner`, which records every command and returns scripted output (for `skein config --json`, a recorded answer of each driver), and a `tmp_path` project. They never call `uv` or `git`.
- The command tests call `skein.cli.main([...])` of the core with the package's entry points installed (the package is installed in its own environment by `uv sync`).
- `tests/test_live.py` (marker `live`): `skein init` in a temporary folder with the real `uv`, then in the project `skein check`, `skein run flows/hello.skein --input name=x` and a flow with a step of `data` and one of `ai` on the fake model pass; `skein add driver model --use anthropic` writes the binding and `.env.example`. Needs the network, not a key.
