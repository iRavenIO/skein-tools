"""What the fourth design review asks of the commands (D2): commands that can be copied, one next
step, one row for each command."""

from __future__ import annotations

import re
import shlex
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest
from skein.cli import _commands
from skein.cli.arguments import parser_of

from tests.look.capture import capture
from tests.look.cases import BY_NAME, CASES
from tests.look.picture import plain
from tests.look.pictures import take
from tests.look.save import AT_ONCE, answers

WIDE = 400  # no command is broken into lines
# A command of Skein that a text gives to copy.
SUGGESTED = re.compile(r"(?:uv run (?:--directory \S+ )?|(?<=: )|(?<=run ))skein ([^\n]+)")
END = re.compile(r"\s+#\s|\s&&\s|[;,`]|\.(?:\s|$)|\sfailed\s|…")
# What the command suggests, and not what it ran or what failed.
NOT_A_SUGGESTION = re.compile(r"(?:ran|failed|running|plan|\$) ")
OURS = [case for case in CASES if "--help" not in case.arguments]


@pytest.fixture(scope="module")
def seen() -> dict[str, list[str]]:
    """What a person sees of each case."""
    with ThreadPoolExecutor(AT_ONCE) as pool:
        found = pool.map(lambda c: plain(take(c.name, WIDE)).splitlines(), OURS)
    return dict(zip((c.name for c in OURS), found, strict=True))


def suggested(lines: list[str]) -> list[str]:
    return [
        END.split(found)[0].strip()
        for line in lines
        if not NOT_A_SUGGESTION.match(line)
        for found in SUGGESTED.findall(line)
    ]


def test_every_suggested_command_is_one_that_the_parser_takes(seen: dict[str, list[str]]) -> None:
    parser = parser_of(_commands)
    told = [(name, one) for name, lines in seen.items() for one in suggested(lines)]
    told += [
        (name, one)
        for name, answer in answers(OURS).items()
        for one in suggested((answer.out + answer.err).splitlines())
    ]
    assert len(told) > 40
    wrong = []
    for name, one in told:
        try:
            parser.parse_args(shlex.split(one))
        except SystemExit as stopped:
            if stopped.code:  # `--help` ends well
                wrong.append((name, one))
    assert wrong == []


def of_next(lines: list[str]) -> list[str]:
    """The lines of the group `next`."""
    for number, line in enumerate(lines):
        if line.startswith("next "):
            rest = lines[number:]
            end = next((n for n, one in enumerate(rest) if not one), len(rest))
            return [one[9:] for one in rest[:end]]
    return []


def test_next_names_one_step_and_stands_last(seen: dict[str, list[str]]) -> None:
    for name, lines in seen.items():
        step = of_next(lines)
        commands = [one for one in step if re.match(r"(?:uv|skein|git|docker) ", one)]
        assert len(commands) <= 1, (name, step)
        if step:
            assert lines[-len(step) :][0].startswith("next "), name


def test_after_a_check_that_failed_next_is_the_check(seen: dict[str, list[str]]) -> None:
    assert of_next(seen["init-check"]) == [
        "correct the line, then:",
        "cd demo",
        "uv run skein check",
    ]
    for name in ("trigger-none", "trigger-refused"):
        assert of_next(seen[name]) == [], name


def test_a_project_with_a_real_model_is_not_offered_one(seen: dict[str, list[str]]) -> None:
    assert not any("add driver model" in line for line in seen["init-model"])


def test_add_driver_says_what_is_missing_once(seen: dict[str, list[str]]) -> None:
    for name in ("add-driver", "add-driver-profile"):
        lines = seen[name]
        assert not any("<missing>" in line or "C003" in line for line in lines), name
    assert "missing  the name of the model" in seen["add-driver"]
    assert "         write model in config/drivers/model.yaml" in seen["add-driver"]
    assert of_next(seen["add-driver"]) == ["uv run skein config drivers.model"]


def test_each_command_has_one_row_with_how_it_ended(seen: dict[str, list[str]]) -> None:
    for name, lines in seen.items():
        text = "\n".join(lines)
        assert not re.search(r"^ran .*skein config .*--json", text, re.M), name
        assert not re.search(r"^ran +uv run skein check$", text, re.M), name
        assert not re.search(r"^running ", text, re.M), name
    for name in ("add-driver-uv-failed", "image-failed", "init-uv-failed"):
        assert any(re.match(r"failed   (uv|docker) \S+ ", line) for line in seen[name]), name
    pushed = seen["image-push-failed"]
    assert any(line.startswith("failed   docker push ") for line in pushed)
    assert any(line.startswith("ran      docker build ") for line in pushed)


def test_no_failure_begins_with_the_name_of_the_command(seen: dict[str, list[str]]) -> None:
    for name, lines in seen.items():
        assert not any(re.match(r"(failed|warning) +skein [a-z ]+: ", one) for one in lines), name


@pytest.mark.parametrize(
    ("name", "first"),
    [("add-service-by-hand", "[services"), ("add-executor-by-hand", ""), ("ci-by-hand", "- local")],
)
def test_the_lines_to_copy_stand_below_what_names_them(
    name: str, first: str, seen: dict[str, list[str]]
) -> None:
    lines = seen[name]
    named = next(n for n, line in enumerate(lines) if line.strip().startswith("Copy "))
    after = [line.strip() for line in lines[named + 1 :] if line.strip()]
    assert after and not after[0].startswith(("The ", "Each ")), after[:2]
    assert any(line.startswith(first) for line in after)


def test_the_commands_are_as_the_command_in_hand_was_started(tmp_path: Path) -> None:
    """`uv run` sets the variable that says so; without it, the plain command stands."""
    case = replace(BY_NAME["trigger-none"], env={"UV_RUN_RECURSION_DEPTH": ""})
    said = capture(case, tmp_path).err
    assert "too: skein trigger init --writer crontab" in said
    assert "uv run" not in said


def test_init_says_that_the_name_of_the_model_is_missing(seen: dict[str, list[str]]) -> None:
    lines = seen["init-model"]
    assert "missing  the name of the model" in lines
    assert "         write model in config/drivers/model.yaml" in lines
    assert lines.index("missing  the name of the model") < lines.index("next     cd demo")


def test_a_hint_begins_without_a_capital(seen: dict[str, list[str]]) -> None:
    assert "         log in to the registry first: docker login" in seen["image-push-failed"]
