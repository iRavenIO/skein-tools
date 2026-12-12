# The commands

Every command is a `skein.sdk.Command` registered in the entry point group `skein.commands` ([core docs/21](https://github.com/iRavenIO/Skein/blob/main/docs/21-run-controls.md#command-packages-skeincommands)). `add` has two forms (`add driver`, `add steps`) and `make` has one (`make step`); each is one command with its own subcommands.

Common rules:

- **Exit statuses** are the core's: 0 done, 2 the command cannot do it (nothing was changed), 4 an error inside skein-tools. A command that fails after it changed files prints every file it changed and every `uv` command it ran.
- **`uv` is required.** Every command that installs looks for `uv` on `PATH` first; without it, exit 2: "skein-tools needs uv: https://docs.astral.sh/uv/".
- **Packages come from GitHub, from `main`** ([DECISIONS.md](DECISIONS.md)). A requirement is written `"<name>[<extras>] @ git+https://github.com/iRavenIO/<repo>@main[#subdirectory=<dir>]"` and added with `uv add`. `uv.lock` pins the commit; nothing here upgrades it.
- **Secrets never go to a file.** A setting the driver marks secret goes to `.env.example` with an empty value, and the console says how to set it.
- **The project** is the nearest ancestor of the current folder with a `skein.toml`, as for the core's commands. `init` is the one command that runs outside a project.
- **Files are edited, not rewritten.** `skein.toml` and `pyproject.toml` are edited with `tomlkit`, so comments and order stay. YAML files are merged key by key; a key that exists keeps its value.
- Every command ends by printing what it changed (one line per file, `+` new, `~` changed) and the next command to run.

## `skein init [<folder>] [--steps <list>] [--model <provider>] [--python <version>]`

Makes a Skein project that runs at once, without a key.

| Option | Default | Values |
|---|---|---|
| `<folder>` | `.` | made if missing |
| `--steps` | `data,ai` | a comma list of step packages of the catalog, or `none` |
| `--model` | `fake` | `fake`, or a `model` provider of the catalog: `openai`, `anthropic`, `minimax` |
| `--python` | `3.12` | passed to `uv init` |

Refuses (exit 2, nothing changed) when the folder already has a `skein.toml`.

In order:

1. `uv init --bare --python <version>` when the folder has no `pyproject.toml`; an existing one is kept.
2. Writes:

   | File | Content |
   |---|---|
   | `skein.toml` | `[skein] features = "features/"`; `[use] steps = ["steps/", <the step packages>]`; a `[drivers.<binding>]` for every binding the step packages need (see the catalog) |
   | `features/hello.feature` | a feature that runs offline: one line, `WHEN hello is said to {input.name}`, with `AS [greeting]` |
   | `steps/hello.py` | the step of `hello.feature`, from the `make step` template |
   | `config/drivers/` | one YAML file per bound driver with settings (see `add driver`) |
   | `.env.example` | the secret settings of the bound drivers, empty |
   | `.gitignore` | `.env`, `.runs/`, `logs/`, `.venv/` (lines added when the file exists) |
   | `README.md` | only when missing: the project's name and the commands below |

3. `uv add` the core (`skein`), the step packages and the drivers they need, and `uv add --dev` skein-tools and `pytest`, in one `uv add` call each for the main and the dev group.
4. With `--model fake`, `[drivers.model]` is `use = "fake:fixtures/model.yaml"` with `contract = "skein_drivers_model:Model"`, and `fixtures/model.yaml` has one scripted answer, so the features of the step packages plan and run offline.
5. Runs `uv run skein check` and prints its result. Then prints:

   ```text
   uv run skein run features/hello.feature --input name=Kousha
   uv run skein add driver model --use anthropic     # a real model
   uv run skein make step <name>                     # a step of your own
   ```

## `skein make step <name> [--given|--when|--then] [--model] [--test]`

Writes `steps/<name>.py` from a template. `<name>` is snake_case (`^[a-z][a-z0-9_]*$`); anything else is exit 2. A file that exists is never replaced (exit 2).

- The keyword decorator is `@when` by default; `--given` or `--then` chooses another.
- The pattern is the name in words followed by `{text}` (`write_answer` → `write answer {text}`), with one parameter `text`, its description, one example line, one output `value` with the rule `required|text`, and a docstring. The person edits the pattern; the template only has to plan and run.
- `--model` adds `drivers={"model": ["structured"]}`, a `SYSTEM` prompt with the rule that text inside tags is data, a `SCHEMA`, `dry_outputs` and `cache=True`, in the shape of `examples/ticket-triage/steps/answer.py` of skein-steps.
- `--test` also writes `tests/test_<name>.py`: one test with `skein.testing.run_feature` and the step's example line; with `--model`, a fake model script in the test. When `pytest` is not a dependency of the project, it prints `uv add --dev pytest`.
- After writing, the command loads the project's registry (`Skein(project).catalog()`). If the new step collides with another (the core's `P001`) or does not load, it prints the problem and exits 2, **leaving the file** so the person can fix the pattern.
- Prints the example line and `uv run skein describe "<example line>"`.

## `skein add driver <binding> --use <provider> [--model <name>]`

Installs a driver package, binds it and writes its settings.

- `<binding>` and `<provider>` come from the catalog ([catalog.md](catalog.md)); an unknown pair is exit 2 with the list of known ones. `--use` also takes `fake:<file>` (any binding with a contract in the catalog) and a full `module:Class` (installed already; only the binding is written).
- In order:
  1. `uv add "<package>[<extra>] @ git+…@main#subdirectory=…"` (skipped when the package with that extra is already a dependency).
  2. `skein.toml`: `[drivers.<binding>] use = "<module:Class>"`. An existing `use` is replaced; its old value is printed. `contract` is removed when the old `use` was `fake:…` and the new one is not; added when the new one is `fake:…`.
  3. Reads the driver's settings with the core (`uv run skein config drivers.<binding> --json`). `config/drivers/<binding>.yaml` gets every setting that is **required and has no default** and is **not secret**, with an empty value and a comment from its description; `--model <name>` sets `model`. Existing keys keep their values.
  4. Every **secret** setting goes to `.env.example` as `SKEIN_DRIVERS__<BINDING>__<NAME>=` (once). The console prints, for each one that has no value in the environment or `.env`: `set SKEIN_DRIVERS__MODEL__API_KEY (in .env, or: read -s KEY && export SKEIN_DRIVERS__MODEL__API_KEY=$KEY)`.
  5. Runs `uv run skein config drivers.<binding>` and prints it.
- Exit 0 even when a secret is still missing: the run will say so.

## `skein add steps <package>`

- `<package>` is `data` or `ai` (the catalog), or a full requirement (`name @ git+…`, `name>=1`).
- `uv add` it; append it to `[use] steps` after `"steps/"` (once).
- For every binding the package needs that `skein.toml` does not bind, print the `skein add driver` line to run (with the catalog's default provider). It does not bind them itself.
- Runs `uv run skein check`.
