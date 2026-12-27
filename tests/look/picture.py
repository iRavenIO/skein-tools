"""What a person sees: the output of a command in a made-up terminal of a given width.

A small screen reads what the command writes, also when it takes a line away again, and gives the
lines that stand there at the end, with their colours."""

from __future__ import annotations

import fcntl
import os
import pty
import re
import select
import struct
import subprocess
import termios
from pathlib import Path

from tests.look.capture import FOLDER, Case, command, environment, made_up, prepare, settled

SILENT_S = 120
COLOR = re.compile(r"\x1b\[[0-9;]*m")
_CODE = re.compile(r"\x1b\[([0-9;]*)([A-Za-z])")


def screen_of(text: str) -> list[str]:
    """The lines on the screen after `text`: colours, line ends, going up and clearing."""
    lines, at = [""], 0
    fresh = True  # what is written now replaces the line
    position = 0
    while position < len(text):
        code = _CODE.match(text, position)
        char = text[position]
        if code is not None and code[2] == "A":
            at, fresh = max(at - int(code[1] or 1), 0), True
        elif code is not None and code[2] == "J":
            lines[at:] = [""]
        elif code is not None and code[2] == "m":
            lines[at] = ("" if fresh else lines[at]) + code[0]
            fresh = False
        elif code is None and char == "\n":
            at, fresh = at + 1, True
            if at == len(lines):
                lines.append("")
        elif code is None and char == "\r":
            fresh = text[position + 1 : position + 2] not in ("\n", "\r")
        elif code is None:
            lines[at] = ("" if fresh else lines[at]) + char
            fresh = False
        position += len(code[0]) if code is not None else 1
    return lines[:-1] if not lines[-1] else lines


def raw(case: Case, folder: Path, width: int) -> str:
    """All that the command writes, both streams, in a terminal of that width."""
    here = prepare(case, folder)
    ours, theirs = pty.openpty()
    fcntl.ioctl(theirs, termios.TIOCSWINSZ, struct.pack("HHHH", 40, width, 0, 0))
    process = subprocess.Popen(
        command(case, case.arguments),
        cwd=here,
        env={**environment(case), "TERM": "xterm-256color", FOLDER: str(folder)},
        stdin=subprocess.DEVNULL,
        stdout=theirs,
        stderr=theirs,
        close_fds=True,
    )
    os.close(theirs)
    parts = []
    while True:
        if not select.select([ours], [], [], SILENT_S)[0]:
            process.kill()
            raise TimeoutError(f"{case.name} wrote nothing for {SILENT_S} s")
        try:
            part = os.read(ours, 65536)
        except OSError:  # Linux: the other end is closed
            break
        if not part:
            break
        parts.append(part)
    process.wait(timeout=120)
    os.close(ours)
    return b"".join(parts).decode(errors="replace")


def picture(case: Case, folder: Path, width: int) -> str:
    """The screen when the command has ended, with the codes of its colours."""
    lines = screen_of(raw(case, folder, width))
    text = "\n".join(line.rstrip() for line in lines) + "\n"
    return settled(made_up(text, folder), folder)


def plain(text: str) -> str:
    return COLOR.sub("", text)
