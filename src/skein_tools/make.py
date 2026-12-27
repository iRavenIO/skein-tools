"""`skein make step <name>`: a project step from a template (docs/commands.md)."""

from __future__ import annotations

import argparse
import inspect
import json
import keyword
import re
from dataclasses import replace
from pathlib import Path
from typing import Any

from skein import look
from skein.model.plan import Problem
from skein.planner.checks import is_reserved

from skein_tools import catalog, shown
from skein_tools.project import Changes, find_project
from skein_tools.requirements import is_dependency
from skein_tools.shown import NO_PROJECT, Refusal
from skein_tools.templates import render

NAME = re.compile(r"^[a-z][a-z0-9_]*$")
EXAMPLE_TEXT = "some text"
FAKE_ANSWER = "an answer"
LINE = 88  # the length of a line that ruff takes, as in a new project
DRIVER = re.compile(r"\[([^\[\]]*)\]")


def words(name: str) -> str:
    return " ".join(part for part in name.split("_") if part)


def _drivers(using: str) -> list[str]:
    """The drivers that a `using` sentence names; without a sentence, the model."""
    return DRIVER.findall(using) if using else ["model"]


SNAKE_CASE = "Use small letters, digits and _, and begin with a letter."
CORE_SAYS_NO = "The core would not load a step with this sentence."


def refused(using: str | None, once: str | None) -> Refusal | None:
    """Why the core would not load a step with these, or None. `None` is: not given."""
    from skein import when

    def step(ctx: Any, text: str) -> None:
        """A step."""

    names = _drivers(using or "")
    if using is not None:
        if not using or not using.isprintable():
            return Refusal(
                "--using is not one line of text, such as '[writer] writes and [judge] checks'",
                "The sentence stands in one line of a flow.",
                "Write it in one line, between quotes.",
            )
        for name in names:
            if not NAME.match(name) or keyword.iskeyword(name):
                return Refusal(
                    f"--using: [{name}] is not a snake_case name, such as [writer]",
                    "The step reads the driver by this name, as ctx.drivers.<name>.",
                    SNAKE_CASE,
                )
    if once is not None and (not once or not once.isprintable()):
        return Refusal(
            "--once is not one line of text, such as '{text}'",
            "The key says which work was done already.",
            "Write the key in one line, between quotes.",
        )
    drivers = {name: ["structured"] for name in names}
    for key, value in (("using", using), ("once", once)):
        if value is None:
            continue
        try:
            when("try {text}", drivers=drivers, **{key: value})(step).to_def()
        except (TypeError, ValueError) as error:
            return Refusal(f"--{key}: {error}", CORE_SAYS_NO, shown.AGAIN)
    return None


ONE_MODEL = """\
    prompt = tag("text", text)
    reply = ctx.drivers.{driver}.structured(
        prompt,
        SCHEMA,
        system=SYSTEM,
        name="{name}",
    )
    data = reply.data if isinstance(reply.data, dict) else {{}}
    return Result(0, outputs={{"value": data.get("value", "")}})
"""
MORE_MODELS = """\
    # Each model gets the answer of the one before it. Give each its own prompt.
    drivers = [
{drivers}    ]
    answer = ""
    for driver in drivers:
        prompt = tag("text", text) + tag("answer", answer)
        reply = driver.structured(
            prompt,
            SCHEMA,
            system=SYSTEM,
            name="{name}",
        )
        data = reply.data if isinstance(reply.data, dict) else {{}}
        answer = data.get("value", "")
    return Result(0, outputs={{"value": answer}})
"""


def _model_parts(name: str, using: str) -> dict[str, str]:
    """What the model template says about its drivers."""
    names = _drivers(using)
    if len(names) == 1:
        return {
            "drivers": f'    drivers={{"{names[0]}": ["structured"]}},\n',
            "body": ONE_MODEL.format(driver=names[0], name=name),
        }
    listed = "".join(f'        "{driver}": ["structured"],\n' for driver in names)
    used = "".join(f"        ctx.drivers.{driver},\n" for driver in names)
    return {
        "drivers": f"    drivers={{\n{listed}    }},\n",
        "body": MORE_MODELS.format(drivers=used, name=name),
    }


def _literal(text: str) -> str:
    """The text as Python code, in the quotes that ruff chooses."""
    if '"' in text and "'" not in text:
        return "'" + text.replace("\\", "\\\\") + "'"
    return json.dumps(text, ensure_ascii=False)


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
    using: str = "",
    once: str = "",
) -> tuple[str, str]:
    """The text of `steps/<name>.py` and its example line. The plain template has one
    parameter, `param`; the model template's is always `text`."""
    pattern = pattern or f"{words(name)} {{{param}}}"
    example = f"{decorator.upper()} {pattern.replace('{' + param + '}', example_text)}"
    said = words(name)
    more = "".join(
        f"    {key}={_literal(text)},\n" for key, text in (("using", using), ("once", once)) if text
    )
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
        more=more,
        **(_model_parts(name, using) if model else {}),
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
MODEL_IMPORTS = "from skein.testing import fake, run_flow\nfrom skein_drivers_model import Model\n"
MODEL_SETUP = '    model = fake(Model, answers={"structured": ANSWER})\n'
MODELS_SETUP = """\
    # The bindings have the names of the drivers here; a flow names those of skein.toml.
    models = {{
{models}    }}
"""


def with_line(using: str) -> str:
    """The `WITH` line for a step that asks a model."""
    return f"WITH {using}" if using else catalog.with_line("model")


def test_source(name: str, example: str, model: bool, using: str = "") -> str:
    """The text of `tests/test_<name>.py`: the example line run with `run_flow`."""
    said = words(name)
    values = {
        "imports": "from skein.testing import run_flow\n",
        "script": "",
        "setup": "",
        "drivers": "",
        "expected": f'"{EXAMPLE_TEXT}"',
        "with_line": "",
    }
    if model:
        values = {
            "imports": MODEL_IMPORTS,
            "script": MODEL_SCRIPT,
            "setup": MODEL_SETUP,
            "drivers": ', drivers={"model": model}',
            "expected": f'"{FAKE_ANSWER}"',
            "with_line": f"    {json.dumps(with_line(using), ensure_ascii=False)[1:-1]}\n",
        }
    if using:
        models = "".join(
            f'        "{driver}": fake(Model, answers={{"structured": ANSWER}}),\n'
            for driver in _drivers(using)
        )
        values["setup"] = MODELS_SETUP.format(models=models)
        values["drivers"] = ", drivers=models"
    return render(
        "test_step.py",
        name=name,
        words=said[:1].upper() + said[1:],
        example=example,
        **values,
    )


PARAMETER = re.compile(r"\{([^{}]*)\}")
# The types a sentence of --otherwise may have: the Python type, a text for the example line,
# and the value in the test.
TYPES = {
    "str": ("str", EXAMPLE_TEXT, f'"{EXAMPLE_TEXT}"'),
    "any": ("Any", EXAMPLE_TEXT, f'"{EXAMPLE_TEXT}"'),
    "int": ("int", "1", "1"),
    "float": ("float", "0.5", "0.5"),
    "list": ("list[str]", "one, two", '["one", "two"]'),
}


def _parameters(sentence: str) -> list[tuple[str, str]]:
    """The name and the type of each `{name}` or `{name:type}` of a sentence."""
    found = (text.partition(":") for text in PARAMETER.findall(sentence))
    return [(name, type_name or "str") for name, _, type_name in found]


def refused_otherwise(sentence: str) -> Refusal | None:
    """Why no step can be written for this sentence, or None."""
    import skein

    if not sentence or not sentence.isprintable():
        return Refusal(
            "--otherwise is not one line of text, such as 'the answer for {label} is taken'",
            "The sentence stands in one line of a flow.",
            "Write it in one line, between quotes.",
        )
    if sentence.split()[:1] == ["OTHERWISE"]:
        return Refusal(
            "--otherwise: write the sentence without the word OTHERWISE",
            "The flow has the word, and the step has the sentence behind it.",
            "Remove the word, then run the command again.",
        )
    parameters = _parameters(sentence)
    for name, type_name in parameters:
        if not name:
            continue  # the core says how a parameter is written
        if not NAME.match(name) or keyword.iskeyword(name):
            return Refusal(
                f"--otherwise: {{{name}}} is not a snake_case name, such as {{label}}",
                "Each name in { } becomes a parameter of the step.",
                SNAKE_CASE,
            )
        if name in ("ctx", "self"):
            return Refusal(
                f"--otherwise: {{{name}}} is a name that every step has; take another one",
                "Each name in { } becomes a parameter of the step.",
                "Give the parameter another name.",
            )
        if type_name not in TYPES:
            return Refusal(
                f"--otherwise: {{{name}}} has the type {type_name!r}; this command writes "
                f"{', '.join(TYPES)}. Leave the type out and write it into the step by hand",
                "The test of the step needs a value of the type.",
                f"Write {{{name}}}, then run the command again.",
                seen=(
                    f"--otherwise: {{{name}}} has the type {type_name!r}; this command writes "
                    f"{', '.join(TYPES)}",
                    f"Write {{{name}}}, then run the command again. "
                    "Add the type to the step by hand.",
                ),
            )

    def step(ctx: Any) -> None:
        """A step."""

    kind = inspect.Parameter.POSITIONAL_OR_KEYWORD
    names = dict.fromkeys(["ctx", *(name for name, _ in parameters if name)])
    signature = inspect.Signature([inspect.Parameter(name, kind) for name in names])
    step.__signature__ = signature  # type: ignore[attr-defined]
    try:
        skein.then(sentence)(step).to_def()  # the fields and the pattern are those of @then
    except (TypeError, ValueError) as error:
        return Refusal(f"--otherwise: {error}", CORE_SAYS_NO, shown.AGAIN)
    if not hasattr(skein, "otherwise"):
        return Refusal(
            f"--otherwise needs Skein 0.10.0 or newer, and this is {skein.__version__}: "
            "uv run skein upgrade",
            "An older core does not know the line OTHERWISE.",
            "Upgrade the project, then run the command again.",
            seen=(
                f"--otherwise needs Skein 0.10.0 or newer, and this is {skein.__version__}",
                "Upgrade the project, then run the command again: uv run skein upgrade",
            ),
        )
    return None


def otherwise_sources(name: str, sentence: str) -> tuple[str, str, str]:
    """The text of `steps/<name>.py` with `@otherwise`, that of its test, and the example line."""
    said = words(name)
    said = said[:1].upper() + said[1:]
    parameters = [(param, *TYPES[type_name]) for param, type_name in _parameters(sentence)]
    texts = iter([text for _, _, text, _ in parameters])
    example = f"OTHERWISE {PARAMETER.sub(lambda _: next(texts), sentence)}"
    described = "".join(f'        "{param}": "What {param} is.",\n' for param, *_ in parameters)
    arguments = ["ctx: Any", *(f"{param}: {python}" for param, python, _, _ in parameters)]
    signature = f"def {name}({', '.join(arguments)}) -> Result:"
    if len(signature) > LINE:
        listed = "".join(f"    {argument},\n" for argument in arguments)
        signature = f"def {name}(\n{listed}) -> Result:"
    step = render(
        "step_otherwise.py",
        name=name,
        words=said,
        pattern=_literal(sentence),
        params=f"    params={{\n{described}    }},\n" if parameters else "",
        example=_literal(example),
        signature=signature,
    )
    given = "".join(f'    "{param}": {value},\n' for param, _, _, value in parameters)
    test = render(
        "test_step_otherwise.py",
        name=name,
        params=f"PARAMS = {{\n{given}}}\n" if parameters else "",
        given="PARAMS, " if parameters else "",
    )
    return step, test, example


def check_step(project: Path, line: str) -> list[Problem] | Exception:
    """The problems of the project's registry and of a line, or of a step by its name."""
    from skein import Skein

    try:
        sk = Skein(project)
        return [*sk.problems, *sk.describe(line).problems]
    except Exception as error:  # a step that does not import, a broken skein.toml
        return error


class MakeCommand:
    help = "Write a project file from a template: make step <name>."

    def arguments(self, parser: argparse.ArgumentParser) -> None:
        what = parser.add_subparsers(dest="what", required=True, metavar="step")
        step = what.add_parser(
            "step",
            help="Write steps/<name>.py from a template.",
            description="Write steps/<name>.py from a template.",
        )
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
        keyword_group.add_argument(
            "--otherwise",
            metavar="SENTENCE",
            help="a step for a line that has failed, and its test: 'the team is told {what}'",
        )
        step.add_argument("--model", action="store_true", help="a step that asks the model")
        step.add_argument(
            "--using",
            metavar="SENTENCE",
            help="a step that asks several models: '[writer] writes and [judge] checks'",
        )
        step.add_argument(
            "--once", metavar="TEMPLATE", help="the natural key of what the step does: '{text}'"
        )
        step.add_argument("--test", action="store_true", help="also tests/test_<name>.py")

    def run(self, args: argparse.Namespace) -> int:
        return make_step(
            args.name,
            args.keyword or "when",
            args.model,
            args.test,
            args.using,
            args.once,
            args.otherwise,
        )


def make_step(
    name: str,
    decorator: str,
    model: bool,
    test: bool,
    using: str | None = None,
    once: str | None = None,
    otherwise: str | None = None,
) -> int:
    if not NAME.match(name) or keyword.iskeyword(name):
        return shown.fail(
            "make step",
            Refusal(
                f"{name!r} is not a snake_case name (write_answer)",
                "The name becomes the name of a file and of a function.",
                SNAKE_CASE,
            ),
        )
    wrong = refused(using, once)
    if otherwise is not None:
        given = {"--model": model, "--using": using is not None, "--once": once is not None}
        others = [option for option, is_given in given.items() if is_given]
        wrong = refused_otherwise(otherwise)
        if others:
            wrong = Refusal(
                f"--otherwise does not go with {', '.join(others)}",
                "The step only says what is done instead of a line that failed.",
                f"Remove {' and '.join(others)}, or write the call into the step by hand.",
            )
        test = True  # the design asks for the step and its test
    if wrong is not None:
        return shown.fail("make step", wrong)
    model = model or using is not None  # the sentence says which model does what
    project = find_project(Path.cwd())
    if project is None:
        return shown.fail("make step", NO_PROJECT)
    step_file = project / "steps" / f"{name}.py"
    test_file = project / "tests" / f"test_{name}.py"
    for path in (step_file, test_file) if test else (step_file,):
        if path.exists():
            return shown.fail(
                "make step",
                Refusal(
                    f"{path.relative_to(project)} exists",
                    "The command never writes over a file.",
                    "Choose another name, or remove the file first.",
                ),
            )
    if otherwise is not None:
        source, tested, example = otherwise_sources(name, otherwise)
    else:
        source, example = step_source(
            name, decorator=decorator, model=model, using=using or "", once=once or ""
        )
        tested = test_source(name, example, model, using or "")
    # An OTHERWISE is no line of its own, so the core describes its step by the name.
    described = name if otherwise is not None else example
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
        test_file.write_text(tested)
        changes.wrote(test_file, existed=False)
    problems = check_step(project, described)
    file = str(step_file.relative_to(project))
    if not problems:
        shown.done(f"wrote the step {name}", "Edit its sentence and what it does.")
    shown.changes(changes)
    if test and not is_dependency(project / "pyproject.toml", "pytest"):
        shown.gap()
        said, how = "pytest is not a dependency of the project", "uv add --dev pytest"
        shown.tell(f"{said}: {how}", "missing", said, how)
    if problems:
        return _written_but(file, problems)
    if otherwise is not None:
        outputs = (
            "Its outputs take the place of those of the line: give them the same names and types."
        )
        shown.flow(
            f"\nin a flow, under the line that may fail:\n    {example}\n{outputs}",
            [example],
            "It stands under the line that may fail.",
            outputs,
        )
        command = f"uv run skein describe {name}"
    else:
        lines = [example]
        said = f"\nexample: {example}"
        if using or once:
            # A keyword such as `otherwise` may be the name of a step, but not of a line.
            lines.append(f"  AS [{'result' if is_reserved(name) else name}]")
            lines += [f"  {with_line(using)}"] if using else []
            lines += ["  ONCE for each text"] if once else []
            said += "\n\nin a flow:\n" + "\n".join(f"  {line}" for line in lines)
        bindings = "Put bindings of skein.toml in the [ ] of WITH."
        if using:
            said += f"\n{bindings}"
        shown.flow(said + ("\n" if using or once else ""), lines, *([bindings] if using else []))
        command = f'uv run skein describe "{example}"'
    first = "\n" if otherwise is not None else ""
    shown.next_step(f"{first}next: {command}", command)
    return 0


def _written_but(file: str, problems: list[Problem] | Exception) -> int:
    """The step stays, so that the person can correct it."""
    shown.gap(look.err())
    check = "uv run skein check"
    if isinstance(problems, Exception):
        found = f"{file} is written but: {type(problems).__name__}: {problems}"
        why = "The core cannot load the project."
        return shown.fail("make step", Refusal(found, why, f"Correct it, then: {check}"))
    for one in problems:
        do = f"{(one.hint or 'Edit the pattern').rstrip('.')}, then: {check}"
        look.problem(replace(one, message=f"{file} is written but: {one.message}", hint=do))
    return 2


command = MakeCommand()
