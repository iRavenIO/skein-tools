"""The step of `skein make step --otherwise` on the core itself, without a stand-in (TR4). The
other tests of the command are in `test_make_otherwise.py`."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from skein.cli import main
from skein.testing import run_flow

SENTENCE = "the standard answer for {label} is taken"
BROKEN = '''\
from skein import Result, when


@when("the answer to {text} is written", outputs={"value": "required|text"})
def write_answer(ctx, text: str) -> Result:
    """Fails always."""
    return Result(1, reason="failed", message="no answer today", retryable=False)
'''
FLOW = """\
FLOW: Answer
  WHEN the answer to "hello" is written
    AS [answer]
    OTHERWISE the standard answer for "hello" is taken
"""


def make(name: str, sentence: str = SENTENCE) -> None:
    assert main(["make", "step", name, "--otherwise", sentence]) == 0


def flow(project: Path, text: str) -> Path:
    path = project / "flows" / "answer.skein"
    path.parent.mkdir(exist_ok=True)
    path.write_text(text)
    return path


def test_the_core_describes_the_written_step(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make("standard_answer")
    capsys.readouterr()
    assert main(["describe", "standard_answer"]) == 0
    out = capsys.readouterr().out
    assert "OTHERWISE the standard answer for some text is taken" in out
    assert "Standard answer, when the line above has failed." in out


@pytest.mark.parametrize(
    "sentence",
    [
        SENTENCE,
        "the team is told",
        "{one} and {two:int} and {three:list} and {four:float} and {five:any} are used",
    ],
)
def test_the_written_test_passes_in_a_process_of_its_own(project: Path, sentence: str) -> None:
    make("do_instead", sentence)
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]
    done = subprocess.run(
        command, cwd=project, capture_output=True, text=True, check=False, timeout=300
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert "1 passed" in done.stdout


def test_a_flow_goes_on_with_the_value_of_the_written_step(project: Path) -> None:
    make("standard_answer")
    (project / "steps" / "write_answer.py").write_text(BROKEN)
    run = run_flow(flow(project, FLOW), root=project)
    assert run.status == "passed", run.explain()
    assert run.outputs("answer")["value"] == "instead of answer: no answer today"
    assert len(run.settled) == 1


@pytest.mark.parametrize("word", ["GIVEN", "WHEN", "THEN"])
def test_the_written_step_is_no_line_of_its_own(
    project: Path, word: str, capsys: pytest.CaptureFixture[str]
) -> None:
    make("standard_answer")
    path = flow(project, f'FLOW: Answer\n  {word} the standard answer for "hello" is taken\n')
    capsys.readouterr()
    assert main(["check", str(path)]) == 2
    said = "".join(capsys.readouterr())
    assert "flows/answer.skein:2:" in said and "OTHERWISE" in said, said


def test_check_names_two_steps_with_one_sentence(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make("standard_answer")
    make("other_answer")
    (project / "steps" / "write_answer.py").write_text(BROKEN)
    path = flow(project, FLOW)
    capsys.readouterr()
    assert main(["check", str(path)]) == 2
    said = "".join(capsys.readouterr())
    assert "flows/answer.skein:4:" in said and "P001" in said, said
    assert said.count(SENTENCE) == 2, said  # the core names the sentence of each step
