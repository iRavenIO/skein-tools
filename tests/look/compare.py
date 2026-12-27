"""What differs between the answer of before and that of today, and which row of `changes.md`
allows it."""

from __future__ import annotations

import difflib
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from tests.look.capture import Answer

CHANGES = Path(__file__).parent / "changes.md"
ROW = re.compile(r"(?m)^\| `([a-z-]+)` \|")


def rows() -> list[str]:
    """The names of the rows of `changes.md`."""
    return ROW.findall(CHANGES.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Difference:
    """One line that went or came."""

    sign: str  # `-` or `+`
    stream: str  # `out` or `err`
    text: str

    def __str__(self) -> str:
        return f"{self.sign} {self.stream}: {self.text}"


def differences(before: Answer, now: Answer) -> Iterator[Difference]:
    for stream, old, new in (("out", before.out, now.out), ("err", before.err, now.err)):
        for line in difflib.ndiff(old.splitlines(), new.splitlines()):
            if line[0] in "-+":
                yield Difference(line[0], stream, line[2:])


def failures(text: str) -> list[tuple[str, str, str]]:
    """The failures in three lines: the last two are indented by two spaces."""
    lines = text.splitlines()
    return [
        (a, b, c)
        for a, b, c in zip(lines, lines[1:], lines[2:], strict=False)
        if a[:1].strip() and re.match(r"  \S", b) and re.match(r"  \S", c)
    ]


def _failure(one: Difference, before: Answer, now: Answer) -> bool:
    """The sentence of before is the first of the three lines, on the error stream."""
    said = set((before.out + before.err).splitlines())
    said |= {line.replace("uv run skein ", "skein ") for line in said}  # see `_started`
    kept = [found for found in failures(now.err) if found[0] in said]
    if one.sign == "+":
        return one.stream == "err" and any(one.text in found for found in kept)
    return any(one.text == found[0] for found in kept)


def _copied(one: Difference, before: Answer, now: Answer) -> bool:
    """A failure with lines to copy: its sentence ends before them, and they follow the three."""
    kept = [
        found
        for found in failures(now.err)
        if any(
            f"{found[0]}{end}" in before.err.splitlines()
            for end in (":", ", then:", ". Change them by hand, then run:")
        )
        and "failed (exit" not in found[0]
    ]
    if one.sign == "+":
        return one.stream == "err" and any(one.text in found for found in kept)
    return any(one.text.startswith(found[0]) for found in kept) or one.text.startswith(
        ("or use ", "  uv run skein migrate ")
    )


def _program(one: Difference, before: Answer, now: Answer) -> bool:
    """A program that failed: its sentence went below its words, and has no colon at its end."""
    said = set(before.err.splitlines())
    kept = [found for found in failures(now.err) if f"{found[0]}:" in said]
    if one.sign == "+":
        return one.stream == "err" and any(one.text in found for found in kept)
    return any(one.text == f"{found[0]}:" or f"  {one.text}" in found for found in kept)


PLACE = re.compile(r"^\S+:\d+:\d+: ")
CODE = re.compile(r" \([A-Z]\d{3}\)$")
HEAD = re.compile(
    r"skein make step: \S+ is written but:|Edit the pattern, then: uv run skein check"
    r"|correct skein\.toml first"
)


def _problem(one: Difference, before: Answer, now: Answer) -> bool:
    """A problem that the core found: the message of before, now with its place and its code."""

    def message(first: str) -> str:
        return CODE.sub("", PLACE.sub("", first)).rpartition("is written but: ")[2]

    kept = [found for found in failures(now.err) if message(found[0]) in before.err]
    if one.sign == "+":
        return one.stream == "err" and any(one.text in found for found in kept)
    return bool(kept) and (
        HEAD.fullmatch(one.text) is not None
        or any(message(first) in one.text or one.text.strip() in do for first, _, do in kept)
    )


def _hint(one: Difference, before: Answer, now: Answer) -> bool:
    """What to do stood on a line below the failure: it is its second and third line now."""
    return one.sign == "-" and any(
        one.text.lower() in f"{why.strip()} {do.strip()}".lower()
        for _, why, do in failures(now.err)
    )


UNSTARTED = re.compile(r"skein trigger init: no (installed )?writer .*starts ")


def _unstarted(one: Difference, before: Answer, now: Answer) -> bool:
    """The flows that no writer starts end with a failure of the command."""
    kept = [found for found in failures(now.err) if UNSTARTED.match(found[0])]
    if one.sign == "+":
        return one.stream == "err" and any(one.text in found for found in kept)
    return any(found[0].endswith(f": {one.text.rstrip(':')}") for found in kept)


def _editor(one: Difference, before: Answer, now: Answer) -> bool:
    """The list of the forms of `skein add` has `editor` at its end."""
    old, new = "tracer", "tracer|editor"
    lines = (before.out + before.err if one.sign == "+" else now.out + now.err).splitlines()
    other = one.text.replace(new, old) if one.sign == "+" else one.text.replace(old, new)
    return other != one.text and other in lines


def _secrets(one: Difference, before: Answer, now: Answer) -> bool:
    """`skein ci init` no longer asks for a secret that no flow needs."""
    none = "the flows need no secret"
    if one.stream != "out" or none not in now.out:
        return False
    if one.sign == "+":
        return one.text == none
    lines = before.out.splitlines()
    set_it = [n for n, line in enumerate(lines) if line.startswith("set SKEIN_")]
    return any(one.text in lines[n : n + 2] for n in set_it)


INTERNAL = re.compile(r"ran: uv run skein config \S+ --json")


def _internal(one: Difference, before: Answer, now: Answer) -> bool:
    """A call that the command makes for itself is not listed."""
    return one.sign == "-" and INTERNAL.fullmatch(one.text) is not None


def _one_step(one: Difference, before: Answer, now: Answer) -> bool:
    """`next` names what can be done now: not what the command has just done, not what stands
    before a correction, and after a failure nothing but the correction."""
    text = one.text.partition(" # ")[0].rstrip()
    checked = "\nskein check: exit " in now.out
    if one.sign == "+":
        return checked and text == "uv run skein check"
    if text == "uv run skein add driver model --use anthropic":
        return checked or "add driver model" not in now.out
    if text in ("uv run skein make step <name>",) or text.startswith("uv run skein run "):
        return checked
    return text.startswith("next: read the first lines") and "skein trigger init: " in now.err


def _alone(one: Difference, before: Answer, now: Answer) -> bool:
    """`uv init` is told to make a project of its own."""
    old, new = "--python 3.12", "--python 3.12 --no-workspace"
    text = one.text if one.sign == "-" else one.text.replace(new, old)
    other = text.replace(old, new) if one.sign == "-" else text
    return "uv init --bare" in text and other in (
        (now.out + now.err) if one.sign == "-" else (before.out + before.err)
    )


NAME = re.compile(r"\bskein-core\b")
GAP = re.compile(r" {2,}")


def _core(one: Difference, before: Answer, now: Answer) -> bool:
    """The package of the core has its new name, and the columns beside it stand wider."""

    def lines(text: str) -> set[str]:
        return {GAP.sub("  ", NAME.sub("skein", line)) for line in text.splitlines()}

    other = now if one.sign == "-" else before
    named = one.text if one.sign == "+" else " ".join((now.out + now.err).split())
    return "skein-core" in named and lines(one.text) <= lines(other.out + "\n" + other.err)


KNOWN = re.compile(r"(skein add driver: .*?known: )([^;]*)(;.*)?")


def _catalog(one: Difference, before: Answer, now: Answer) -> bool:
    """A failure that lists what the command knows has all of before, and more drivers. It is one
    of three lines now."""

    def listed(answer: Answer) -> list[tuple[str, set[str], str, list[str]]]:
        lines = answer.err.splitlines()
        found = ((KNOWN.fullmatch(line), lines[n : n + 3]) for n, line in enumerate(lines))
        return [(m[1], set(m[2].split(", ")), m[3] or "", three) for m, three in found if m]

    old, new = listed(before), listed(now)
    if len(old) != 1 or len(new) != 1:
        return False
    same = (old[0][0], old[0][2]) == (new[0][0], new[0][2])
    mine = new[0][3] if one.sign == "+" else old[0][3][:1]  # before it had three lines, one only
    return same and old[0][1] < new[0][1] and one.text in mine


def _setting(one: Difference, before: Answer, now: Answer) -> bool:
    """The lines to copy of a service name the setting that its driver has since. With one line
    more, the problem that the sentence quotes stands one line further down."""
    if "\n# env = []  #" not in now.err:
        return False
    if one.sign == "+" and one.text.startswith("# env = []  #"):
        return True
    old, new = "at line 18 ", "at line 19 "
    moved = Answer(before.out, before.err.replace(old, new), before.status)
    return _copied(Difference(one.sign, one.stream, one.text.replace(old, new)), moved, now)


CLASS_ONLY = ", forecast --use module:Class"


def _forecast(one: Difference, before: Answer, now: Answer) -> bool:
    """`forecast` has a provider: the list of the known drivers names it so, and the line to copy
    has no place for a class. Nothing else of a line may differ."""
    line = "uv run skein add driver forecast --use {}     # only for forecast"
    copied = {"-": line.format("<module:Class>"), "+": line.format("local")}
    if one.text == copied[one.sign]:
        return True
    if CLASS_ONLY not in before.err or CLASS_ONLY in now.err:
        return False
    old = Answer(before.out, before.err.replace(CLASS_ONLY, ""), before.status)
    return _catalog(Difference(one.sign, one.stream, one.text.replace(CLASS_ONLY, "")), old, now)


def _started(one: Difference, before: Answer, now: Answer) -> bool:
    """Without `uv run`, and in a job of a CI, a command of Skein is the plain command."""
    with_uv, plain = "uv run skein ", "skein "
    if one.sign == "-":
        other = one.text.replace(with_uv, plain)
        return with_uv in one.text and other in (now.out + now.err).splitlines()
    return any(
        line.replace(with_uv, plain) == one.text and with_uv in line
        for line in (before.out + before.err).splitlines()
    )


def _moved(one: Difference, before: Answer, now: Answer) -> bool:
    """`skein upgrade` moves a project from git addresses to PyPI, and says so."""
    if "from a git address to PyPI: " not in now.out:
        return False
    also = " pyproject.toml is also as it was."
    if one.sign == "-":
        return any(line == one.text + also for line in now.err.splitlines())
    return (
        "from a git address to PyPI: " in one.text
        or one.text == "~ pyproject.toml"
        or (one.stream == "err" and one.text.endswith(also))
    )


RULES: dict[str, Callable[[Difference, Answer, Answer], bool]] = {
    "failure": _failure,
    "copied": _copied,
    "program": _program,
    "problem": _problem,
    "hint": _hint,
    "not-started": _unstarted,
    "editor": _editor,
    "secrets": _secrets,
    "internal": _internal,
    "one-step": _one_step,
    "alone": _alone,
    "core": _core,
    "drivers": _catalog,
    "env": _setting,
    "started": _started,
    "forecast": _forecast,
    "moved": _moved,
}


def named(before: Answer, now: Answer) -> tuple[set[str], list[str]]:
    """The rows that allow the differences, and the differences that no row allows."""
    used: set[str] = set()
    rest: list[str] = []
    for one in differences(before, now):
        row = next((name for name, rule in RULES.items() if rule(one, before, now)), None)
        if row is None:
            rest.append(str(one))
        else:
            used.add(row)
    return used, rest
