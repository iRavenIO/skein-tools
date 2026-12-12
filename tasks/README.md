# Tasks

The working rules of the core apply unchanged: read `../Core/tasks/README.md`, sections "Order", "What done means", "The docs are the specification", "When something is unclear or wrong", "Tests". Differences:

- The specification is `docs/` of this repository, plus the core's `docs/` for projects, settings and commands (`05`, `11`, `13`, `17`, `20`, `21`).
- Before the first task, the core's Stage 14 must be ticked and on its `main`: `uv run --directory ../Core skein --version` prints `skein 0.3.0 (interface 0)`.
- A change the core needs is made in `../Core` (its own test, its own decision row); a change a driver or step package needs, in `../Drivers` or `../Steps`. Never patch them from here.
- Every task adds tests first; a command's test runs it through `skein.cli.main` with `FakeRunner`.
- After each task: `make check`, tick it in `STATUS.md`, write `reports/T<id>.md` (what was built, decisions, anything left open).
