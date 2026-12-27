# tests

```console
uv run pytest -q              # no network
uv run pytest -m live -q      # makes a real project with uv from PyPI; needs the network, no key
```

| File | What it tests |
|---|---|
| `test_init.py`, `test_make.py`, `test_add_driver.py`, `test_add_steps.py`, `test_upgrade.py`, `test_ci_init.py`, `test_image_build.py`, `test_doctor.py`, `test_trigger_init.py` | One command each |
| `test_ci_parts.py`, `test_ci_proof.py`, `ci_sim.py`, `ci_project.py` | `ci init --level 2`: the jobs that are written, and their commands run in fresh copies of a small project |
| `test_make_otherwise.py` | `skein make step --otherwise`, with a stand-in for what the core brings |
| `test_otherwise_real.py` | The step that `--otherwise` writes, on the core itself: its own test, a flow, and what `skein check` refuses |
| `test_add_wave1.py`, `test_add_service.py` | The drivers of development tools, their step packages, and `skein add service` |
| `test_add_platform.py` | `skein add executor`, `add store` and `add tracer` |
| `test_catalog.py`, `test_requirements.py`, `test_project.py`, `test_runner.py` | The modules the commands share |
| `test_shown.py` | How a command says something, without a terminal and to a person |
| `test_commands_load.py` | The core finds the commands |
| `test_readme.py` | The commands in the root README exist |
| `test_install_sources.py`, `test_lock_file.py` | The environment of this repository takes packages from public PyPI and public repositories, never from a folder |
| `test_live.py` | A real project, start to end |
| `conftest.py` | The fake runner and a project in a temporary folder |
| `golden/` | The Dockerfiles that `skein image build` must write |
| [`look/`](look/README.md) | What each command writes in each of its states, when it was first recorded and today |
| `answers/` | Recorded output of `skein config --json`, one file per older driver; for the others a function asks the installed package |

The commands run through `skein.cli.main([...])`, as a user runs them. A fake takes the place of `uv`, `git`, `docker` and `podman` and records what was asked. Not tested: the CI files on GitHub or GitLab, and a real build of an image.
