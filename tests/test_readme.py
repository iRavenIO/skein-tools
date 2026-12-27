"""Every `skein` command in README.md and docs/commands.md is one the commands accept."""

from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import Any

import pytest
from skein.cli import main

from skein_tools import add, ci, doctor, image, init, make, trigger, upgrade

ROOT = Path(__file__).resolve().parents[1]


def commands(path: Path) -> list[str]:
    """The lines of the console blocks with a command of this package, comments cut. A block that
    begins with `ok` is what a command printed."""
    found = []
    for block in re.findall(r"```(?:console|text)\n(.*?)```", path.read_text(), re.S):
        if block.startswith("ok  "):
            continue
        for line in block.splitlines():
            line = line.split("#")[0].strip().removeprefix("uv run ")
            if re.match(r"skein (init|make|add|upgrade|ci|image|doctor|trigger)\b", line):
                found.append(line.replace("<name>", "my_step"))
    return found


LINES = commands(ROOT / "README.md") + commands(ROOT / "docs/commands.md")


def test_the_docs_have_commands() -> None:
    assert commands(ROOT / "README.md") == ["skein init demo"]
    table = re.findall(r"^\| \[`(skein [^`]+)`\]", (ROOT / "README.md").read_text(), re.M)
    assert len(table) == 14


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
        (add, "add_part"),
        (add, "add_editor"),
        (add, "add_service"),
        (doctor, "doctor"),
        (upgrade, "upgrade"),
        (ci, "ci_init"),
        (image, "image_build"),
        (trigger, "trigger_init"),
    ):
        monkeypatch.setattr(module, name, record)
    assert main(shlex.split(line)[1:]) == 0
    assert len(called) == 1
