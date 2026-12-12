"""`skein make step <name>`: a project step from a template (docs/commands.md)."""

from __future__ import annotations

import argparse
import keyword
import re
import sys
from pathlib import Path

from skein_tools.project import Changes, find_project
from skein_tools.requirements import is_dependency
from skein_tools.templates import render

NAME = re.compile(r"^[a-z][a-z0-9_]*$")
EXAMPLE_TEXT = "some text"
FAKE_ANSWER = "an answer"


def words(name: str) -> str:
    return " ".join(part for part in name.split("_") if part)


def step_source(
    name: str,
    *,
    decorator: str = "when",
    model: bool = False,
    pattern: str | None = None,
    example_text: str = EXAMPLE_TEXT,
    param: str = "text",
    param_doc: str = "The text the step works on.",
    value: str = "text",
    doc: str | None = None,
) -> tuple[str, str]:
    """The text of `steps/<name>.py` and its example line. The plain template has one
    parameter, `param`; the model template's is always `text`."""
    pattern = pattern or f"{words(name)} {{{param}}}"
    example = f"{decorator.upper()} {pattern.replace('{' + param + '}', example_text)}"
    said = words(name)
    source = render(
        "step_model.py" if model else "step.py",
        name=name,
        words=said[:1].upper() + said[1:],
        decorator=decorator,
        pattern=pattern,
        example=example,
        doc=doc or f"{said[:1].upper() + said[1:]} for the given text.",
        param=param,
        param_doc=param_doc,
        value=value,
    )
    return source, example


MODEL_SCRIPT = f"""
# What the fake model answers, in the shape of the model driver's reply.
ANSWER = {{
    "text": '{{"value": "{FAKE_ANSWER}"}}',
    "data": {{"value": "{FAKE_ANSWER}"}},
    "model": "fake",
    "input_tokens": 1,
    "output_tokens": 1,
    "stop_reason": "stop",
}}
"""
MODEL_IMPORTS = (
    "from skein.testing import fake, run_feature\nfrom skein_drivers_model import Model\n"
)
MODEL_SETUP = '    model = fake(Model, answers={"structured": ANSWER})\n'


def test_source(name: str, example: str, model: bool) -> str:
    """The text of `tests/test_<name>.py`: the example line run with `run_feature`."""
    said = words(name)
    values = {
        "imports": "from skein.testing import run_feature\n",
        "script": "",
        "setup": "",
        "drivers": "",
        "expected": f'"{EXAMPLE_TEXT}"',
    }
    if model:
        values = {
            "imports": MODEL_IMPORTS,
            "script": MODEL_SCRIPT,
            "setup": MODEL_SETUP,
            "drivers": ', drivers={"model": model}',
            "expected": f'"{FAKE_ANSWER}"',
        }
    return render(
        "test_step.py",
        name=name,
        words=said[:1].upper() + said[1:],
        example=example,
        **values,
    )


def check_step(project: Path, example: str) -> list[str]:
    """The problems of the project's registry and of the example line, as text."""
    from skein import Skein

    try:
        sk = Skein(project)
        problems = [*sk.problems, *sk.describe(example).problems]
    except Exception as error:  # a step that does not import, a broken skein.toml
        return [f"{type(error).__name__}: {error}"]
    return [f"{p.code} {p.message}" + (f" ({p.hint})" if p.hint else "") for p in problems]


class MakeCommand:
    help = "Write a project file from a template: make step <name>."

    def arguments(self, parser: argparse.ArgumentParser) -> None:
        what = parser.add_subparsers(dest="what", required=True, metavar="step")
        step = what.add_parser("step", help="Write steps/<name>.py from a template.")
        step.add_argument("name", help="snake_case: write_answer")
        keyword_group = step.add_mutually_exclusive_group()
        for word in ("given", "when", "then"):
            keyword_group.add_argument(
                f"--{word}",
                dest="keyword",
                action="store_const",
                const=word,
                help=f"use @{word}" + (" (the default)" if word == "when" else ""),
            )
        step.add_argument("--model", action="store_true", help="a step that asks the model")
        step.add_argument("--test", action="store_true", help="also tests/test_<name>.py")

    def run(self, args: argparse.Namespace) -> int:
        return make_step(args.name, args.keyword or "when", args.model, args.test)


def make_step(name: str, decorator: str, model: bool, test: bool) -> int:
    if not NAME.match(name) or keyword.iskeyword(name):
        print(f"skein make step: {name!r} is not a snake_case name (write_answer)", file=sys.stderr)
        return 2
    project = find_project(Path.cwd())
    if project is None:
        print("skein make step: no skein.toml here or above; run skein init", file=sys.stderr)
        return 2
    step_file = project / "steps" / f"{name}.py"
    test_file = project / "tests" / f"test_{name}.py"
    for path in (step_file, test_file) if test else (step_file,):
        if path.exists():
            print(f"skein make step: {path.relative_to(project)} exists", file=sys.stderr)
            return 2
    source, example = step_source(name, decorator=decorator, model=model)
    changes = Changes(project)
    steps = project / "steps"
    if not steps.is_dir():
        steps.mkdir()
    init = steps / "__init__.py"
    if not init.exists():
        init.write_text("")
        changes.wrote(init, existed=False)
    step_file.write_text(source)
    changes.wrote(step_file, existed=False)
    if test:
        test_file.parent.mkdir(exist_ok=True)
        test_file.write_text(test_source(name, example, model))
        changes.wrote(test_file, existed=False)
    print("\n".join(changes.lines()))
    if test and not is_dependency(project / "pyproject.toml", "pytest"):
        print("pytest is not a dependency of the project: uv add --dev pytest")
    problems = check_step(project, example)
    if problems:
        print(f"skein make step: {step_file.relative_to(project)} is written but:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        print("Edit the pattern, then: uv run skein check", file=sys.stderr)
        return 2
    print(f"\nexample: {example}")
    print(f'next: uv run skein describe "{example}"')
    return 0


command = MakeCommand()
