<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/iRavenIO/skein-tools/main/docs/logo/skein-white.svg">
  <img src="https://raw.githubusercontent.com/iRavenIO/skein-tools/main/docs/logo/skein-ink.svg" alt="Skein" width="168">
</picture>

# skein-tools

Commands that start a project of [Skein](https://github.com/iRavenIO/Skein) and keep it current. Skein is a Python library that turns plain sentences into an AI workflow with models, tools and people in it.

This package is for people who start or maintain such a project. It adds these commands to the `skein` command. The core works without it.

## Install

You need Python 3.11 or newer and [uv](https://docs.astral.sh/uv/). To have `skein init` anywhere:

```console
uv tool install skein-core --with skein-tools
```

Inside a project made by `skein init`, `uv run skein ...` uses the project's own copy, a development dependency. It needs `skein-core` 0.11.1 or newer.

## A first project

No key is needed: the model of a new project is a fake that answers from a file.

```console
skein init demo
cd demo
uv run skein run flows/hello.skein --input name=Mira
```

The run prints, with the time and the folder of your run:

```text
scenario: (root)
line 4: WHEN hello is said to {input.name}
greeting | hello: Mira
line 4: ok in 1.1 s
Run passed (exit status 0)
  path: (root)
  executions: 1, retries: 0
  metrics: none
  folder: demo/.runs/20261227-025207-92f5
```

In a terminal the same run is drawn with colours and fewer lines.

## The commands

Each name below links to its options, the files it writes and its exit statuses.

| Command | What it does |
|---|---|
| [`skein init [folder]`](https://github.com/iRavenIO/skein-tools/blob/main/docs/commands.md#skein-init-folder---steps-list---model-provider-or-profile---python-version) | A project that runs, with the packages it needs |
| [`skein make step <name>`](https://github.com/iRavenIO/skein-tools/blob/main/docs/commands.md#skein-make-step-name---given--when--then--otherwise-sentence---model---using-sentence---once-template---test) | A step from a template; `--model` asks a model, `--otherwise` handles a failed line |
| [`skein add driver <binding>`](https://github.com/iRavenIO/skein-tools/blob/main/docs/commands.md#skein-add-driver-binding---use-provider---profile-name---model-name) | Installs a driver, binds it, writes its settings |
| [`skein add steps <package>`](https://github.com/iRavenIO/skein-tools/blob/main/docs/commands.md#skein-add-steps-package) | Installs a step package and uses it |
| [`skein add editor`](https://github.com/iRavenIO/skein-tools/blob/main/docs/commands.md#skein-add-editor) | Installs the language server for your editor |
| [`skein add service <name>`](https://github.com/iRavenIO/skein-tools/blob/main/docs/commands.md#skein-add-service-name---model-model---runner-ollamatransformers) | A model on your own machine, for the time of a run |
| [`skein add executor docker`](https://github.com/iRavenIO/skein-tools/blob/main/docs/commands.md#skein-add-executor-type) | Runs lines in containers |
| [`skein add store s3`](https://github.com/iRavenIO/skein-tools/blob/main/docs/commands.md#skein-add-store-s3) | Keeps runs in S3 |
| [`skein add tracer otlp`](https://github.com/iRavenIO/skein-tools/blob/main/docs/commands.md#skein-add-tracer-otlp) | Sends traces to a receiver |
| [`skein upgrade`](https://github.com/iRavenIO/skein-tools/blob/main/docs/commands.md#skein-upgrade---dry-run) | Upgrades every Skein package, and the flows |
| [`skein ci init github\|gitlab`](https://github.com/iRavenIO/skein-tools/blob/main/docs/commands.md#skein-ci-init-githubgitlab---level-2-flow---flow-path---force) | A CI job that checks, runs and keeps the runs |
| [`skein image build`](https://github.com/iRavenIO/skein-tools/blob/main/docs/commands.md#skein-image-build---instance-name---full---push---command-dockerpodman---secret-login---print) | An image with the packages of `uv.lock` |
| [`skein doctor`](https://github.com/iRavenIO/skein-tools/blob/main/docs/commands.md#skein-doctor---env-file) | Whether each executor has its type, image and secrets |
| [`skein trigger init`](https://github.com/iRavenIO/skein-tools/blob/main/docs/commands.md#skein-trigger-init---writer-name----print---force) | A crontab or CI jobs from the START lines of the flows |

`skein --help` and `skein <command> --help` list every option.

## Limits

- Python 3.11 or newer. The commands that install packages need `uv`.
- The files of `skein ci init` and `skein trigger init` never ran on GitHub or GitLab.
- `skein image build` never ran with Podman, only with Docker ([what was tried](https://github.com/iRavenIO/skein-tools/blob/main/docs/commands.md#what-was-tried)).
- `skein upgrade` keeps a requirement that names a tag or a commit of a git repository.

## Faults

| You see | What to do |
|---|---|
| `skein-tools needs uv` | [Install uv](https://docs.astral.sh/uv/getting-started/installation/) and run the command again. |
| `no skein.toml here or above` | Go to the folder of the project, or make one with `skein init demo`. |
| `uv add` or `uv lock` fails | Read the message of `uv` above the failure: most often there is no network. Then run the command again. After a failed `skein init`, remove `skein.toml` first. |
| `the workspace of ... takes this folder in` | Add the `exclude` line that the message gives to that `pyproject.toml`. |
| `--use is missing` | The binding has several providers. Name one, as the message shows. |
| `--secret` or a login is refused by `skein image build` | See [a login for private repositories](https://github.com/iRavenIO/skein-tools/blob/main/docs/commands.md#a-login-for-private-repositories). |

## Development

```console
uv sync
make check
uv run pytest -m live -q     # makes a real project with uv from PyPI, in a temporary folder
```

`make check` runs ruff, mypy and the tests. The tests use a fake in place of `uv`, so they need no network.

## What is here

| Path | What it is |
|---|---|
| [src/skein_tools/](https://github.com/iRavenIO/skein-tools/blob/main/src/skein_tools/README.md) | The commands |
| [src/skein_tools/templates/](https://github.com/iRavenIO/skein-tools/blob/main/src/skein_tools/templates/README.md) | The files that the commands write into a project |
| [docs/](https://github.com/iRavenIO/skein-tools/blob/main/docs/README.md) | The specification of each command, the catalog of packages, the decisions, the logo |
| [tests/](https://github.com/iRavenIO/skein-tools/blob/main/tests/README.md) | The tests |
| [CHANGELOG.md](https://github.com/iRavenIO/skein-tools/blob/main/CHANGELOG.md) | What changed in each version |

Read [docs/commands.md](https://github.com/iRavenIO/skein-tools/blob/main/docs/commands.md) next.
For short answers to common problems, see the [questions](https://github.com/iRavenIO/skein-tools/blob/main/wiki/Questions.md).

## License

Apache 2.0.

The iRaven raven mark was drawn for iRaven. © iRaven. It is not covered by the Apache licence of the code.
