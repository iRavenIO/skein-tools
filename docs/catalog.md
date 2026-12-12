# The catalog

skein-tools knows these packages. The catalog is data in `src/skein_tools/catalog.py`; a test checks every class path against the installed packages, so a rename in skein-drivers fails here.

## Repositories

| Key | Repository | Subdirectory |
|---|---|---|
| core | `https://github.com/iRavenIO/Skein` | — |
| drivers | `https://github.com/iRavenIO/skein-drivers` | `packages/<name>` |
| steps | `https://github.com/iRavenIO/skein-steps` | `packages/<name>` |
| tools | `https://github.com/iRavenIO/skein-tools` | — |

## Drivers

| Binding | Provider | Package | Extra | `use` |
|---|---|---|---|---|
| `files` | `local` (default) | `skein-drivers-files` | — | `skein_drivers_files:LocalFiles` |
| `search` | `local` (default) | `skein-drivers-search` | — | `skein_drivers_search.local:LocalSearch` |
| `model` | `openai` | `skein-drivers-model` | `openai` | `skein_drivers_model.openai:OpenAIModel` |
| `model` | `anthropic` | `skein-drivers-model` | `anthropic` | `skein_drivers_model.anthropic:AnthropicModel` |
| `model` | `minimax` | `skein-drivers-model` | `minimax` | `skein_drivers_model.minimax:MiniMaxModel` |
| `speech` | `openai` | `skein-drivers-model` | `openai` | `skein_drivers_model.openai:OpenAISpeech` |
| `speech` | `minimax` | `skein-drivers-model` | `minimax` | `skein_drivers_model.minimax:MiniMaxSpeech` |

Contracts, for `fake:` bindings: `files` → `skein_drivers_files:Files`, `search` → `skein_drivers_search:Search`, `model` → `skein_drivers_model:Model`, `speech` → `skein_drivers_model:Speech` (check each against the packages' entry points `skein.drivers`; fix the table here if one differs).

The default `model` provider for hints is `anthropic`; with `--model fake`, init binds a fake.

## Step packages

| Key | Package | Needs the bindings |
|---|---|---|
| `data` | `skein-steps-data` | `files` |
| `ai` | `skein-steps-ai` | `files`, `model`, `search` (and `speech` for `transcribe` and `speak`, which init does not bind) |

The "needs" column is read from the packages' steps when they are installed (`skein catalog --format json`, the drivers each step declares); the table is the fallback before installation, and a test checks that the two agree.
