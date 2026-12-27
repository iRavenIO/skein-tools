"""What the commands of this package say, through `skein.look` of the core (docs/commands.md ·
What a command prints).

Each part has two forms. Where no terminal is, it is the line of every version, which a program may
read. A person in a terminal sees the word of a state or of a change first, and all that is said
begins in one column behind it."""

from __future__ import annotations

import re
import shlex
from collections.abc import Sequence
from dataclasses import fields
from pathlib import Path

from skein import look
from skein.look import Screen
from skein.look.say import ended as result_line
from skein.look.screen import columns_of

from skein_tools import runner
from skein_tools.project import Changes
from skein_tools.runner import Completed

WORD = 9  # columns of the first word with the gap behind it, as in the view of a run
MARKS = {"+": "new", "~": "changed"}
AGAIN = "Correct it, then run the command again."
CHECK = ["uv", "run", "skein", "check"]
LOOK_AT = ("warning", "missing", "extra", "wrong")  # bold: a person has something to do
# A line that a person copies into a shell. Not a sentence, which ends with a point, and not the
# words of a command of Skein, such as `skein check: no problems`.
SHELL = re.compile(
    r"(?!skein [a-z ]+: |.*[a-z]\.$)"
    r"(?:uv|skein|cd|git|docker|podman|read -s) \S.*"
)
# The same for skein.toml or .env. It cannot go on in a second line.
SETTING = re.compile(r"\w+ = \".*\"|SKEIN_[A-Z0-9_]+")
SHELL_WORD = re.compile(r"""(?:\\.|"[^"]*"|'[^']*'|\S)+""")


class Refusal(Exception):
    """The command cannot do it, and nothing was changed: what, why, and what to do now. `seen`
    is what a person sees in place of `what` and `do`, where a command stands inside a sentence of
    the lines that a program may read, or where it stands twice."""

    def __init__(self, what: str, why: str, do: str, seen: tuple[str, str] | None = None) -> None:
        super().__init__(what)
        self.what, self.why, self.do = what, why, do
        self.seen = seen or (what, do)


NO_PROJECT = Refusal(
    "no skein.toml here or above; run skein init",
    "A project is a folder with a skein.toml.",
    "Go to the folder of the project, or make one: uv run skein init demo",
    seen=(
        "no skein.toml here or above",
        "Go to the folder of the project, or make one: uv run skein init demo",
    ),
)
NO_UV = Refusal(
    "skein-tools needs uv: https://docs.astral.sh/uv/",
    "uv installs the packages of a project, and it is not on the PATH.",
    "Install uv, then run the command again.",
)


class _Page(Screen):
    """A stream of the core, on which every command to copy has room in a narrow terminal."""

    def command(self, text: str, indent: int = WORD) -> list[str]:
        """The form of the core: at the first column, below an empty line, and on behind a `\\`
        before an option. What is still wider goes on before a word; what stands in quotes is one
        word, also with an option in it."""
        if self.width is None or indent + columns_of(text) <= self.width:
            return [" " * indent + text]
        parts: list[list[str]] = [[]]
        for word in SHELL_WORD.findall(text):
            if word.startswith("--") and parts[0]:
                parts.append([])
            parts[-1].append(word)
        lines, line = [""], ""
        for left, part in zip(range(len(parts) - 1, -1, -1), parts, strict=True):
            if line and not self._has_room(line, " ".join(part), left):
                lines.append(f"{line} \\")
                line = " "
            for number, word in enumerate(part, 1):
                if number > 1 and not self._has_room(line, word, left + len(part) - number):
                    lines.append(f"{line} \\")
                    line = " "
                line = f"{line} {word}" if line else word
        return [*lines, line]

    def _has_room(self, line: str, more: str, left: int) -> bool:
        """`left`: how much comes behind it, so that a `\\` may have to stand there."""
        return self.width is None or columns_of(f"{line} {more}") + 2 * bool(left) <= self.width


def _page(screen: Screen) -> Screen:
    return _Page(**{one.name: getattr(screen, one.name) for one in fields(screen)})


def _out() -> Screen:
    return _page(look.out())


def _err() -> Screen:
    return _page(look.err())


# A sentence that ends with a command begins in lower case, as `see the runs with: skein runs`.
BEFORE_COMMAND = re.compile(r"[A-Z](?=[a-z ,][^:]*: (?:uv|skein|docker|podman) \S)")


def run_form(text: str) -> str:
    """The commands of Skein in a text as the person can run them: as the command in hand was
    started (`skein.look.command`)."""
    return text.replace("uv run skein ", look.command("skein "))


def _said_to_do(screen: Screen, do: str) -> str:
    do = run_form(do)
    return BEFORE_COMMAND.sub(lambda m: m[0].lower(), do, count=1) if screen.person else do


def fail(command: str, refusal: Refusal, status: int = 2) -> int:
    """The three lines of a failure on the error stream. Gives the exit status. The core leaves
    out the name of the command for a person."""
    screen = _err()
    what, do = refusal.seen if screen.person else (refusal.what, refusal.do)
    what = run_form(what)
    look.failure(f"skein {command}: {what}", refusal.why, _said_to_do(screen, do), screen=screen)
    return status


def fail_with_lines(command: str, refusal: Refusal) -> None:
    """A failure whose lines follow, such as those to copy into a file. A person reads the reason
    first, so that the lines stand right below the sentence that names them."""
    screen = _err()
    if not screen.person:
        fail(command, refusal)
        return
    what, do = refusal.seen
    look.failure(what, "", refusal.why, screen=screen)
    _put(screen, _placed(screen, _said_to_do(screen, do)), None)


def warn(command: str, refusal: Refusal) -> None:
    """The same three lines for what does not stop the command."""
    screen = _err()
    what = f"skein {command}: {refusal.what}"
    do = _said_to_do(screen, refusal.do)
    look.failure(what, refusal.why, do, word="warning", screen=screen)
    gap(screen)


def _word(screen: Screen, word: str) -> str:
    """The first column: a state as the core shows it; else bold for what a person must look at
    and dim for the rest. No word: only the space."""
    shown = screen.state(word)
    if shown == word:
        shown = screen.paint(word, "name" if word in LOOK_AT else "dim")
    return shown + " " * max(WORD - len(word), 1)


def _placed(screen: Screen, text: str) -> list[str]:
    """The lines of a text with the space before them. What a person copies stands at the first
    column, below an empty line, when it has no room in the second."""
    copied = text.strip()
    if SHELL.fullmatch(copied):
        return screen.command(copied, WORD)
    if SETTING.fullmatch(copied):
        wide = screen.width is not None and WORD + columns_of(copied) > screen.width
        return ["", copied] if wide and " " in copied else [" " * WORD + copied]
    return [" " * WORD + line for line in screen.wrap(text, WORD)]


def _put(screen: Screen, lines: Sequence[str], style: str | None) -> None:
    """Write lines of `_placed`. What stands at the first column is a group of its own."""
    for line in lines:
        if line:
            text = line.lstrip(" ")
            screen.write((line[: len(line) - len(text)] + screen.paint(text, style)).rstrip())
        else:
            screen.gap()
    if "" in lines:
        screen.end_group()


def _beside(screen: Screen, word: str, text: str, style: str | None = None) -> None:
    """The word, and the text in the column behind it. Nothing is cut."""
    first, *rest = _placed(screen, text)
    screen.write((_word(screen, word) + screen.paint(first[WORD:], style)).rstrip())
    _put(screen, rest if first else [first, *rest], style)


def _under(screen: Screen, text: str, style: str | None = "dim") -> None:
    """A line below. A command is not dim: a person types it."""
    copied = SHELL.fullmatch(text.strip()) or SETTING.fullmatch(text.strip())
    _put(screen, _placed(screen, text), None if copied else style)


def person() -> bool:
    """Whether a person reads the output as it is written."""
    return _out().person


def plain(text: str) -> None:
    """A line that only a program gets; a person sees it in another form."""
    if not person():
        _out().write(text)


def note(text: str) -> None:
    """Something to know."""
    tell(text, "note", text)


def gap(screen: Screen | None = None) -> None:
    """One empty line between two groups, for a person. None is written where one stands already,
    or where nothing stands above."""
    (screen or _out()).gap()


def done(text: str, *below: str, ends: bool = True) -> None:
    """For a person, before all else: what the command did. Its word is bold, as that of the
    result of a run, but not when a failure follows: then this is not how the command `ends`."""
    if person():
        if ends:
            result_line(_out(), "ok", text, below)
        else:
            look.say("ok", text, below)
        _out().end_group()


def result(line: str, text: str, *below: str, ends: bool = True) -> None:
    """`done`, with a `line` where no terminal is."""
    plain(line)
    done(text, *below, ends=ends)


def tell(line: str, word: str, text: str, *below: str, style: str | None = None) -> None:
    """`line` where no terminal is. A person sees the word, the text and the lines below it. They
    are dim, but for what to do about a word that a person must look at."""
    line, text, below = run_form(line), run_form(text), tuple(run_form(one) for one in below)
    screen = _out()
    if not screen.person:
        screen.write(line)
        return
    _beside(screen, word, text, style)
    for more in below:
        to_do = word in LOOK_AT and not more.endswith(":")  # with a colon it explains a command
        _under(screen, more, None if to_do else "dim")


def changes(made: Changes, *, failed: bool = False) -> None:
    """The files, then the commands that ran. A person sees the start of a long command; after a
    failure it is whole, to run it by hand, and all of it is on the error stream."""
    screen = _err() if failed else _out()
    if not screen.person:
        screen.write("\n".join([*(["Changed so far:"] if failed else []), *made.lines()]))
        return
    for path, mark in made.shown():
        _beside(screen, MARKS[mark], path)
    for args in made.commands:
        broke = args in made.broke
        # `skein check` has a row of its own, with what it said.
        if args in made.told or (args == CHECK and not failed):
            continue
        text = shlex.join(args) if failed else screen.fit(shlex.join(args), WORD)
        _beside(screen, "failed" if broke else "ran", text, None if failed or broke else "dim")


def next_step(
    line: str,
    command: str,
    what: str = "",
    *,
    before: str = "",
    failed: bool = False,
    as_is: bool = False,
) -> None:
    """The one step that is possible now: a command, and what it is for. A person sees dim what it
    is for, and the command below it, plain and alone on its line; `before` it stands the change of
    folder that it needs. Without a command there is only what to do. After a failure it is on the
    error stream. `as_is`: the command is of a new project, which only `uv run` can start."""
    if not as_is:
        line, command = run_form(line), run_form(command)
    screen = _err() if failed else _out()
    if not screen.person:
        screen.write(line)
        return
    screen.gap()
    steps = ((f"{what}:" if what and command else what, "dim"), (before, None), (command, None))
    for number, (text, style) in enumerate((t, s) for t, s in steps if t):
        _beside(screen, "" if number else "next", text, style)


def said(
    text: str, screen: Screen | None = None, word: str = "", style: str | None = "dim"
) -> None:
    """The words of another program, as they are. A person sees them dim, in the second column,
    and the name of the program in the first."""
    on = screen or _out()
    if not text.strip():
        return
    if not on.person:
        on.write(text.rstrip())
        return
    lines = [part for line in text.rstrip().splitlines() for part in on.wrap(line, WORD)]
    for number, line in enumerate(lines):
        on.write((_word(on, "" if number else word) + on.paint(line, style)).rstrip())


def run(args: Sequence[str], cwd: Path) -> Completed:
    """Run a program and take its output. A person sees which one runs, until it has ended. Call
    it at the beginning or behind a `gap`: the core is told that nothing stands above."""
    screen = _out()
    if screen.moves:
        screen.write(
            _word(screen, "running") + screen.paint(screen.fit(" ".join(args), WORD), "dim")
        )
    try:
        return runner.get().run(list(args), cwd)
    finally:
        screen.erase(1, empty=True)


def show(args: Sequence[str], cwd: Path) -> Completed:
    """Run a program that writes to the terminal itself. Its row comes when it has ended, with
    how it ended."""
    try:
        return runner.get().show(list(args), cwd)
    finally:
        gap()


def failed_run(
    command: str,
    args: Sequence[str],
    ended: Completed,
    made: Changes | None,
    why: str,
    do: str,
    status: int = 1,
) -> int:
    """A program failed: its own words, what was changed until then, and the failure."""
    screen = _err()
    text = ended.stderr or ended.stdout
    said(text, screen, args[0])
    screen.gap()
    if made:
        if list(args) in made.commands:
            made.broke.append(list(args))
        changes(made, failed=True)
    if screen.person and (made is None or list(args) not in made.commands):
        _beside(screen, "failed", shlex.join(args))
    # The whole command stands above, where a person can copy it.
    name = " ".join(args[:2] if screen.person else args)
    return fail(command, Refusal(f"{name} failed (exit {ended.code})", why, do), status)


def checked(project: Path) -> Completed:
    """Run `skein check` of the project and say how it ended."""
    screen = _out()
    screen.gap()
    ended = run(CHECK, project)
    texts = [text.rstrip() for text in (ended.stdout, ended.stderr) if text.strip()]
    if not screen.person:
        screen.write(f"\nskein check: {'ok' if ended.code == 0 else f'exit {ended.code}'}")
        for text in texts:
            screen.write(text)
        return ended
    if ended.code == 0 and len(texts) == 1 and "\n" not in texts[0]:
        _beside(screen, "ok", f"skein check: {texts[0]}")
        return ended
    _beside(screen, "ok" if ended.code == 0 else "failed", "skein check")
    for text in texts:
        if ended.code == 0:
            said(text, screen)
        else:
            _problems(screen, text)
    return ended


def _problems(screen: Screen, text: str) -> None:
    """The problems that `skein check` wrote for a program: its three lines each. The reason is
    dim, the patterns that come closest stand each on a line of its own."""
    before = ""
    for line in text.splitlines():
        reason = line.startswith("  ") and not before.startswith("  ")
        before = line
        head, found, patterns = line.partition("Closest patterns: ")
        if found and not head.strip():
            _under(screen, f"{head}{found.strip()}", None)
            for pattern in patterns.split("; "):
                _under(screen, f"{head}  {pattern}", None)
        else:
            _under(screen, line, "dim" if reason else None)


def flow(text: str, lines: Sequence[str], *below: str) -> None:
    """Lines of a flow, which a person copies as they are, and what is said about them."""
    screen = _out()
    if not screen.person:
        screen.write(text)
        return
    screen.gap()
    for number, line in enumerate(lines):
        screen.write(_word(screen, "" if number else "flow") + line)
    for more in below:
        _under(screen, more)
