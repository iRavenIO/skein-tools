"""How skein-tools runs `uv` (and `git`): through a `Runner`, which tests replace."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class Completed:
    code: int
    stdout: str = ""
    stderr: str = ""


class Runner(Protocol):
    def run(self, args: list[str], cwd: Path) -> Completed: ...

    def which(self, name: str) -> str | None: ...


class SubprocessRunner:
    """Runs the command for real; its output is captured, not shown."""

    def run(self, args: list[str], cwd: Path) -> Completed:
        done = subprocess.run(args, cwd=cwd, capture_output=True, text=True, check=False)
        return Completed(done.returncode, done.stdout, done.stderr)

    def which(self, name: str) -> str | None:
        return shutil.which(name)


@dataclass
class FakeRunner:
    """Scripted answers by command prefix; records every call. An unscripted command
    answers code 0 with no output. `found` says which programs `which` finds."""

    answers: dict[tuple[str, ...], Completed] = field(default_factory=dict)
    found: dict[str, str | None] = field(default_factory=lambda: {"uv": "/usr/local/bin/uv"})
    calls: list[tuple[list[str], Path]] = field(default_factory=list)

    def answer(self, prefix: list[str], completed: Completed) -> None:
        self.answers[tuple(prefix)] = completed

    def run(self, args: list[str], cwd: Path) -> Completed:
        self.calls.append((list(args), cwd))
        matches = [p for p in self.answers if tuple(args[: len(p)]) == p]
        if not matches:
            return Completed(0)
        return self.answers[max(matches, key=len)]

    def which(self, name: str) -> str | None:
        return self.found.get(name)

    @property
    def commands(self) -> list[list[str]]:
        return [args for args, _ in self.calls]


RUNNER: Runner = SubprocessRunner()


def get() -> Runner:
    """The runner the commands use; tests replace `RUNNER`."""
    return RUNNER
