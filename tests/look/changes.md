# What is different from `before/`

Each row is one change of an output that is not a terminal, and its reason. `test_before.py` fails on a difference that no row allows, and on a row that no case uses. The exit statuses have no row: they are the same.

| Row | What changed | Why |
|---|---|---|
| `failure` | A failure has three lines: what happened, why, what to do now. It is on the error stream, also where it was in the output. The first line is the sentence of before. | A person gets the reason and the next step, and a script gets an output without failures in it. |
| `copied` | A failure with lines to copy, such as a table for `skein.toml`: its sentence ends before them, and they stand below the three lines. | The three lines are the same everywhere, and the text to copy has nothing else in it. |
| `program` | When `uv` fails, its words come first, then what was changed, then the failure in three lines. The sentence is the one of before, without the colon at its end. | The failure is the last thing in the terminal, where a person looks first. |
| `problem` | A problem that the core found in a step, a flow or `skein.toml` has its place, its code and its three lines, as in `skein check`. After `skein make step` the sentence says which file is written. | The same problem looks the same in every command, and the code finds the rule in docs/20 of the core. |
| `hint` | What to do when an image cannot be built, or when a file of `skein trigger init` was edited, is the second and the third line of the failure. It stood on a line below it. | A failure has the same three parts everywhere. |
| `not-started` | A flow that no writer starts ends `skein trigger init` with a failure in three lines, which names the command that starts it. The lines of before stay above it. The sentence about a flow that no installed writer takes went into the failure. | The command ends with status 1, and now says why and what to do. |
| `editor` | Where a command lists the forms of `skein add`, `editor` is one of them. `skein add editor` itself is new, and its file in `before/` holds its answer of 0.6.0. | The command has a seventh form. |
| `secrets` | `skein ci init` asks for the secrets that the flows need, not always for the key of a model. A project that needs none is told so. | A project without a model was told to set a key that nothing reads. |
| `internal` | The calls of `skein config --json`, which a command makes for itself, are not listed with what ran. | A person did not type them and cannot use what they say. A failure of one is still said. |
| `one-step` | What to do next does not offer a real model to a project that has one. After a check that failed it is the check, once the line is corrected. After `skein trigger init` ends with a failure it is the correction only. | It named steps that were done, or that do not work yet. |
| `alone` | `skein init` runs `uv init` with `--no-workspace`. | Inside another Python project it changed the files of that project, or failed. |
| `core` | The package of the core is called `skein-core`. | The name `skein` on PyPI belongs to another project. |
| `drivers` | The list of the known drivers names every driver package. | `skein add driver` did not know 22 of them. |
| `env` | The lines of a service have `env`, the variables it gets. | The server of `skein-drivers-local` has this setting now. |
| `started` | A command of Skein in an output is the plain `skein ...` when `uv run` did not start the command, and in a job of a CI. | It is as the person can run it, as in the core. |
| `forecast` | `skein add driver` and `skein add steps` name `forecast` with a provider, and not as a contract that needs a class. | `LocalForecast` was there and the catalog did not know it. |
| `moved` | `skein upgrade` says which packages it moves from a git address to PyPI, lists `pyproject.toml` as changed, and after a failure says that it is as it was. | The packages are on PyPI, and a project of an older version takes them from git. |

## In `before/` itself

No test reads this table, because the files have the change too.

| Where | What changed | Why |
|---|---|---|
| Six cases of `skein init`, and the answer of `skein check` in two cases | The name of a person is `Mira`. Nothing else in the files changed. | It was the name of a real person, and another made-up one. |
| `ci-level2` | A new case. Its file holds its answer of 0.7.0. | `skein ci init --level 2` is new. |
| `add-driver-contract`, `add-driver-class` | They use `sql`, not `forecast`, and their files hold today's answers. `add-driver-contract` was `add-driver-forecast`. | `forecast` has a provider now, so it is no contract alone. |
| The case `add-driver-local-plain` | It is new: its file is that of `add-driver-local`. | A command that `uv run` did not start says plain `skein`. |

## In a terminal

What a person in a terminal sees differently from the first form of the new design. None of it is in an output that is not a terminal, so no test reads this table. [test_person.py](test_person.py) tests it.

| View | What changed | Why |
|---|---|---|
| All | One empty line stands between two groups: the secrets, the notes, the lines for a flow. Never two, and none at the end. | Two groups ran into each other, and a warning had two lines above it. |
| All | The word of the result is bold in its colour, but not when a failure follows. | One did not see at once how the command ended. |
| What to do next | What a command is for stands dim above it. The command is plain and alone on its line. | It was bold, with its purpose beside it or below it, so the line could not be copied. |
| Failures | A command inside the first sentence stands in the last line only. | It stood twice, or in the middle of a sentence. |
| Failures | The command to run next stands behind the words that say what it is for, on the same line when it fits. What to do stands above the reason when it is no command. | One form is easier to find than two, and it is still the last line. |
| A program that failed | The whole command is plain, on its own line. | It was dim, or inside the sentence of the failure. |
| `missing`, `warning`, `extra` | What to do is plain. | It looked like a remark. |
| `skein check` with problems, after a command | The problem and what to do are plain, the reason is dim. Each of the closest patterns has a line. | All of it was dim, and the patterns ran into each other. |
| `skein doctor` | The last line says how many instances have a fault. A part with a fault has the word `wrong`. | The view just stopped, and `failed` stood twice for one fault. |
| `skein doctor`, `skein trigger init` with a wrong `skein.toml` | The last line counts the problems. | As in `skein check`. |
| `skein add driver` with an unknown name | The known names stand below the failure, each on its line. | They were one sentence of seven lines, broken inside a name. |
| All | One row for each command that a person could type, with `ran` or `failed`. Calls of the command itself are not listed, and no row says `running` beside the row that follows. | The same command stood twice, internal calls were listed, and a failed one said `ran`. |
| What to do next | One command, and after a failure only the correction. Each is as the command in hand was started, such as with `uv run`. | Three were offered, also what was just done, or what could not work yet. |
| `skein add driver` | What is missing stands as `missing`, with where to write it, in place of the dump of `skein config`. | A missing key was said three times, and a missing name of the model was hidden. |
| Lines to copy | The reason stands before the sentence that names the lines. | The reason stood between the sentence and the lines. |
| A failure that ends with a command | Its sentence begins in lower case. | One form is easier to find. |
| `skein upgrade` | Each migration has its row with the whole command. `--dry-run` says `do it with:`. | One form for a command. |
| Help | Every command says what it does, a value has a word of its own, and no `%(default)s` is left. | The help was unfinished. |
