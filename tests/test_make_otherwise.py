"""`skein make step --otherwise` (T4.2, docs/commands.md · make step).

The line `OTHERWISE` is in Core 0.10.0. The tests that write the files use a stand-in for what an
older core does not have: `@then`, which has the same fields, and a small `run_step`.
"""

from __future__ import annotations

import ast
import importlib.util
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import skein
import skein.testing
from skein.cli import main

SENTENCE = "the standard answer for {label} is taken"
STEP = '''\
"""Standard answer: what is done instead when a line has failed."""

from typing import Any

from skein import Result, otherwise


@otherwise(
    "the standard answer for {label} is taken",
    params={
        "label": "What label is.",
    },
    examples=[
        "OTHERWISE the standard answer for some text is taken",
    ],
    outputs={"value": "required|text"},
)
def standard_answer(ctx: Any, label: str) -> Result:
    """Standard answer, when the line above has failed.

    Replace both sentences: describe and the catalog show only the first line.
    """
    # Why the line failed: step, reason, message, attempts, and unknown, which is true
    # when nobody knows whether the thing happened.
    failure = ctx.failure
    ctx.log.warning("%s failed: %s", failure.step, failure.reason)
    # The outputs take the place of those of the line: give them its names and types.
    # When nothing has to be done, return Skip("why") instead; import it from skein.
    return Result(0, outputs={"value": f"instead of {failure.step}: {failure.message}"})
'''
TEST = '''\
"""A test of the step standard_answer (steps/standard_answer.py)."""

from pathlib import Path

import pytest
from skein.testing import run_step

ROOT = Path(__file__).resolve().parents[1]

# A made-up failure of a line with the name `answer`: what the step reads as ctx.failure.
FAILURE = {
    "step": "answer",
    "reason": "timeout",
    "message": "no answer in 30 s",
    "unknown": False,
    "attempts": 3,
}
PARAMS = {
    "label": "some text",
}


def test_standard_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(ROOT)
    from steps.standard_answer import standard_answer

    result = run_step(standard_answer, PARAMS, failure=FAILURE, root=ROOT)
    assert result.code == 0, result.message
    assert result.outputs["value"] == "instead of answer: no answer in 30 s"
'''


def run_step(
    step: Any,
    params: Mapping[str, Any] | None = None,
    *,
    failure: Mapping[str, Any],
    root: Path,
) -> Any:
    """A stand-in for `skein.testing.run_step` of Core 0.10.0."""
    log = SimpleNamespace(warning=lambda text, *values: text % values)
    ctx = SimpleNamespace(failure=SimpleNamespace(**failure), log=log)
    return step().run(ctx, **(params or {}))


@pytest.fixture
def core(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(skein, "otherwise", skein.then, raising=False)
    monkeypatch.setattr(skein.testing, "run_step", run_step, raising=False)


def make(name: str, sentence: str, *more: str) -> int:
    return main(["make", "step", name, "--otherwise", sentence, *more])


def snapshot(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): p.read_text() for p in sorted(root.rglob("*")) if p.is_file()}


def function_of(path: Path) -> ast.FunctionDef:
    return next(n for n in ast.parse(path.read_text()).body if isinstance(n, ast.FunctionDef))


@pytest.mark.usefixtures("core")
def test_it_writes_the_step_and_its_test(project: Path) -> None:
    assert make("standard_answer", SENTENCE) == 0
    assert (project / "steps" / "standard_answer.py").read_text() == STEP
    assert (project / "tests" / "test_standard_answer.py").read_text() == TEST


@pytest.mark.usefixtures("core")
def test_it_says_how_the_line_stands_in_a_flow(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert make("standard_answer", SENTENCE) == 0
    out = capsys.readouterr().out
    assert "+ steps/standard_answer.py" in out and "+ tests/test_standard_answer.py" in out
    assert "\n    OTHERWISE the standard answer for some text is taken\n" in out
    assert "the same names and types" in out
    assert "next: uv run skein describe standard_answer" in out


@pytest.mark.usefixtures("core")
def test_each_parameter_has_its_type_and_a_value(project: Path) -> None:
    sentence = "{text} in {n:int} of {share:float} with {names:list} and {data:any} is taken"
    assert make("take_it", sentence) == 0
    path = project / "steps" / "take_it.py"
    arguments = function_of(path).args.args[1:]
    assert {a.arg: ast.unparse(a.annotation) for a in arguments if a.annotation} == {
        "text": "str",
        "n": "int",
        "share": "float",
        "names": "list[str]",
        "data": "Any",
    }
    line = "OTHERWISE some text in 1 of 0.5 with one, two and some text is taken"
    assert f'"{line}"' in path.read_text()
    test = (project / "tests" / "test_take_it.py").read_text()
    for value in ('"n": 1,', '"share": 0.5,', '"names": ["one", "two"],', '"data": "some text",'):
        assert value in test


@pytest.mark.usefixtures("core")
@pytest.mark.parametrize(
    "sentence",
    [
        SENTENCE,
        "the team is told",
        'the text "sorry" \\ {label} is taken',
        "{one} and {two:int} and {three:list} and {four:float} and {five:any} and {six} are used",
    ],
)
def test_the_written_files_are_formatted_and_pass(
    project: Path, monkeypatch: pytest.MonkeyPatch, sentence: str
) -> None:
    assert make("do_instead", sentence) == 0
    path = project / "tests" / "test_do_instead.py"
    spec = importlib.util.spec_from_file_location("written_test", path)
    assert spec is not None and spec.loader is not None
    written = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(written)
    written.test_do_instead(monkeypatch)
    ruff = [sys.executable, "-m", "ruff", "format", "--isolated", "--check", "steps", "tests"]
    done = subprocess.run(ruff, cwd=project, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.usefixtures("core")
@pytest.mark.parametrize(
    ("sentence", "message"),
    [
        ("", "one line of text"),
        ("the team\nis told", "one line of text"),
        ("   ", "nonempty"),
        ("OTHERWISE the team is told", "without the word OTHERWISE"),
        ("{label} and {label} are taken", "duplicate parameter label"),
        ("{one}{two} is taken", "separate parameters"),
        ("the {label is taken", "{name}"),
        ("the {} is taken", "{name}"),
        ("the {The Label} is taken", "snake_case"),
        ("the {class} is taken", "snake_case"),
        ("the {ctx} is taken", "{ctx}"),
        ("the {self} is taken", "{self}"),
        ("the {label:text} is taken", "text"),
        ("the {page:file} is taken", "{page}"),
    ],
)
def test_a_bad_sentence_is_exit_2_and_changes_nothing(
    project: Path, sentence: str, message: str, capsys: pytest.CaptureFixture[str]
) -> None:
    before = snapshot(project)
    assert make("take_it", sentence) == 2
    assert snapshot(project) == before
    err = capsys.readouterr().err
    assert "--otherwise" in err and message in err


@pytest.mark.usefixtures("core")
@pytest.mark.parametrize("more", [["--model"], ["--using", "[a] and [b]"], ["--once", "{label}"]])
def test_an_option_that_does_not_fit_is_exit_2(
    project: Path, more: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    before = snapshot(project)
    assert make("take_it", SENTENCE, *more) == 2
    assert snapshot(project) == before
    assert more[0] in capsys.readouterr().err


@pytest.mark.parametrize("word", ["--given", "--when", "--then"])
def test_it_takes_the_place_of_the_keyword(
    project: Path, word: str, capsys: pytest.CaptureFixture[str]
) -> None:
    try:
        status: object = make("take_it", SENTENCE, word)
    except SystemExit as stopped:
        status = stopped.code
    assert status == 2
    assert not (project / "steps").exists()
    assert "not allowed with" in capsys.readouterr().err


@pytest.mark.usefixtures("core")
def test_a_test_that_exists_is_exit_2_and_changes_nothing(project: Path) -> None:
    (project / "tests").mkdir()
    (project / "tests" / "test_standard_answer.py").write_text("# mine\n")
    before = snapshot(project)
    assert make("standard_answer", SENTENCE) == 2
    assert snapshot(project) == before


def test_a_core_without_the_line_is_exit_2_and_changes_nothing(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def missing(name: str) -> Any:
        raise AttributeError(name)

    monkeypatch.delattr(skein, "otherwise", raising=False)
    monkeypatch.setattr(skein, "__getattr__", missing)  # the core loads its names when asked
    before = snapshot(project)
    assert make("standard_answer", SENTENCE) == 2
    assert snapshot(project) == before
    err = capsys.readouterr().err
    assert "Skein 0.10.0" in err and "uv run skein upgrade" in err
