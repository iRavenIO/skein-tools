# tests/look

What each command of this package writes. The answers of before the new design are saved here, and a test compares the answers of today with them.

## Contents

| Name | What it is |
|---|---|
| `before/` | One file for each case: the exit status, the output and the error stream, with no terminal, as the commands wrote them before the new design. They are never made again |
| `cases.py` | The cases: every command in its usual states and in its failures, with the files it finds and what `uv` and `docker` answer |
| `capture.py` | Runs a case in a new folder. No program is started and no network is used |
| `play.py` | The process of a case: `skein` with a stand-in for `uv`, `docker` and `git` |
| `save.py` | Writes the answers of all cases into a folder |
| `picture.py` | Runs a case in a made-up terminal of a given width, and gives the lines that a person sees |
| `pictures.py` | Writes what a person sees of each command, in terminals of 40, 80 and 120 columns, into a folder, and a page that says what each picture shows |
| `changes.md` | What is different from `before/`: one row for each change, with its reason |
| `compare.py` | Finds the differences and the row that allows each of them |
| `test_before.py` | Every command has a case, every difference has a row, and the exit statuses are the same |
| `test_person.py` | What a person sees at 80 columns, and that a line wider than a terminal of 40 has only one word, or is a line of a flow |

## Use

See what every command writes now:

```console
uv run python -m tests.look.save /tmp/look
diff -r tests/look/before /tmp/look
```

Make the pictures of [after](after/README.md) again after a change of what a person sees:

```console
uv run python -m tests.look.pictures tests/look/after
```

## Rules

- An output without a terminal changes only with a row in `changes.md` and a rule of the same name in `compare.py`.
- A file in `before/` does not change, but for the name of a person (T5.16). A new case gets its file from the commit before the new design.
- The help of a command is saved too. The core writes it, so no test compares it.

## Test

```console
uv run pytest tests/look -q
```
