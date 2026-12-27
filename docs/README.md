# docs

What the commands do and why. When a document and the code differ, the code is wrong.

| File | What it is |
|---|---|
| [ci.md](ci.md) | `skein ci init --level 2`: a run in parts on GitHub Actions and GitLab CI |
| [commands.md](commands.md) | Every command: its options, what it writes, its messages and exit statuses |
| [catalog.md](catalog.md) | The driver, step and platform packages that the commands know |
| [layout.md](layout.md) | The files of this repository, its dependencies, how its tests work |
| [../wiki/Questions.md](../wiki/Questions.md) | Short answers to the problems that people meet |
| `logo/` | The logo of Skein for a light and for a dark ground |
| [DECISIONS.md](DECISIONS.md) | Questions that came up while building, with the answer and the reason |

A change of a command changes `commands.md` in the same commit. A new driver or step package changes `catalog.md` and `src/skein_tools/catalog.py` together; `tests/test_catalog.py` checks the classes against the installed packages.
