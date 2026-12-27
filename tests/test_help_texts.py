"""The help of these commands (D2, review point 12): every command says what it does, no word
for a value repeats the name of its option, and no text is left unfinished."""

from __future__ import annotations

import argparse
from collections.abc import Iterator

from skein.cli import _commands
from skein.cli.arguments import parser_of

OURS = ("init", "make", "add", "upgrade", "ci", "image", "doctor", "trigger")


def commands(parser: argparse.ArgumentParser) -> Iterator[argparse.ArgumentParser]:
    yield parser
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for one in action.choices.values():
                yield from commands(one)


def ours() -> Iterator[argparse.ArgumentParser]:
    top = parser_of(_commands)
    subs = next(a for a in top._actions if isinstance(a, argparse._SubParsersAction))
    for name in OURS:
        yield from commands(subs.choices[name])


def test_every_command_says_what_it_does() -> None:
    assert [one.prog for one in ours() if not one.description] == []


def test_every_value_has_a_word_of_its_own_and_every_text_is_whole() -> None:
    wrong = []
    for parser in ours():
        for action in parser._actions:
            if isinstance(action, argparse._SubParsersAction) or action.dest in ("help", "color"):
                continue
            option = action.option_strings[0] if action.option_strings else ""
            text = action.help or ""
            if option and action.nargs != 0:
                word = action.metavar if isinstance(action.metavar, str) else action.dest.upper()
                if word.upper() == option.lstrip("-").upper():
                    wrong.append((parser.prog, option, "repeats itself"))
            if "%(" in text or (action.choices and not text):
                wrong.append((parser.prog, option or action.dest, text))
    assert wrong == []
