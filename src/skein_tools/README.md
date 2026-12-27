# skein_tools

The module of the package `skein-tools`. The core finds its commands through the entry point group `skein.commands` in [pyproject.toml](../../pyproject.toml), and adds them to `skein`.

## The commands

| File | Command |
|---|---|
| [init.py](init.py) | `skein init [<folder>]` |
| [make.py](make.py) | `skein make step <name>` |
| [add.py](add.py) | `skein add driver <binding>`, `skein add steps <package>` and `skein add editor` |
| [service.py](service.py) | `skein add service <name>` |
| [upgrade.py](upgrade.py) | `skein upgrade`, then the migrations of the core |
| [ci.py](ci.py) | `skein ci init github` and `skein ci init gitlab` |
| [ci_flows.py](ci_flows.py) | What `ci init` asks the core about the flows, and the jobs it writes from the answer |
| [platform.py](platform.py) | `skein add executor docker`, `skein add store s3`, `skein add tracer otlp` |
| [doctor.py](doctor.py) | `skein doctor` |
| [image.py](image.py) | `skein image build` |
| [trigger.py](trigger.py) | `skein trigger init` |

## What they share

| File | What it does |
|---|---|
| [catalog.py](catalog.py) | The packages the commands know: name, repository, class, extra |
| [requirements.py](requirements.py) | Writes and reads requirement strings such as `skein-drivers-model[openai]`, and moves a project from git addresses to the names |
| [project.py](project.py) | Finds the project and edits `skein.toml`, YAML, `.env.example` and `.gitignore` without losing comments |
| [settings.py](settings.py) | Asks the core for the settings of a driver and writes those that need a value |
| [installing.py](installing.py) | Finds the project and `uv`, and runs `uv add`, for every form of `skein add` |
| [shown.py](shown.py) | What the commands say: failures, changes, the words of another program, the next step. All through `skein.look` of the core |
| [runner.py](runner.py) | The only place that starts `uv`, `git`, `docker` and `podman`; the tests put a fake in its place |
| [templates/](templates/README.md) | The files that are written into a project |

## Use

```console
skein init demo
cd demo
uv run skein run flows/hello.skein --input name=Mira
```

## Rules

- A command is a class with `help`, `arguments(parser)` and `run(args) -> int`, and a module value `command`.
- What can be refused is refused before the first file is written. A refusal is a `Refusal` with what, why and what to do now: `shown.fail` writes its three lines on standard error, and the exit status is 2.
- A secret never goes into a file. Its name goes into `.env.example`, without a value.
- Only `runner.py` starts another program.
- The module depends on the core, `tomlkit` and `PyYAML`. It does not import a driver or step package.

Tests: `uv run pytest -q` ([tests/](../../tests/README.md)). Specification: [docs/commands.md](../../docs/commands.md).
