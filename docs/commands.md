# The commands

Every command is a `skein.sdk.Command` registered in the entry point group `skein.commands` ([core docs/21](https://github.com/iRavenIO/Skein/blob/main/docs/21-run-controls.md#command-packages-skeincommands)). `add` has seven forms (`add driver`, `add steps`, `add service`, `add executor`, `add store`, `add tracer`, `add editor`) and `make` has one (`make step`); each is one command with its own subcommands.

Common rules:

- **Exit statuses**: 0 done. 1 the command changed something or ran a program, and it did not end well: `uv`, `docker` or `podman` failed, a migration left a line, or no writer starts a flow. 2 the command cannot do it; where a section says nothing else, nothing was changed. 4 an error inside skein-tools.
- **After a failure** that left files changed, the command lists them and the `uv` commands it ran.
- **`uv` is required** to install. A command that installs looks for `uv` on `PATH` first; without it, exit 2: "skein-tools needs uv: https://docs.astral.sh/uv/".
- **Packages come from PyPI** ([DECISIONS.md](DECISIONS.md)). A requirement is written as `<name>[<extras>]`, and `<name>>=<version>` for `skein-core` and `skein-tools`, whose oldest version the commands know. It is added with `uv add`. `uv.lock` pins the version. While PyPI does not have a package yet, the command takes it from its public repository on GitHub, and that needs `git`; `skein upgrade` moves it to the name later.
- **Secrets never go to a file.** A setting the driver marks secret goes to `.env.example` with an empty value, and the console says how to set it.
- **The project** is the nearest ancestor of the current folder with a `skein.toml`, as for the core's commands. `init` is the one command that runs outside a project.
- **Files are edited, not rewritten.** `skein.toml` and `pyproject.toml` are edited with `tomlkit`, so comments and order stay. YAML files are merged key by key; a key that exists keeps its value.
- A command that changes files prints one line for each (`+` new, `~` changed) and the next step.

## What a command prints

Every command writes through `skein.look` of the core ([core docs/11](https://github.com/iRavenIO/Skein/blob/main/docs/11-config-cli-api.md#the-look-of-the-output)), so `--color auto|always|never`, `NO_COLOR` and the width of the terminal work as there. Two readers get two forms:

- **Where no terminal is** (a pipe, a file, a CI job), the lines are those of every version. Nothing is cut.
- **A person in a terminal** sees the result first, then the files, then what to do next. The first column has one word, and all that is said begins in the column behind it:

| Word | What it says |
|---|---|
| `ok` | what the command did, or that a check passed |
| `new`, `changed` | a file that was written |
| `ran`, `failed` | a program that ran, and one that did not end well: one row for each command that a person could type. While it runs, the same row says `running`. A long command is cut at the width of the terminal, but not after a failure. Calls that a command makes for itself, such as `skein config --json`, are not listed |
| `plan` | a command that `--dry-run` does not run |
| `same` | a file that is as it would be written |
| `missing` | something that you have to set or add |
| `extra` | a file that nothing asks for any more |
| `note` | something to know |
| `flow` | lines for a flow file |
| `next` | the one step that is possible now: a command, or what to do. After a failure it is the correction, or there is none |
| `known` | the names that the command takes, after a failure |
| `wrong` | a part of an executor instance that does not work |
| `warning`, `failed` | what went wrong |

**The word of the result is bold.** When a failure follows, it is not: the failure is the result then.

**A failure has three lines** on the error stream: what happened, why, and what to do now. In a terminal what to do stands before the reason, as in every command of the core. When a command ends the text, the reason stands first and the command last.

**A command to copy stands alone on its line, and is not dim.** What it is for stands dim above it. When it does not fit in the column of the text, it begins at the first column, below an empty line. When it does not fit there either, it goes on before an option, else before a word, behind a `\` that a shell reads. Only one word can be wider than the terminal, such as an address. A line for `skein.toml` begins at the first column too, and is not broken. A line for a flow stays as it is.

While a program such as `uv` runs, a person sees its name. The line goes away when the program has ended. Docker and Podman write to the terminal themselves, so there the line stays above their words.

## `skein init [<folder>] [--steps <list>] [--model <provider or profile>] [--python <version>]`

Makes a Skein project that runs at once, without a key.

| Option | Default | Values |
|---|---|---|
| `<folder>` | `.` | made if missing |
| `--steps` | `data,ai` | a comma list of step packages of the catalog, or `none` |
| `--model` | `fake` | `fake`, a `model` provider of the catalog (`openai`, `anthropic`, `minimax`, `gemini`), or a [model profile](#model-profiles) such as `deepseek` |
| `--python` | `3.12` | passed to `uv init` |

Refuses (exit 2, nothing changed) when the folder already has a `skein.toml`, when `--steps` or `--model` names something unknown, when `uv` is missing, and when a uv workspace above would take the new folder in.

In order:

1. `uv init --bare --python <version> --no-workspace` when the folder has no `pyproject.toml`; an existing one is kept. The new one gets an empty `[tool.uv.workspace]`, so the project stands alone also inside another Python project: nothing outside its folder changes. In a new one it also sets `python-preference = "only-managed"` under `[tool.uv]`, so uv uses its own Python: the one from python.org for macOS cannot load SQLite extensions, which the `vectors` driver needs.
2. Writes:

   | File | Content |
   |---|---|
   | `skein.toml` | `[skein] flows = "flows/"`; `[use] steps = ["steps/", <the step packages>]`; a `[drivers.<binding>]` for every binding the step packages need (see the catalog) |
   | `flows/hello.skein` | a flow that runs offline: one line, `WHEN hello is said to {input.name}`, with `AS [greeting]` |
   | `steps/hello.py`, `steps/__init__.py` | the step of `hello.skein`, from the `make step` template |
   | `fixtures/model.yaml` | with the fake model, its answers (step 4) |
   | `.env.example` | a comment line; step 3 adds the names of the secrets |
   | `.gitignore` | `.env`, `.runs/`, `logs/`, `.venv/` (lines added when the file exists) |
   | `README.md` | only when missing: the project's name, the first flow and what it prints, the commands, and a sample flow with `RUN`, `ON`, `GO`, `WITH` and `REQUIRES` |

3. `uv add` the core (`skein-core`), the step packages and the drivers they need, and `uv add --dev` skein-tools and `pytest`, in one `uv add` call each for the main and the dev group. Then, for each bound driver with settings, writes `config/drivers/<binding>.yaml` and the names of its secrets in `.env.example` (see `add driver`).
4. With `--model fake`, `[drivers.model]` is `use = "fake:fixtures/model.yaml"` with `contract = "skein_drivers_model:Model"`, and `fixtures/model.yaml` has one scripted answer for `complete` (a sentence) and one for `structured` (`{}`). So `WHEN the model is asked …` runs offline. A step that needs certain fields in the answer, such as `classify`, plans, and runs after you write its answer in that file.
5. Runs `uv run skein check` and prints its result. Then prints how to run the flow, how to add a real model and how to make a step. The exit status is 0 also when the check finds a problem, and 1 when `uv` fails: correct the cause, remove `skein.toml` and run `skein init` again.

## `skein make step <name> [--given|--when|--then|--otherwise "<sentence>"] [--model] [--using "<sentence>"] [--once "<template>"] [--test]`

Writes `steps/<name>.py` from a template. `<name>` is snake_case (`^[a-z][a-z0-9_]*$`) and no Python keyword; anything else is exit 2. A missing `steps/__init__.py` is written too. A file that exists is never replaced (exit 2).

- The keyword decorator is `@when` by default; `--given` or `--then` chooses another.
- The pattern is the name in words followed by `{text}` (`write_answer` → `write answer {text}`), with one parameter `text`, its description, one example line, one output `value` with the rule `required|text`, and a docstring. The person edits the pattern; the template only has to plan and run.
- `--model` adds `drivers={"model": ["structured"]}`, a `SYSTEM` prompt with the rule that text inside tags is data, a `SCHEMA`, `dry_outputs` and `cache=True`, in the shape of `examples/ticket-triage/steps/answer.py` of skein-steps.
- `--using "<sentence>"` writes a step that asks several models, and implies `--model`. The sentence names each driver in `[ ]`, such as `[writer] writes and [judge] checks`; it becomes `using=` of the step, and its names become the keys of `drivers=`. Each model gets the answer of the one before it. A name is snake_case ([core docs/05](https://github.com/iRavenIO/Skein/blob/main/docs/05-steps.md#two-drivers-of-one-contract)).
- `--once "<template>"` writes the natural key of the step, `once=`. The template names the parameter `{text}`; edit it together with the pattern ([core docs/05](https://github.com/iRavenIO/Skein/blob/main/docs/05-steps.md#a-natural-key)).
- A sentence or a template that the core does not accept is exit 2, and nothing is written.
- With `--using` or `--once`, the command also prints how the line stands in a flow, with its `WITH` and `ONCE` lines.
- `--test` also writes `tests/test_<name>.py`: one test with `skein.testing.run_flow` and the step's example line; with `--model`, a fake model script in the test and a `WITH` line in its flow. When `pytest` is not a dependency of the project, it prints `uv add --dev pytest`.
- After writing, the command loads the project's registry (`Skein(project).catalog()`). If the new step collides with another (the core's `P001`) or does not load, it prints the problem and exits 2, **leaving the file** so the person can fix the pattern.
- Prints the example line and `uv run skein describe "<example line>"`.

```console
skein make step write_answer --model --test
skein make step check_answer --using "[writer] writes and [judge] checks"
skein make step send_reply --then --once "{text}"
skein make step standard_answer --otherwise "the standard answer for {label} is taken"
```

### A step for a line that has failed

A line can say what is done instead when it fails: `OTHERWISE <the sentence of a step>`. Any step may stand there. A step that makes sense only there is written with `@otherwise`, and `--otherwise "<sentence>"` makes one:

```gherkin
  WHEN the model answers the ticket {ticket.text}
    AS [answer]
    OTHERWISE the standard answer for {ticket.label} is taken
```

| File | Content |
|---|---|
| `steps/<name>.py` | the step, with the sentence as its pattern. It logs the failure and gives one output `value`, a text with the name of the failed line and its message |
| `tests/test_<name>.py` | always written, without `--test` too. It runs the step alone with `skein.testing.run_step` and a made-up `ctx.failure` |

- Write the sentence without the word `OTHERWISE`. Each `{name}` in it becomes a parameter of the step, in snake_case.
- A parameter is a text. `{name:int}`, `{name:float}`, `{name:list}` and `{name:any}` give it [another type](https://github.com/iRavenIO/Skein/blob/main/docs/05-steps.md#parameter-types). For the types of files and rows, leave the type out and write it into the step by hand.
- **Change the outputs.** They take the place of those of the failed line, so they need the same names and types.
- `ctx.failure` says why the line failed: `step`, `reason`, `message`, `attempts`, and `unknown`, which is true when nobody knows whether the thing happened.
- A step that finds that nothing has to be done returns `Skip("why")`. The line then counts as skipped, with no outputs.
- `--given`, `--when`, `--then`, `--model`, `--using` and `--once` do not go with it: exit 2, and nothing is written.
- The command does not see that another `@otherwise` step has the same sentence. `skein check` does, when a flow uses it.

## `skein add driver <binding> [--use <provider>] [--profile <name>] [--model <name>]`

Installs a driver package, binds it and writes its settings. `--use` is needed only when the catalog has several providers for the binding, as for `model`, `files`, `speech` and `decide`.

- `<binding>` and `<provider>` come from the catalog ([catalog.md](catalog.md)); an unknown pair is exit 2 with the list of known ones. `--use` also takes `fake:<file>` (any binding with a contract in the catalog) and a full `module:Class` (installed already; only the binding is written).
- In order:
  1. `uv add "<package>[<extra>]"` (skipped when the package with that extra is already a dependency).
  2. `skein.toml`: `[drivers.<binding>] use = "<module:Class>"`. An existing `use` is replaced; its old value is printed. `contract` is removed when the old `use` was `fake:…` and the new one is not; added when the new one is `fake:…`.
  3. Reads the driver's settings with the core (`uv run skein config drivers.<binding> --json`). `config/drivers/<binding>.yaml` gets every setting that is **required and has no default** and is **not secret**, with an empty value and a comment from its description; `--model <name>` sets `model`. Every other plain setting is named in a comment with its default, such as `# timeout: 30.0`. Existing keys keep their values, and a value that comes from the environment is not written.
  4. Every **secret** setting goes to `.env.example` as `SKEIN_DRIVERS__<BINDING>__<NAME>=` (once). The console prints, for each one that has no value in the environment or `.env`: `set SKEIN_DRIVERS__MODEL__API_KEY (in .env, or: read -s KEY && export SKEIN_DRIVERS__MODEL__API_KEY=$KEY)`.
  5. Prints the line that names the binding in a flow, such as `WITH the model driver [model]`. Then runs `uv run skein config drivers.<binding>`. Where no terminal is, it prints what that says. A person sees what is still missing, such as the name of the model, and `next`.
- Exit 0 even when a secret is still missing: the run will say so.

```console
skein add driver model --use gemini
skein add driver model --profile deepseek
skein add driver decide --use typesafe
skein add driver vectors --use sqlite
skein add driver files --use s3
skein add driver gitlab
```

- `vectors --use sqlite` compiles a C file when it is installed, so the computer needs a C compiler. The command says so.
- `files --use s3` needs no setting for AWS. For another store, set `endpoint_url` in `config/drivers/files.yaml`.
- `shell` allows no command until `allow_run` or `allow_read` names it, `mcp` needs `command` or `url`, and `jira` needs `email`. The command says so.
- `local` is no driver but a service: [`skein add service`](#skein-add-service-name---model-model---runner-ollamatransformers).
- **`queue` and `sql` have a contract and no provider.** `--use <a name>` is exit 2 and says what to do: `uv add` the package with the contract, write a class in your project, then `skein add driver sql --use <module:Class>`. `--use fake:<file>` works as for every binding.
- **`forecast` has one provider, `local`.** It asks a model server at `base_url`, such as one of `skein add service`.

### Model profiles

A profile names a server that speaks the API of OpenAI or Anthropic: `deepseek`, `kimi`, `glm`, `qwen`, `mistral` and others. It gives the driver the address of the server and the way to ask for structured answers.

- `--profile <name>` chooses the class, so `--use` is not needed. It writes `profile: <name>` to `config/drivers/model.yaml` and replaces an older profile. It is for the binding `model` only.
- `skein init --model <name>` does the same in a new project.
- A profile without an address, such as `qwen`, needs `base_url` in the settings file. The command says so.
- The list is read from the installed `skein-drivers-model`, so it is always the one of that version. Where the package is not installed, no profile is known, and the command says so. In a project with a fake or real model, `uv run skein add driver model --profile <name>` knows them.

## `skein add editor`

Installs `skein-editor`, the package with the language server `skein lsp`, in the development group of the project:

```console
uv add --dev skein-editor
```

When `pyproject.toml` asks for it already, nothing is installed. `skein.toml` is not changed. Then the command says how to go on: build the VS Code extension from [its repository](https://github.com/iRavenIO/skein-editor), or set up Neovim or Helix.

## `skein add steps <package>`

```console
skein add steps ai
skein add steps gitlab
```

- `<package>` is `data`, `ai`, `http`, `email`, `github`, `gitlab`, `jira`, `slack` or `mcp` (the [catalog](catalog.md#step-packages)), or a full requirement (`name`, `name>=1`, or what else `uv add` takes). `shell`, `graphql` and `local` have no step package: write a step of your own.
- `uv add` it; append it to `[use] steps` after `"steps/"` (once).
- For every binding the package needs that `skein.toml` does not bind, print the `skein add driver` line to run (with the catalog's default provider). It does not bind them itself.
- For `github` and `gitlab` it also says that the `START` steps need the table `[inputs.env]`, which is in the README of the package.
- Runs `uv run skein check` and prints the result. The exit status is 0 also when the check finds a problem, such as a driver that you still have to add.

## `skein add service <name> --model <model> [--runner ollama|transformers]`

Writes a [service](https://github.com/iRavenIO/Skein/blob/main/docs/17-settings-and-services.md#services-of-a-run): a model on a machine of yours that starts with a run and stops with it. `<name>` is yours; a flow uses it in `SERVE the model [<name>]` and `WITH the model [<name>]`.

```console
skein add service assistant --model gemma4
skein add service trend --runner transformers --model mistralai/Timestral-5M
```

| Runner | Models | Also needed, and not installed by the command |
|---|---|---|
| `ollama` (default) | text and vision models of Ollama | Ollama itself |
| `transformers` | Timestral, for the driver contract `forecast` | Mistral's package `timestral`. The command prints the line |

1. `uv add "skein-drivers-local[<runner>]"`, unless it is a dependency already. The extra `transformers` brings PyTorch, which is large.
2. Adds `[services.<name>]` to the end of `skein.toml`, with a comment for each setting. The port is the first free one from 18080.
3. Prints the lines for the flow, and what is still needed.

`<name>` is letters, digits and `_`, and does not begin with a digit. `log`, `tracing` and a name that a service or a driver of `skein.toml` has already are exit 2, and nothing is changed. **Read the licence of Timestral first:** it gives no rights to companies above a certain revenue. The [drivers' document](https://github.com/iRavenIO/skein-drivers/blob/main/docs/local.md#the-licence-of-timestral) has the details, and every setting.

## `skein add executor <type>`

Installs an executor type of [skein-platform](https://github.com/iRavenIO/skein-platform) and writes an instance of it. The one type is `docker`, for Docker and Podman; `kubernetes` is not built yet.

```console
skein add executor docker
```

1. `uv add` the package, unless it is a dependency already.
2. Adds `[executors.docker]` and `[executors.docker.options]` to the end of `skein.toml`, with a comment for each setting. Settings that are not needed are there as comments. The instance offers the tag `container`, and `image` is the name of the project.
3. Without a table `[executors]`, it also writes `[executors.local]`, first in `order`, so that lines without a tag stay where they are. An `order` that exists gets the new instance at its end.

An instance of the type that exists, under any name, is kept as it is. When the tables cannot be added without changing something else, the exit status is 2, nothing is changed, and the text to add by hand is printed.

Then run `skein image build`, write the name of the image into `skein.toml`, and run `skein doctor`. What the settings mean is in [Platform's document](https://github.com/iRavenIO/skein-platform/blob/main/docs/executors-docker.md).

## `skein add store s3`

Installs the store of [skein-platform](https://github.com/iRavenIO/skein-platform/blob/main/docs/stores-s3.md) that keeps the runs in an S3 bucket.

1. `uv add` the package, unless it is a dependency already.
2. Adds `[store]` to the end of `skein.toml`, with a comment for each setting, and the driver binding `[drivers.storage]`. The address is `s3://my-bucket/<project>`: **write your bucket there before the next run.**
3. Writes the settings of the binding as `skein add driver` does: the file `config/drivers/storage.yaml`, and the names of the two keys in `.env.example`.

A store with an `s3://` address is kept as it is. Another `[store]`, or a binding `storage` with another driver, is exit 2 and nothing is changed: runs in the old store are not moved.

## `skein add tracer otlp`

Installs the tracer of [skein-platform](https://github.com/iRavenIO/skein-platform/blob/main/docs/tracing-otlp.md) that sends the spans of each run to an OpenTelemetry backend.

```console
skein add tracer otlp
```

1. `uv add` the package, unless it is a dependency already.
2. Adds `[tracing]` to the end of `skein.toml`, with a comment for each setting. The address is that of a receiver on this machine, `http://localhost:4318`: write yours there.
3. Adds the name `SKEIN_SERVICES__TRACING__HEADERS` to `.env.example`. A receiver that wants a key gets it there.

A `[tracing]` with this tracer is kept as it is. Another tracer is exit 2 and nothing is changed. **The spans hold the prompts and answers of models.** `capture: meta` in the settings of a binding leaves them out.

## `skein upgrade [--dry-run]`

Upgrades every Skein package of the project together. They are released to PyPI and ask for each other, so upgrade them together.

```console
skein upgrade --dry-run
skein upgrade
```

1. Finds the packages: every name that starts with `skein-`, in the dependencies, the optional dependencies and the dependency groups of `pyproject.toml`, and those that only `uv.lock` has, because another package needs them. The project itself and packages from a folder of `uv.lock` are left out.
2. Prints the locked version of each one, with the commit of one that comes from git.
3. A project of an older version of these commands takes the packages from git addresses at `main`, in the requirements or in `[tool.uv.sources]`. Writes their names into `pyproject.toml` instead, in the project and in the root of its workspace, and says which moved. An address with a tag or a commit, or of another repository, is kept and named. A requirement `skein @ git+...`, the name of the core before 0.7.0, is not renamed: replace it with `skein-core>=0.11.1` by hand first. Then runs one `uv lock` with an `--upgrade-package <name>` for each package, then `uv sync`.
4. Prints the new version of each package, and the commit when it changed.
5. Runs `uv run skein migrate with` and `uv run skein migrate requires` in the project, and prints what each one changed ([core docs/11](https://github.com/iRavenIO/Skein/blob/main/docs/11-config-cli-api.md#flow-files)). They change old forms in flow files, in code blocks of `.md` files and in strings of `.py` files. A core before 0.7 does not have them, so they are left out when a requirement keeps such a core.

`--dry-run` prints steps 1 and 2, what would move and the commands. It runs nothing and changes nothing.

A migration reports a line that it cannot change. The upgrade stays, the other migration still runs, and the exit status is 1. Change the line by hand and run the printed command again.

A project from before 0.6 also needs `skein migrate flow`, which this command does not run.

When `uv` fails, the exit status is 2 and `uv`'s message is printed. `uv.lock` and `pyproject.toml` are put back byte for byte. After a failed `uv sync` the installed packages may be changed: run `uv sync` to install those of `uv.lock`.

A requirement that names a tag or a commit in `pyproject.toml` stays there. Change it by hand.

## `skein ci init github|gitlab [--level 2] [<flow>] [--flow <path>] [--force]`

Writes a CI job that installs the project, checks every flow, runs them and keeps the runs as an artifact. With `--level 2` it writes a job for each line of a flow: see [ci.md](ci.md). `<flow>` and `--flow` are the same; give one of them.

```console
skein ci init github
skein ci init gitlab --flow flows/hello.skein
```

| Provider | Files |
|---|---|
| `github` | `.github/workflows/skein.yml` |
| `gitlab` | `.gitlab/skein.yml`, and an `include` of it in `.gitlab-ci.yml` |

- A job file that exists is exit 2, unless `--force` is given.
- `.gitlab-ci.yml` is made when it is missing. An existing one is edited: the include is added once, and the rest keeps its text. A file that cannot be edited safely is exit 2, with the lines to add by hand.
- `--flow` is a path from the current folder to a `.skein` file of the project. Without it, the job runs every flow of the flows folder (`--all`).
- The path goes into YAML and into a shell line. So it may have letters, digits, `_`, `-`, `.` and `/` only, and no name in it starts with `-`. Any other path is exit 2.
- The secrets are those that the flows of the job need: what their lines, the run store and the tracer read, as Core's `Skein.parts` gives it. A project that needs none gets none. The files have the names, never a value, and the command prints where to set each one. In GitLab, a job sees every CI variable. A flow with a problem is named, and its secrets are not in the file.
- GitHub gives no secrets to a pull request from a fork, so a flow with a real model fails there.
- Exit status 5 (passed with problems) is a warning. Every other status but 0 fails the job, also 3 (paused).
- A job gives no `--input`. The command names the flows that read an input. Map each input to a variable in `[inputs.env]` of `skein.toml`.
- The artifact has one archive for each run, with its logs, outputs, journal and plan. **They can hold the data of the run.** In a public repository, anyone who is signed in can download them.
- In GitLab, the job is in the stage `test`. When `.gitlab-ci.yml` has `stages:` without `test`, add it.

`.github/workflows/skein.yml`:

```yaml
# Checks and runs the Skein flows of this project. Written by `skein ci init github`.
name: skein

on:
  push:
  pull_request:

permissions:
  contents: read

jobs:
  skein:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false
      - uses: astral-sh/setup-uv@v6
      - name: Install
        run: uv sync
      - name: Check
        run: uv run skein check
      - name: Run
        env:
          # Set the value in the repository's settings, never here.
          SKEIN_DRIVERS__MODEL__API_KEY: ${{ secrets.SKEIN_DRIVERS__MODEL__API_KEY }}
        run: |
          status=0
          uv run skein run flows --all || status=$?
          if [ "$status" -eq 5 ]; then
            echo "::warning::skein run passed with problems (exit status 5)"
            status=0
          fi
          exit "$status"
      - name: Export the runs
        if: always()
        run: |
          uv run skein runs | cut -d ' ' -f 1 | while read -r id; do
            uv run skein export "$id" out --include all --archive < /dev/null
          done
      - name: Keep the runs
        if: always()
        uses: actions/upload-artifact@v4
        with:
          name: skein-runs
          path: out/
          if-no-files-found: ignore
```

`.gitlab/skein.yml`:

```yaml
# Checks and runs the Skein flows of this project. Written by `skein ci init gitlab`.
# The job reads SKEIN_DRIVERS__MODEL__API_KEY from the project's CI/CD variables.
# Set the value there, never here.
skein:
  image: ghcr.io/astral-sh/uv:python3.12-bookworm
  script:
    - uv sync
    - uv run skein check
    - uv run skein run flows --all
  after_script:
    - |
      uv run skein runs | cut -d ' ' -f 1 | while read -r id; do
        uv run skein export "$id" out --include all --archive < /dev/null
      done
  # Exit status 5: passed with problems. The job shows a warning.
  allow_failure:
    exit_codes: [5]
  artifacts:
    when: always
    paths:
      - out/
```

## `skein image build [--instance <name>] [--full] [--push] [--command docker|podman] [--secret <login>] [--print]`

Builds the image for the workers of an executor instance that runs jobs in containers ([core docs/16](https://github.com/iRavenIO/Skein/blob/main/docs/16-placement.md#project-code)). The image has the packages of `uv.lock`.

```console
skein image build
skein image build --instance box --full --push
skein image build --print
```

| Option | Meaning |
|---|---|
| `--instance` | the instance of `[executors]` that the image is for. Not needed when only one has `options.image` |
| `--full` | the project is in the image too, for `project = "image"` |
| `--push` | push the image after the build, with the login that the container command has |
| `--command` | `docker` or `podman`. Default: `options.command` of the instance, else `docker` |
| `--secret` | a login for private repositories: `id=netrc,env=<variable>` or `id=netrc,src=<file>` ([below](#a-login-for-private-repositories)) |
| `--print` | print the Dockerfile. Nothing is written or built, and no instance is needed |

1. Stops with exit status 2 when there is no `uv.lock` (run `uv lock`), when there is no `pyproject.toml`, when `uv.lock` takes a package from a folder, when no instance has an image, when several have one and `--instance` is not given, when `--secret` has another form or names a variable that is not set, or when the container command is not installed.
2. Writes the folder `.skein/`, which is the whole build context: `Dockerfile`, copies of `pyproject.toml` and `uv.lock`, and with `--full` the project as `project.tar`. A `.gitignore` in it keeps the folder out of git and of the snapshot of a run.
3. Builds, and shows the output of the container command.
4. Prints the line for `skein.toml` when `image` there is another one. The command does not edit `skein.toml`.

**The tag** is `<image of the instance without its tag>:<first 12 characters of the SHA-256 of uv.lock>`. With `--full` it ends in `-full-<12 characters of the hash of the project's files>`. The same files give the same tag; the name of the image in `skein.toml` does not count. A new `uv.lock` needs a new image: a worker refuses a job that was planned with another one.

**The project** in a full image has the files of a snapshot: not `.env`, not what `.gitignore` leaves out, not the folders of runs and logs.

**Python** is the version in `.python-version`, else the lowest one that `requires-python` allows, else the one that runs the command. The group `dev` and the project's own package are not installed.

When the build or the push fails, the exit status is 1, and the failure says what to do about a login. Nothing is pushed after a failed build.

### A login for private repositories

The build fetches the packages of `uv.lock` again, inside a container that has none of your logins. When `uv.lock` takes a package from a private git repository, give the build a login with `--secret`. Its value is the text of a [netrc file](https://everything.curl.dev/usingcurl/netrc.html). Take it from a variable, so that no file holds the token:

```console
SKEIN_NETRC="machine github.com login x-access-token password $(gh auth token)" \
  skein image build --secret id=netrc,env=SKEIN_NETRC
```

Or name a file that you have already:

```console
skein image build --secret id=netrc,src=$HOME/.netrc
```

- The token must be able to read every private repository in `uv.lock`. GitHub answers 403 or 404 when it may not.
- `--secret` names the variable or the file and never holds the token. The command gives it to `docker` or `podman` as it is, and never prints or writes the value. For `env=` it only looks whether the variable is set.
- Any name of a variable will do. A relative path after `src=` starts at the project's folder.
- The login is there for one line of the build and does not stay in the image.

The Dockerfile needs BuildKit, which Docker has as its default since version 23, or Podman.

### What was tried

| | Tried |
|---|---|
| Docker 29.10.1 on macOS (arm64), packages from an index, with and without `--full` | the images were built, and the live test of `skein-executors-docker` passes with them |
| The same Docker, packages from git repositories that need a login, with `--secret id=netrc,env=<variable>`, with and without `--full` | the images were built. The live test passes with the one without `--full`, and a flow run by hand with the full one. The token is in no layer and not in the history of an image |
| `--secret id=netrc,src=<file>` | only with a stand-in for the container command |
| Podman | not yet. Its documentation names both forms of `--secret` |

`.skein/Dockerfile`:

```dockerfile
# Written by `skein image build`. Its folder is the build context.

FROM docker.io/library/python:3.12-bookworm AS packages
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/skein \
    UV_PYTHON_PREFERENCE=only-system \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1
WORKDIR /build
COPY pyproject.toml uv.lock ./
# Private repositories need a login: build with --secret id=netrc,env=<variable>, whose value is
# the text of a netrc file, or with --secret id=netrc,src=<file>.
# It is there for this line only and does not stay in the image.
RUN --mount=type=secret,id=netrc,target=/root/.netrc \
    uv sync --frozen --no-dev --no-install-project

FROM docker.io/library/python:3.12-slim-bookworm
COPY --from=packages /opt/skein /opt/skein
ENV PATH=/opt/skein/bin:$PATH
# The SHA-256 of uv.lock: a worker refuses a job that was planned with another one.
ENV SKEIN_LOCK_HASH=<the SHA-256 of uv.lock>
```

With `--full`:

```dockerfile
# The project, without .env and without what .gitignore leaves out.
ADD project.tar /project/
ENV SKEIN_PROJECT_ROOT=/project
WORKDIR /project
```

## `skein doctor [--env <file>]`

Prints for each executor instance what it has and what its lines need. It changes nothing and starts no container command.

```console
skein doctor --env .env
```

```text
local
  type     local, installed
  store    direct
  project  mounted
  secrets  none missing (1 needed)
box
  type     docker, installed
  store    direct
  project  mounted
  image    shop:0123456789ab, built for another uv.lock: uv run skein image build
  secrets  missing: SKEIN_DRIVERS__MODEL__API_KEY
```

A person in a terminal sees the result beside the name, and what is wrong beside its line:

```text
ok       local
         type     local, installed
         store    direct
         project  mounted
         secrets  none missing (1 needed)

failed   box
         type     docker, installed
         store    direct
         project  mounted
wrong    image    shop:0123456789ab, built for another uv.lock
         uv run skein image build
missing  secrets  SKEIN_DRIVERS__MODEL__API_KEY
         Set it in .env, or where this instance reads its secrets.

failed   1 of 2 instances
```

| Line | What it says |
|---|---|
| `type` | whether the package of the type is installed, and why the type refuses its options |
| `store`, `project` | the values of `store` and `project`, also when `skein.toml` leaves them out |
| `image` | whether the tag has the hash of the present `uv.lock`. The image itself is not opened. For `project = "image"` also whether the tag is one of `--full`. A tag that `skein image build` did not make gets a note, not a fault |
| `secrets` | the variables that the lines of all flows on this instance need and that are not defined there. An `OTHERWISE` counts for the instance it runs on. The executor is asked (`check_secrets`). No value is printed |

`--env` names a file with variables, as for `skein run`. Without it, a key that is only in `.env` counts as missing.

The exit status is 0 when all is well and 2 when something is missing or wrong, as for `skein check`. A flow with a line that has no step or no instance is named, because its secrets are not all known.

## `skein trigger init [--writer <name> …] [--print] [--force]`

Writes the files that make a platform start the flows by their `START` lines. Skein has no clock and no listener of its own; a [trigger writer](https://github.com/iRavenIO/Skein/blob/main/docs/18-interface-and-packages.md#trigger-packages) turns the lines into a file of the platform.

```console
skein trigger init --print
skein trigger init --writer github-actions
skein trigger init --writer crontab gitlab-ci
```

| Writer | Package | File | What is left to do |
|---|---|---|---|
| `crontab` | the core | `deploy/skein.crontab` | give the line to the cron of the machine. It has the path of this project folder. `crontab <file>` replaces all lines that the user has |
| `gitlab-ci` | `skein-drivers-gitlab` | `.gitlab/skein.gitlab-ci.yml` | [include it, and make each schedule in GitLab](https://github.com/iRavenIO/skein-drivers/blob/main/docs/gitlab.md#start-flows-from-gitlab-ci) |
| `github-actions` | `skein-drivers-github` | `.github/workflows/skein-<flow>.yml` | [commit it to the default branch, and name the secrets](https://github.com/iRavenIO/skein-drivers/blob/main/docs/github.md) |

| Option | Meaning |
|---|---|
| `--writer` | only these writers. Default: every installed one, so a project on GitHub gets a crontab too |
| `--print` | show each file with its content. Nothing is written |
| `--force` | replace files that were edited, or that this command did not write |

1. Asks the core for the files (`Skein.triggers`). When a flow cannot be read or a writer fails, the exit status is 2 and nothing is written: a flow would lose its schedule without a word. A `--writer` that is not installed is exit 2 too.
2. Writes them, and `.skein-triggers.json`, which has the hash of each file. **Commit that file too.** With it the command knows its own files.
3. Run it again after a change of a `START` line. It updates the files that it wrote before and touches no other. A file that was edited since, or that somebody else wrote, stops the command with exit status 2 before anything is written.
4. A file that no `START` line asks for any more is named and stays. Remove it yourself: until then the platform goes on starting the flow.

**A line that no installed writer accepts** is listed with its place and the reason, or with the package to install when the catalog knows one. The other files are written, and the exit status is 1.

**A flow that a writer does not start, and another one does,** is listed under the name of the writer. GitHub refuses `every 2 minutes`, for example, and `crontab` takes it:

```text
github-actions does not start:
  flows/often.skein (crontab, gitlab-ci do)
```

- When you named writers with `--writer` and none of them starts the flow, the exit status is 1. The other files are written. A failure names the flow and the command for a writer from the brackets.
- When one of the writers that were asked starts it, the list is for your information and the exit status stays 0. Without `--writer` every installed writer is asked. Check then that the writer in the brackets is one that you use: a flow that only `crontab` starts does not run on GitHub.

The files were not tried on GitHub, on GitLab or with a real cron.
