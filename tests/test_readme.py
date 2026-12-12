"""Every `skein` command in README.md and docs/commands.md is one the commands accept (T1.7)."""

from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import Any

import pytest
from skein.cli import main

from skein_tools import add, init, make

ROOT = Path(__file__).resolve().parents[1]


def commands(path: Path) -> list[str]:
    """The `skein init|make|add ...` lines of the console blocks, comments cut."""
    found = []
    for block in re.findall(r"```(?:console|text)\n(.*?)```", path.read_text(), re.S):
        for line in block.splitlines():
            line = line.split("#")[0].strip().removeprefix("uv run ")
            if re.match(r"skein (init|make|add)\b", line):
                found.append(line.replace("<name>", "my_step"))
    return found


LINES = commands(ROOT / "README.md") + commands(ROOT / "docs/commands.md")


def test_the_docs_have_commands() -> None:
    assert len(commands(ROOT / "README.md")) == 4


@pytest.mark.parametrize("line", LINES)
def test_each_command_parses(line: str, monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[tuple[Any, ...]] = []

    def record(*args: Any) -> int:
        called.append(args)
        return 0

    for module, name in (
        (init, "init"),
        (make, "make_step"),
        (add, "add_driver"),
        (add, "add_steps"),
    ):
        monkeypatch.setattr(module, name, record)
    assert main(shlex.split(line)[1:]) == 0
    assert len(called) == 1
