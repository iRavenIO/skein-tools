"""Run one case in a new folder, with no terminal. A stand-in takes the place of `uv`, `docker` and
`git`, so nothing is installed and no network is used."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from skein_tools.runner import Completed, FakeRunner

ROOT = Path(__file__).parents[2]
# What the shell of the developer or a CI job may set, and what would change an output.
UNSET = (
    "CI", "GITHUB_ACTIONS", "GITLAB_CI", "NO_COLOR", "FORCE_COLOR", "CLICOLOR_FORCE", "TERM",
    "COLUMNS", "LINES", "PYTHON_COLORS", "UV_RUN_RECURSION_DEPTH",
)  # fmt: skip
UV = "/usr/local/bin/uv"
DOCKER = "/usr/local/bin/docker"
# In a picture, the folder of the run stands as this one, so that it has the same length on every
# computer. `FOLDER` tells a command which folder that is, so that it is replaced before its text is
# broken into lines.
HOME = "/home/mira"
FOLDER = "LOOK_FOLDER"


@dataclass(frozen=True)
class Case:
    """A command, the files it finds, and what the programs that it starts answer."""

    name: str
    arguments: tuple[str, ...]
    files: Mapping[str, str] = field(default_factory=dict)
    answers: Mapping[Any, Completed] = field(default_factory=dict)
    found: Mapping[str, str] = field(default_factory=lambda: {"uv": UV, "docker": DOCKER})
    lock: str = ""  # what `uv lock` writes
    env: Mapping[str, str] = field(default_factory=dict)
    before: tuple[tuple[str, ...], ...] = ()  # commands that run first
    then: Mapping[str, str | None] = field(default_factory=dict)  # files after them; None: removed
    folder: str = "."  # where the command runs


@dataclass(frozen=True)
class Answer:
    out: str
    err: str
    status: int

    def text(self) -> str:
        """The form of the files in `before/`."""
        return f"exit: {self.status}\n--- output\n{self.out}--- error stream\n{self.err}--- end\n"


def read(text: str) -> Answer:
    """An `Answer` from its text."""
    found = re.fullmatch(
        r"exit: (\d+)\n--- output\n(.*)--- error stream\n(.*)--- end\n", text, re.DOTALL
    )
    assert found is not None
    return Answer(found[2], found[3], int(found[1]))


class ScriptedRunner(FakeRunner):
    """The answers of a case. `uv lock` also writes the lock file."""

    lock = ""

    def run(self, args: list[str], cwd: Path) -> Completed:
        if self.lock and args[:2] == ["uv", "lock"]:
            (cwd / "uv.lock").write_text(self.lock, encoding="utf-8")
        return super().run(args, cwd)


def runner_of(case: Case) -> ScriptedRunner:
    fake = ScriptedRunner(answers=dict(case.answers), found=dict(case.found))
    fake.lock = case.lock
    return fake


def environment(case: Case) -> dict[str, str]:
    env = {
        name: value
        for name, value in os.environ.items()
        if name not in UNSET and not name.startswith("SKEIN_")
    }
    path = {"PYTHONPATH": str(ROOT), "PYTHONDONTWRITEBYTECODE": "1", "TZ": "UTC"}
    path["UV_RUN_RECURSION_DEPTH"] = "1"  # as a command that `uv run` started
    env = {**env, **path, **case.env}
    if not env["UV_RUN_RECURSION_DEPTH"]:
        del env["UV_RUN_RECURSION_DEPTH"]  # a case that `uv run` did not start
    return env


def command(case: Case, arguments: tuple[str, ...]) -> list[str]:
    """This Python, with the stand-in of the case in place of `uv`."""
    run = f"from tests.look.play import play; play({case.name!r})"
    return [sys.executable, "-c", run, *arguments]


def write(root: Path, files: Mapping[str, str | None]) -> None:
    for name, text in files.items():
        path = root / name
        if text is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def prepare(case: Case, folder: Path) -> Path:
    """The project of the case, in which its earlier commands have run. Gives where it runs."""
    root = folder / "shop"
    root.mkdir()
    write(root, case.files)
    here = root / case.folder
    for arguments in case.before:
        done = subprocess.run(
            command(case, arguments), cwd=here, env=environment(case), capture_output=True,
            timeout=120, check=False,
        )  # fmt: skip
        assert done.returncode == 0, done.stderr.decode()
    write(root, case.then)
    return here


def capture(case: Case, folder: Path) -> Answer:
    """The answer of the command with no terminal."""
    here = prepare(case, folder)
    done = subprocess.run(
        command(case, case.arguments), cwd=here, env=environment(case), stdin=subprocess.DEVNULL,
        capture_output=True, text=True, encoding="utf-8", timeout=120, check=False,
    )  # fmt: skip
    return Answer(settled(done.stdout, folder), settled(done.stderr, folder), done.returncode)


FULL = re.compile(r"-full-[0-9a-f]{12}")  # the hash has the rights of the files in it
CHOICES = re.compile(r"\(choose from [^)]*\)")


def made_up(text: str, folder: Path) -> str:
    """The text with `HOME` where the folder of the run stands."""
    for path in (folder.resolve(), folder):
        text = text.replace(str(path), HOME)
    return text


def settled(text: str, folder: Path) -> str:
    """The text without what differs from machine to machine."""
    for path in (folder.resolve(), folder):
        text = text.replace(str(path), "<folder>")
    text = FULL.sub("-full-<hash>", text)
    return CHOICES.sub(lambda m: m[0].replace("'", ""), text)
