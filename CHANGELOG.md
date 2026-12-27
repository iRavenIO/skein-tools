# Changelog

The first public tag of this repository is `0.7.0`. Older versions are listed here without a tag.

## 0.7.4 (27 December 2026)

The first version on PyPI. The tags `0.7.1`, `0.7.2` and `0.7.3` were not published.

### Changed

- The packages come from PyPI. The commands write `<name>[<extras>]`, with `>=<version>` for `skein-core` and `skein-tools`, in place of git addresses. A package that PyPI does not have yet comes from its public repository on GitHub, and `skein upgrade` moves it to its name later.
- `skein upgrade` moves a project that takes the packages from git addresses at `main` to their names, and puts `pyproject.toml` back when `uv` fails. An address with a tag or a commit stays. The core under its old name `skein` becomes `skein-core`.

### Added

- `wiki/` answers the questions that people ask.
- A version tag starts the tests on GitHub, and then publishes the package.

### Fixed

- A command in the list of what ran is quoted as a shell needs it.
- On Python 3.11 `skein ci init` takes the flow behind an option too, as on newer versions.

## 0.7.0 (25 December 2026)

On Skein 0.11.0: the dependency is `skein-core>=0.11.0,<2`, the new name of the package of the core. `skein init` and `skein upgrade` use it.

### Added

- `skein ci init github|gitlab --level 2 [flow]` writes a job for each line of a flow, and one that ends the run ([docs/ci.md](docs/ci.md)). The state goes from job to job as one file.

### Changed

- `skein ci init` writes the secrets that the flows need, and none when they need none. It no longer always writes the key of a model.
- `skein add driver` knows every driver package of Skein, `forecast` too. It names each required setting that has no value once, and no optional one as missing.
- A command in an output can be copied as it stands: with `uv run` when `uv run` started Skein, without it otherwise. What ran stands in one row, and there is one next step.
- `skein <command> --help` says what each command does and names each value.

### Fixed

- `skein init` inside another Python project leaves the files of that project alone. Inside a uv workspace that would take the new folder in, it stops and says which line to add.

## 0.6.0 (24 December 2026)

Never tagged.

The new design, on Skein 0.10.0: the dependency is `skein>=0.10.0,<2`.

### Added

- `skein add editor` installs the language server, `skein-editor`, in the development group of the project and says how to set up the editor.

### Changed

- A person in a terminal sees the result first, then the files, then what to do next, in lined-up columns. Without a terminal the lines are those of 0.5.0, but for the rows of [tests/look/changes.md](tests/look/changes.md).
- A failure has three lines on the error stream: what happened, why, what to do now.
- In a terminal the word of the result is bold, a command to copy stands plain and alone on its line, and one empty line stands between two groups. `skein doctor` ends with the number of instances that have a fault.
- The examples have the made-up name `Mira`.
- While `uv` runs, a person in a terminal sees the name of the command.

- The README that `skein init` writes begins with the first flow and what it prints.
- The README has the logo of Skein, and the output of a real run.

### Fixed

- In a narrow terminal every command to copy has the form of the core: at the first column, and on behind a `\` before an option, else before a word. Lines ran past the end of the terminal. The words of another program are never taken for a command.
- `skein doctor` counts the secrets of an `OTHERWISE`, also at the end of a scenario, for the instance that the `OTHERWISE` runs on. They were asked of the instance of the line above it.
- `skein make step <name> --once` prints `AS [result]` when the name is a keyword, such as `otherwise`. The core refuses `AS [otherwise]`.
- `skein image build` works with that core. Its option `--command` wrote over the name of the command, and the core took it for `skein` alone.

## 0.5.0

A step for the line `OTHERWISE` of Skein 0.10.0. The dependency stays `skein>=0.9.2,<2`: only the new option needs 0.10.0, and it says so. Not published to PyPI: install it from GitHub (README).

### Added

- `skein make step <name> --otherwise "<sentence>"` writes a step with `@otherwise`, for a line that has failed, and a test that runs it with a made-up `ctx.failure`.

### Changed

- The table "What was tried" of `skein image build`: images were built from git repositories that need a login, with `--secret id=netrc,env=<variable>`.

## 0.4.2

`skein trigger init` says which flows a trigger writer does not start. Needs Skein 0.9.2: the dependency is `skein>=0.9.2,<2`. Not published to PyPI: install it from GitHub (README).

### Added

- `skein trigger init` lists, for each writer, the flows that it does not start and the writers that do.

### Changed

- The exit status of `skein trigger init --writer <name>` is 1 when none of the named writers starts a flow that another installed writer does. The files are written as before. It was 0, without a word.

## 0.4.1

A project that `skein init` makes with its default step packages runs: Steps 0.4.0 is on interface 1. A project made with `--steps none` in the meantime can take them now, `skein add steps data` and `skein add steps ai`. Not published to PyPI: install it from GitHub (README).

### Fixed

- The fake model of a new project answers `complete`, so `WHEN the model is asked …` runs offline. Before, the line failed with "missing 1 required positional argument: 'data'". In a project from before, add `data: null` under `complete:` in `fixtures/model.yaml`.

## 0.4.0

New commands for images, triggers, services and the packages of skein-platform, and the drivers of development tools. Needs Skein 0.9 and its interface 1: the dependency is `skein>=0.9,<2`. Not published to PyPI: install it from GitHub (README).

### Known limits

- `skein trigger init` does not list a line that one trigger writer refuses and another accepts. It does since 0.4.2.
- The files of `skein trigger init` and `skein ci init` were not tried on GitHub or GitLab.
- Kubernetes is postponed: there is no executor and no CronJob writer for it.

### Added

- `skein trigger init` writes a crontab, GitLab CI jobs or GitHub workflows from the `START` lines of the flows, with the trigger writers that are installed. It keeps files that were edited or are not its own.
- `skein image build` writes a Dockerfile from `uv.lock` and builds the image of an executor instance. Its tag has the hash of `uv.lock`; with `--full` the project is in it.
- `skein image build --secret id=netrc,env=<variable>` gives the build a login for private repositories without a file; `src=<file>` works too.
- `skein add executor docker` and `skein add store s3` install the packages of skein-platform and write their tables in `skein.toml`.
- `skein add tracer otlp` installs the tracer of skein-platform and writes `[tracing]`.
- `skein add driver` knows `http`, `graphql`, `shell`, `email`, `github`, `gitlab`, `jira`, `slack` and `mcp`. `--use` is not needed when a binding has one provider.
- `skein add steps` and `skein init --steps` know `http`, `email`, `github`, `gitlab`, `jira`, `slack` and `mcp`.
- `skein add service <name> --model <model>` writes a service that runs a model on your own machine, with Ollama or, for Timestral, `transformers`.
- `skein doctor` prints for each executor instance whether its type is installed, whether its image fits `uv.lock`, and which secrets are missing.
- `skein make step --using "<sentence>"` writes a step that asks several models, and `--once "<template>"` a step with a natural key.
- `skein upgrade` runs `skein migrate with` and `skein migrate requires` after the upgrade and prints what they changed. The exit status is 1 when a line has to be changed by hand.
- `skein add driver` prints the `WITH` line of the binding. The `README.md` of a new project shows a flow with `RUN`, `ON`, `GO`, `WITH` and `REQUIRES`.

### Changed

- The settings file of a driver names every setting: those with a default as comments.
- The test of `make step --model --test` names its model: `WITH the model driver [model]`.

## 0.3.0

Needs Skein 0.6.

### Changed

- `skein init` writes `flows/hello.skein`, which starts with `FLOW:`, and `[skein] flows = "flows/"`.
- `skein ci init --flow` replaces `--feature`. A CI job runs `skein run flows --all`.
- `skein make step --test` writes a test with `run_flow`.

A project from before: `skein migrate flow`. It changes a CI file that `skein ci init` wrote too.

## 0.2.1

- `skein init` sets `python-preference = "only-managed"` under `[tool.uv]` of a new project, so that uv uses its own Python. The Python from python.org for macOS cannot load SQLite extensions.

## 0.2.0

Not published to PyPI: install it from GitHub (README).

### Added

- `skein upgrade [--dry-run]`: upgrades every Skein package of a project with one `uv lock`, then `uv sync`. When `uv` fails, `uv.lock` is put back.
- `skein ci init github|gitlab [--feature <path>] [--force]`: a CI job that checks the features, runs them and keeps the runs as an artifact. No secret value is written.
- The catalog has `model --use gemini`, `decide` (`typesafe`, `openrouter`, `perplexity`, `openai`), `vectors --use sqlite` and `files --use s3`.
- `skein add driver model --profile <name>` and `skein init --model <name>` take a model profile, such as `deepseek`. The list comes from the installed `skein-drivers-model`.
- `skein add driver forecast` says how to bring your own class: the package has a contract and no provider.

### Fixed

- `skein init` adds `pytest` as a dev dependency: `uv run pytest` in the new project used a pytest outside it, without skein. `make step --test` says how to add it when it is missing.

### Changed

- It needs skein 0.5.8 or later. `skein init` writes `features/hello.skein`, and the test of `make step --test` writes a `.skein` file: the core reads no `.feature` file any more.
- `skein add steps ai` also names the drivers `decide`, `forecast` and `vectors`, with the steps that need them.
- `hello.feature` and the feature of a `make step --test` file have their line at the root of the feature, as the 0.2.1 language does; no `SCENARIO: Main`.
- `hello.py` takes `{name}` ("Say hello to a name."); a step from `make step` starts its docstring with a full sentence, which `describe` and the catalog show.

## 0.1.0

The first version. It needs skein 0.3.0 or later (the entry point group `skein.commands`). Not published to PyPI: install it from GitHub (README).

### Added

- `skein init [<folder>] [--steps <list>] [--model <provider>] [--python <version>]`: a project that runs at once, without a key (a fake model by default).
- `skein make step <name> [--given|--when|--then] [--model] [--test]`: a project step, and its test, from a template.
- `skein add driver <binding> --use <provider> [--model <name>]`: install a driver, bind it, write its settings; secrets go to `.env.example` only.
- `skein add steps <package>`: install a step package, use it, and name the drivers it still needs.
- The catalog of the iRavenIO packages, requirement strings from GitHub `main`, and edits of `skein.toml`, YAML, `.env.example` and `.gitignore` that keep comments and order.
