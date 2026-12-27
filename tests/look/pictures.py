"""`python -m tests.look.pictures <folder>`: what a person sees of each command, in terminals of 40,
80 and 120 columns: `<case>-<width>.ansi` with its colours and `.txt` without, and a
README with a line for each state."""

from __future__ import annotations

import shlex
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tests.look.cases import BY_NAME
from tests.look.picture import picture, plain
from tests.look.save import AT_ONCE

WIDTHS = (40, 80, 120)
# The cases of `cases.py` that have a picture, and what each shows: every command in its states.
PICTURES = {
    "init": "A new project",
    "init-model": "A new project with a real model: its key is missing",
    "init-profile": "A new project with a model profile: its key and its address are missing",
    "init-check": "A new project whose check finds a problem",
    "init-uv-failed": "`uv add` failed, for example without a network",
    "init-again": "The folder is a project already",
    "make": "A new step",
    "make-test": "A new step that asks a model, with its test",
    "make-using": "A new step with two models, each with its role",
    "make-once": "A new step that does its work once for each text",
    "make-otherwise": "A new step for a line that failed",
    "make-problem": "The step is written, and another step module cannot be loaded",
    "make-exists": "The file of the step is there already",
    "add-driver": "A driver in place of a fake one: its key is missing",
    "add-driver-note": "A driver without the setting that was given",
    "add-driver-class": "A driver class of the project: the package with its contract is missing",
    "add-driver-unread": "A warning: the settings of the driver cannot be read",
    "add-driver-uv-failed": "`uv add` failed",
    "add-driver-unknown": "A name that the catalog does not know, and the names that it knows",
    "add-steps": "A step package whose steps need drivers",
    "add-steps-again": "A step package that the project uses already",
    "add-service": "A model on a machine of the project",
    "add-service-by-hand": "`skein.toml` cannot be edited: the lines to copy",
    "add-executor": "An executor that runs lines in containers",
    "add-executor-kept": "The project has such an executor already",
    "add-store": "A store for the runs: its keys are missing",
    "add-store-kept": "The project has the store already",
    "add-tracer": "A tracer",
    "add-tracer-kept": "The project has the tracer already",
    "upgrade": "The packages and the flows are upgraded",
    "upgrade-left": "A line of a flow keeps its old form",
    "upgrade-dry-run": "What an upgrade would run",
    "upgrade-lock-failed": "`uv lock` failed",
    "ci-github": "A CI job for GitHub",
    "ci-gitlab": "A CI job for GitLab, for a flow that reads an input",
    "ci-by-hand": "`.gitlab-ci.yml` cannot be edited: the line to copy",
    "ci-exists": "The file of the job is there already",
    "image": "An image with the packages",
    "image-full": "An image with the packages and the project, pushed",
    "image-print": "The Dockerfile only",
    "image-failed": "The build failed",
    "image-push-failed": "The registry refused the image",
    "image-no-instance": "No executor instance has an image",
    "help-init": "The help of `skein init`",
    "help-make-step": "The help of `skein make step`",
    "help-add-driver": "The help of `skein add driver`",
    "doctor": "Two executor instances that have what they need",
    "doctor-wrong": "Two executor instances with a fault",
    "doctor-type": "An executor type that is not installed",
    "doctor-unread": "A flow with problems",
    "doctor-setting": "Problems in `skein.toml`",
    "trigger": "The files that start the flows",
    "trigger-again": "The files are up to date",
    "trigger-print": "The content of a file only",
    "trigger-nothing": "No flow has a START line",
    "trigger-stale": "Files that no flow asks for any more",
    "trigger-some": "A flow that one of the writers does not start",
    "trigger-none": "A flow that the named writer does not start",
    "trigger-refused": "A START line that no installed writer knows",
    "trigger-edited": "A file that somebody edited",
    "trigger-broken": "A START line that no step fits",
}


README = """\
# The pictures

What a person sees when a command has ended. Each state has six files: `<file>-40`, `<file>-80` and `<file>-120`, the columns of the terminal, each as `.ansi` with its colours and as `.txt` without. How they are made: [the folder above](../README.md).

Do not edit this page: `tests/look/pictures.py` writes it with the pictures.

| File | What it shows | Command |
|---|---|---|
"""  # noqa: E501  a paragraph of a page is one line


def take(name: str, width: int) -> str:
    """The picture. The folder of the run stands as a made-up one, so nothing of a computer is in
    it."""
    with tempfile.TemporaryDirectory(prefix="look-") as folder:
        return picture(BY_NAME[name], Path(folder).resolve(), width)


def contents() -> str:
    """The README of the folder: a line for each state."""
    rows = [
        f"| `{name}` | {what} | `skein {shlex.join(BY_NAME[name].arguments)}` |"
        for name, what in PICTURES.items()
    ]
    return README + "\n".join(rows) + "\n"


def main(target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    (target / "README.md").write_text(contents(), encoding="utf-8")
    wanted = [(name, width) for name in PICTURES for width in WIDTHS]
    with ThreadPoolExecutor(AT_ONCE) as pool:
        texts = pool.map(lambda one: take(*one), wanted)
        for (name, width), text in zip(wanted, texts, strict=True):
            (target / f"{name}-{width}.ansi").write_text(text, encoding="utf-8")
            (target / f"{name}-{width}.txt").write_text(plain(text), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
