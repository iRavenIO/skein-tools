"""What each command writes with no terminal, against `before/`: the look before the new design."""

from __future__ import annotations

import re
from importlib.metadata import entry_points
from pathlib import Path

import pytest

from skein_tools.requirements import requirement
from tests.look.capture import Answer, read
from tests.look.cases import CASES, COMMANDS
from tests.look.compare import RULES, named, rows
from tests.look.save import answers

BEFORE = Path(__file__).parent / "before"
# A requirement as the commands wrote it before the packages were on PyPI.
ADDRESS = re.compile(
    r"(skein-[a-z0-9-]+)(?:\[([a-z]+)\])? @ git\+https://github\.com/iRavenIO/[^\s\"'…]+"
)
# A word of a command that the list of what ran puts in quotes now.
QUOTED = re.compile(r"(?<!['\w.-])[\w.-]+(?:>=[\w.]+|\[[a-z]+\])(?![\w'])")
# The core writes the help of a command.
OURS = [case.name for case in CASES if "--help" not in case.arguments]


@pytest.fixture(scope="module")
def now() -> dict[str, Answer]:
    return answers(case for case in CASES if case.name in OURS)


def before(name: str) -> Answer:
    """With the package of the core under its new name where a command names it (`core`)."""
    text = (BEFORE / f"{name}.txt").read_text(encoding="utf-8")
    text = text.replace("skein @ git+", "skein-core @ git+")
    text = ADDRESS.sub(lambda found: requirement(found[1], (found[2] or "").split()), text)
    text = text.replace("(name @ git+..., name>=1)", "(name, name>=1)")
    text = re.sub(r"(?m)^(ran: uv .*)$", lambda found: QUOTED.sub(r"'\g<0>'", found[1]), text)
    return read(text.replace("--upgrade-package skein ", "--upgrade-package skein-core "))


def test_every_command_has_a_case() -> None:
    ours = [e.name for e in entry_points(group="skein.commands") if "skein_tools" in e.value]
    assert sorted(ours) == sorted(COMMANDS)
    assert {case.arguments[0] for case in CASES} == set(COMMANDS)


def test_every_case_has_its_file_and_every_file_its_case() -> None:
    names = [case.name for case in CASES]
    assert len(set(names)) == len(names)
    assert sorted(f"{name}.txt" for name in names) == sorted(p.name for p in BEFORE.iterdir())


@pytest.mark.parametrize("name", OURS)
def test_every_difference_has_a_row(name: str, now: dict[str, Answer]) -> None:
    assert now[name].status == before(name).status
    assert named(before(name), now[name])[1] == []


def test_every_row_has_a_rule_and_is_used(now: dict[str, Answer]) -> None:
    assert rows() == list(RULES)
    used = set().union(*(named(before(name), answer)[0] for name, answer in now.items()))
    assert used == set(RULES)
