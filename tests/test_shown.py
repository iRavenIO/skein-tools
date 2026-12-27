"""How a command says something, without a terminal and to a person (T5.3)."""

from __future__ import annotations

import io
import re
import shlex
import sys
from pathlib import Path

import pytest

from skein_tools import shown
from skein_tools.project import Changes
from skein_tools.runner import Completed, FakeRunner

SOURCE = Path(__file__).parents[1] / "src/skein_tools"
COLOUR = re.compile(r"\x1b\[[0-9;]*m")
LONG = [
    "uv",
    "add",
    "skein-core @ git+https://github.com/iRavenIO/Skein@main",
    "and-one-more-package",
]


class Person:
    """Someone who reads both streams in one terminal."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.monkeypatch = monkeypatch
        self.text = io.StringIO()

    def reads(self, columns: int = 60) -> None:
        """Call it in the test: pytest sets the streams anew when a test begins."""
        for name in ("CI", "NO_COLOR", "FORCE_COLOR"):
            self.monkeypatch.delenv(name, raising=False)
        self.monkeypatch.setenv("TERM", "xterm")
        self.monkeypatch.setenv("COLUMNS", str(columns))
        self.text = io.StringIO()
        self.monkeypatch.setattr(self.text, "isatty", lambda: True, raising=False)
        self.monkeypatch.setattr(sys, "stdout", self.text)
        self.monkeypatch.setattr(sys, "stderr", self.text)

    def saw(self) -> str:
        return COLOUR.sub("", self.text.getvalue())


@pytest.fixture
def person(monkeypatch: pytest.MonkeyPatch) -> Person:
    return Person(monkeypatch)


@pytest.fixture
def made(tmp_path: Path) -> Changes:
    found = Changes(tmp_path)
    found.wrote(tmp_path / "skein.toml", existed=True)
    found.wrote(tmp_path / "flows/hello.skein", existed=False)
    found.ran(LONG)
    return found


@pytest.mark.parametrize("path", sorted(SOURCE.glob("**/*.py")), ids=lambda p: p.name)
def test_only_the_core_knows_the_terminal(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert not re.search(r"\\x1b|\\033|\\e\[|\x1b", text), "an escape code"
    assert "isatty" not in text and "get_terminal_size" not in text
    assert not re.search(r"\bprint\(|\bsys\.std(out|err)\b", text), "a way around skein.look"


def test_the_changes_without_a_terminal(made: Changes, capsys: pytest.CaptureFixture[str]) -> None:
    shown.changes(made)
    lines = "~ skein.toml\n+ flows/hello.skein\n" + f"ran: {' '.join(LONG)}\n"
    assert capsys.readouterr() == (lines, "")
    shown.changes(made, failed=True)
    assert capsys.readouterr() == ("", f"Changed so far:\n{lines}")


def test_a_person_sees_the_changes_in_two_columns(made: Changes, person: Person) -> None:
    person.reads()
    shown.changes(made)
    *files, ran = person.saw().splitlines()
    assert files == ["changed  skein.toml", "new      flows/hello.skein"]
    assert ran.startswith("ran      uv add skein-core @ git+https://") and ran.endswith("…")
    assert len(ran) <= 60


def test_a_failed_program_is_whole_and_its_failure_comes_last(
    made: Changes, person: Person
) -> None:
    person.reads()
    ended = Completed(1, "", "error: no network\n")
    assert shown.failed_run("init", LONG, ended, made, "Why.", "Do this.") == 1
    text = person.saw()
    assert text.startswith("uv       error: no network\n\nchanged  skein.toml\n")
    assert "and-one-more-package" in text and "…" not in text
    # At the first column and with quotes, to copy it into a shell.
    assert (
        "\nfailed\n\nuv add \\\n  'skein-core @ git+https://github.com/iRavenIO/Skein@main' \\\n"
        "  and-one-more-package\n\nfailed "
    ) in text
    assert text.endswith("\nfailed   uv add failed (exit 1)\n         Do this.\n         Why.\n")


def test_a_failed_program_without_a_terminal(
    made: Changes, capsys: pytest.CaptureFixture[str]
) -> None:
    ended = Completed(1, "", "error: no network\n")
    assert shown.failed_run("init", LONG, ended, made, "Why.", "Do this.") == 1
    err = capsys.readouterr().err
    assert err.startswith("error: no network\nChanged so far:\n~ skein.toml\n")
    assert err.endswith(f"skein init: {' '.join(LONG)} failed (exit 1)\n  Why.\n  Do this.\n")


def test_what_to_do_next(person: Person) -> None:
    person.reads()
    shown.tell("", "ok", "done")
    shown.next_step("plain", "skein run a.skein", "run the flow", before="cd demo")
    assert person.saw() == (
        "ok       done\n\nnext     run the flow:\n         cd demo\n         skein run a.skein\n"
    )
    assert person.text.getvalue().endswith("\n         skein run a.skein\n")  # it is not dim


@pytest.mark.parametrize(
    ("command", "lines"),
    [
        ("uv run skein check", ["next     uv run skein check"]),
        ("uv run skein config drivers.model", ["next", "", "uv run skein config drivers.model"]),
        (
            "uv run skein add driver model --use anthropic",
            ["next", "", "uv run skein add driver model \\", "  --use anthropic"],
        ),
        (
            'uv run skein describe "WHEN write --it down and more"',
            ["next", "", "uv run skein describe \\", '  "WHEN write --it down and more"'],
        ),
        (
            "docker build --tag registry.example.com/shop:dbab12665d98 .",
            ["next", "", "docker build \\", "  --tag \\"]
            + ["  registry.example.com/shop:dbab12665d98 \\", "  ."],
        ),
        ('image = "shop:dbab12665d98-full"', ["next", "", 'image = "shop:dbab12665d98-full"']),
    ],
)
def test_a_command_in_a_narrow_terminal(person: Person, command: str, lines: list[str]) -> None:
    person.reads(40)
    shown.next_step("", command)
    shown.tell("", "ok", "done")
    *seen, last = person.saw().splitlines()
    assert last == "ok       done"
    assert [line for line in seen if line] == [line for line in lines if line]
    assert seen == ([*lines, ""] if lines[0] == "next" else lines)
    if lines[0] == "next":  # what is copied is the same command for a shell
        copied = "\n".join(lines[2:])
        assert shlex.split(copied.replace("\\\n", "")) == shlex.split(command)


def test_words_of_another_program_are_no_command(person: Person) -> None:
    person.reads(40)
    shown.said("git could not read the address of the --remote named origin", word="git")
    assert "\\" not in person.saw()
    assert all(re.match(r"git {6}| {9}", line) for line in person.saw().splitlines())


def test_a_state_and_what_belongs_to_it(person: Person) -> None:
    person.reads()
    shown.tell("set KEY (in .env)", "missing", "KEY", "set it in .env")
    assert person.saw() == "missing  KEY\n         set it in .env\n"
    assert "\n         set it in .env\n" in person.text.getvalue()  # what to do is not dim


def test_the_patterns_that_come_closest_stand_below_each_other(
    person: Person, fake_runner: FakeRunner, tmp_path: Path
) -> None:
    person.reads()
    text = "a.skein:4:1: no step (P002)\n  Why.\n  Closest patterns: one {a}; two {b}\n"
    fake_runner.answer(shown.CHECK, Completed(2, "", text))
    shown.checked(tmp_path)
    assert person.saw().splitlines()[-4:] == [
        "           Why.",
        "           Closest patterns:",
        "             one {a}",
        "             two {b}",
    ]


def test_a_person_sees_which_program_runs(
    person: Person, fake_runner: FakeRunner, tmp_path: Path
) -> None:
    person.reads()
    assert shown.run(["uv", "sync"], tmp_path) == Completed(0)
    text = person.saw()
    assert text.startswith("running  uv sync\n") and "\x1b[1A" in text  # and it is taken away
    assert fake_runner.commands == [["uv", "sync"]]


def test_one_empty_line_stands_between_two_groups(
    person: Person, fake_runner: FakeRunner, tmp_path: Path
) -> None:
    person.reads()
    shown.gap()
    shown.run(["uv", "sync"], tmp_path)
    shown.warn("add driver", shown.NO_UV)
    shown.gap()
    shown.gap()
    shown.tell("", "ok", "done")
    after = person.saw().partition("\x1b[0J")[2].splitlines()
    assert after[0].startswith("warning  skein-tools needs uv")
    assert [line for line in after[-3:] if not line] == [""] and after[-1] == "ok       done"


def test_without_a_terminal_nothing_is_said_about_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    shown.run(["uv", "sync"], tmp_path)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize(
    ("ended", "lines"),
    [
        (Completed(0, "no problems\n"), ["ok       skein check: no problems"]),
        (
            Completed(2, "", "a.skein:4: no step\n  Why.\n"),
            ["failed   skein check", "         a.skein:4: no step", "           Why."],
        ),
    ],
)
def test_the_check_of_the_project(
    person: Person, fake_runner: FakeRunner, tmp_path: Path, ended: Completed, lines: list[str]
) -> None:
    person.reads()
    fake_runner.answer(shown.CHECK, ended)
    shown.tell("", "ok", "before it")
    shown.checked(tmp_path)
    before, _, after = person.saw().partition("\x1b[0J")  # the line of the program goes away
    assert before.startswith("ok       before it\n\nrunning  uv run skein check\n")
    assert after.splitlines() == lines
