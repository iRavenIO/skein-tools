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
│   ├── requirements.py     # build "name[extra] @ git+…@main#subdirectory=…"
│   ├── templates/          # step.py, step_model.py, step_otherwise.py, test_step.py, test_step_otherwise.py, hello.skein, README.md, github.yml, gitlab.yml, Dockerfile, executor_docker.toml, store_s3.toml, tracing_otlp.toml, service.toml (string.Template)
│   ├── init.py             # command: init
│   ├── make.py             # command: make (step)
│   ├── add.py              # command: add (driver, steps)
│   ├── platform.py         # add executor, add store, add tracer
│   ├── service.py          # add service
│   ├── installing.py       # what every form of add does first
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
version = "0.7.0"
requires-python = ">=3.11"
dependencies = ["skein-core>=0.11.0,<2", "tomlkit>=0.13", "PyYAML>=6"]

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
skein = { git = "https://github.com/iRavenIO/Skein", branch = "main" }
```

As in skein-drivers and skein-steps: no source is a path outside the repository (`tests/test_install_sources.py`), and `uv.lock` holds public PyPI and the public iRavenIO repositories only (`tests/test_lock_file.py`). Copy both tests from `../Drivers/tests/`.

Tests:
- Unit tests use `FakeRunner`, which records every command and returns scripted output (for `skein config --json`, a recorded answer of each driver), and a `tmp_path` project. They never call `uv` or `git`.
- The command tests call `skein.cli.main([...])` of the core with the package's entry points installed (the package is installed in its own environment by `uv sync`).
- `tests/test_live.py` (marker `live`): `skein init` in a temporary folder with the real `uv`, then in the project `skein check`, `skein run flows/hello.skein --input name=x` and a flow with a step of `data` and one of `ai` on the fake model pass; `skein add driver model --use anthropic` writes the binding and `.env.example`. Needs the network, not a key.
