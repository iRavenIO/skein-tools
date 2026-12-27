<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/logo/skein-white.svg">
  <img src="docs/logo/skein-ink.svg" alt="Skein" width="168">
</picture>

# skein-tools

Commands that set up a [Skein](https://github.com/iRavenIO/Skein) project and keep it current.

```console
skein init demo
```

```text
ok       made the project demo

new      skein.toml
new      flows/hello.skein
new      steps/__init__.py
new      steps/hello.py
new      fixtures/model.yaml
new      .gitignore
new      README.md
new      .env.example
new      config/drivers/files.yaml
new      config/drivers/search.yaml
ran      uv init --bare --python 3.12 --no-workspace
ran      uv add skein-core @ git+https://github.com/iRavenIO/Skein@main…
ran      uv add --dev skein-tools @ git+https://github.com/iRavenIO/skein-tools…

ok       skein check: no problems

next     cd demo
         uv run skein run flows/hello.skein --input name=Mira
```

Skein runs AI and data pipelines that are written as plain-language flow files. This package is for people who start or maintain such a project. The core works without it.

## The commands

```console
skein init support-triage --model anthropic     # a project that runs, with the packages it needs
skein make step write_answer --model             # a project step from a template
skein make step no_answer --otherwise "no answer is given"   # what is done when a line fails; needs Skein 0.10
skein add driver model --use anthropic           # install a driver, bind it, write its settings
skein add steps gitlab                           # install a step package and use it
skein add editor                                 # completion and help in your editor
skein add service assistant --model gemma4       # a model on your own machine, for the time of a run
skein upgrade                                    # upgrade every Skein package, and the flows
skein ci init github                             # a CI job that checks, runs and keeps the runs
skein ci init gitlab --level 2                   # the same as a job for each line of a flow (docs/ci.md)
skein trigger init                               # a crontab or CI jobs from the START lines of the flows
skein add executor docker                        # run lines in containers; also: add store s3, add tracer otlp
skein image build                                # an image with the packages of uv.lock, for containers
skein doctor                                     # whether each executor has its type, image and secrets
```

The package adds them to the `skein` command through the core's entry point group `skein.commands` ([core docs/21](https://github.com/iRavenIO/Skein/blob/main/docs/21-run-controls.md#command-packages-skeincommands)). The specification is [docs/commands.md](docs/commands.md).

## Install

You need Python 3.11 or newer, [uv](https://docs.astral.sh/uv/) and `git`.

Once, for `skein init` anywhere:

```console
uv tool install --from "git+https://github.com/iRavenIO/Skein@main" \
                --with "git+https://github.com/iRavenIO/skein-tools@main" skein
```

Inside a project made by `skein init`, `uv run skein ...` uses the project's own copy (a dev dependency).

It needs Skein 0.11.0 or newer. In a project with older packages, `uv run skein upgrade` brings the new ones.

## Development

```console
uv sync
make check
uv run pytest -m live -q     # runs uv and git against GitHub in a temporary folder
```

`make check` runs ruff, mypy and the tests. The tests use a fake in place of `uv` and `git`, so they need no network.

What was not tried: the files that `skein ci init` and `skein trigger init` write never ran on GitHub or GitLab, and `skein image build` never ran with Podman, only with Docker ([what was tried](docs/commands.md#what-was-tried)).

## What is here

| Path | What it is |
|---|---|
| [src/skein_tools/](src/skein_tools/README.md) | The commands |
| [src/skein_tools/templates/](src/skein_tools/templates/README.md) | The files that the commands write into a project |
| [docs/](docs/README.md) | The specification of each command, the catalog of packages, the decisions, the logo |
| [tests/](tests/README.md) | The tests |
| [CHANGELOG.md](CHANGELOG.md) | What changed in each version |

Read [docs/commands.md](docs/commands.md) next.

## License

Apache 2.0.
