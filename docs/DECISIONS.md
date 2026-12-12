# Decisions

| Question | Decision | Where |
|---|---|---|
| "Always the latest version": from tags or from `main`? | From `main` of each iRavenIO repository, pinned by the project's `uv.lock`. The packages' own sources point at `main` (skein-drivers and skein-steps, `fix/github-install`); uv refuses two different references for one package ("conflicting URLs"), so a project that asked for a tag of the core while skein-steps asks for `main` cannot resolve (tested: `skein @ …@v0.2.0` plus `skein-steps-data` from `main` fails; the same commit as `main` works). Tags stay for people and changelogs. `main` must therefore always pass `make check` in every repository. | plan |
| An `upgrade` command? | Not in 0.1.0. `uv lock --upgrade` does it; skein-tools never runs it. | plan |
| How does `skein init` exist before a project exists? | The core and skein-tools are installed once as a uv tool (README). Inside a project, skein-tools is also a dev dependency, so `uv run skein make …` uses the project's copy. | plan |
| Which `speech` provider do the hints name? (T1.2) | `openai`, the first `speech` row of the catalog; the catalog names a default only for `model` (`anthropic`), and `files` and `search` have one provider each (`local`). `catalog.default_driver(binding)` gives it. | T1.2 |
| The contract paths of the catalog (`skein_drivers_files:Files`) differ from the paths of the entry points `skein.drivers` (`skein_drivers_files.contract:Files`). Fix the table? (T1.2) | No: the packages re-export each contract at the top, and a test checks that both paths give the same class. The shorter path is the one `skein-steps`' example writes. | T1.2 |
| How is an empty YAML setting written? (T1.2) | `key:` (null), not `key: ""`. The core reads null in a required setting as C005 with the hint "Write a <type> for <key>", so the run says what is missing; an empty string would pass as a value. | T1.2 |
| How do the commands get the runner? (T1.2) | `skein_tools.runner.get()` returns the module's `RUNNER` (a `SubprocessRunner`); tests replace `RUNNER` with a `FakeRunner`. `Runner.which` finds `uv`, so tests can say it is missing. | T1.2 |
