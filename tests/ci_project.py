"""A small project whose flows `skein ci init` can plan and a test can run: steps of its own
and a model binding whose key is the one secret."""

from __future__ import annotations

from pathlib import Path

SECRET = "SKEIN_DRIVERS__MODEL__API_KEY"

TOML = """\
[project]
name = "demo"

[use]
steps = ["steps/"]

[drivers.model]
use = "skein_drivers_model.anthropic:AnthropicModel"
contract = "skein_drivers_model:Model"
"""

STEPS = """\
from pathlib import Path
from typing import Any

from skein import Result, Retry, given, then, wait, when

WORD = {"word": "A word."}
TEXT = {"value": "required|text"}


@given("note {word}", params=WORD, outputs=TEXT)
def note(ctx: Any, word: str) -> Result:
    \"\"\"Note a word.\"\"\"
    return Result(0, outputs={"value": word})


@when("need {word}", params=WORD, outputs=TEXT, retry=Retry(attempts=1, delay="1s"))
def need(ctx: Any, word: str) -> Result:
    \"\"\"Fail as long as the project has no file of this name.\"\"\"
    if not Path(word).exists():
        raise RuntimeError(f"no {word}")
    return Result(0, outputs={"value": word})


@then("ask {word}", params=WORD, drivers={"model": ["structured"]}, outputs=TEXT)
def ask(ctx: Any, word: str) -> Result:
    \"\"\"Answer without a call of the model.\"\"\"
    return Result(0, outputs={"value": word})


@given("quote", outputs=TEXT)
def quote(ctx: Any) -> Result:
    \"\"\"A text with quotes and marks of a shell.\"\"\"
    return Result(0, outputs={"value": "say \\"it's\\" $(touch pwned)"})


@wait("until {word}", params=WORD, poll="1s")
def until(ctx: Any, word: str) -> Result | bool:
    \"\"\"Not done at the first check, as an approval that is not given yet.\"\"\"
    seen = Path(f"{word}.seen")
    if not seen.exists():
        seen.write_text("seen")
        return False
    return Result(0)


@then("send {word}", params=WORD, outputs=TEXT)
def send(ctx: Any, word: str) -> Result:
    \"\"\"Send a word.\"\"\"
    return Result(0, outputs={"value": word})
"""


def project_files(root: Path, flow: str) -> Path:
    """The files of the project, with `flow` as flows/one.skein. Gives the flows folder."""
    for name, text in {
        "skein.toml": TOML,
        "steps/words.py": STEPS,
        "config/drivers/model.yaml": "model: some-model\n",
        "flows/one.skein": flow,
    }.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root / "flows"
