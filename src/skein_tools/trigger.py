"""`skein trigger init`: the files that make a platform start the flows of the project
(docs/commands.md · trigger init). The core and the installed trigger writers make their content."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from skein import Skein, look
from skein.api.triggers import TriggerFiles
from skein.cli.common import stopped_by
from skein.model.plan import Problem
from skein.sdk.triggers import StartLine, load_triggers

from skein_tools import catalog, shown
from skein_tools.project import Changes, find_project
from skein_tools.requirements import requirement
from skein_tools.shown import NO_PROJECT, Refusal

# Path -> SHA-256 of what this command wrote. It is committed: a file that differs was edited, or
# is not ours.
RECORD = ".skein-triggers.json"
REFUSED = "R011"  # the core's code for a START line that no installed writer accepts


class TriggerCommand:
    help = "Write the files that start the flows by their START lines (trigger init)."

    def arguments(self, parser: argparse.ArgumentParser) -> None:
        what = parser.add_subparsers(dest="what", required=True, metavar="init")
        new = what.add_parser(
            "init",
            help="Write a crontab, CI jobs or workflows.",
            description="Write a crontab, CI jobs or workflows.",
        )
        new.add_argument(
            "--writer",
            action="extend",
            nargs="+",
            metavar="name",
            help="only these writers, such as crontab (default: every installed one)",
        )
        new.add_argument("--print", action="store_true", help="show the files, write nothing")
        new.add_argument(
            "--force", action="store_true", help="replace files that were edited or are not ours"
        )

    def run(self, args: argparse.Namespace) -> int:
        return trigger_init(args.writer, args.print, args.force)


def _fail(what: str, why: str, do: str) -> int:
    return shown.fail("trigger init", Refusal(what, why, do))


def trigger_init(names: list[str] | None, show: bool, force: bool) -> int:
    project = find_project(Path.cwd())
    if project is None:
        return shown.fail("trigger init", NO_PROJECT)
    try:
        sk = Skein(project)
        if sk.config.problems:
            stopped_by(sk.config.problems)
            return 2
        record = _record(project)
    except ValueError as error:
        return _fail(
            str(error),
            "The file says which files this command wrote, so none of yours is replaced.",
            "Take it back from git. Without it, a file that differs needs --force.",
        )
    try:
        files = sk.triggers(names)
    except ValueError as error:  # a name that is not installed
        known = [w for w in catalog.WRITERS if w.name in (names or []) and w.name in str(error)]
        do = "; ".join(_install(w) for w in known) or "Give an installed one after --writer."
        return _fail(str(error), "A writer comes with an installed package.", do)
    # A flow that cannot be read would lose its schedule, so nothing is written then.
    faults = [p for p in files.problems if p.code != REFUSED]
    if faults:
        look.problems(faults)
        shown.gap(look.err())
        return _fail(
            "nothing was written",
            "A flow that cannot be read would lose its schedule.",
            shown.AGAIN,
        )

    current = {path: _content(project / path) for path in files}
    written = False
    some, none = _missed(sk, names, files)
    ends = not none and not files.refused  # else a failure stands at the end
    if show:
        _print_files(files, current)
    else:
        outside = [p for p in files if not (project / p).resolve().is_relative_to(project)]
        if outside:
            return _fail(
                f"{', '.join(outside)}: a link leads out of the project",
                "The command writes in the folder of the project only.",
                "Remove the link, then run the command again.",
            )
        foreign = [
            path
            for path, content in files.items()
            if current[path] not in (None, content) and _hash(current[path]) != record.get(path)
        ]
        if foreign and not force:
            shown.fail_with_lines(
                "trigger init",
                Refusal(
                    "these files were edited, or this command did not write them",
                    "Nothing was written.",
                    "Keep your changes elsewhere, then add --force to replace them; "
                    "--print shows the new content. The files:",
                ),
            )
            shown.said("\n".join(f"  {path}" for path in foreign), look.err(), style=None)
            return 2
        written = _write(project, files, current, record, ends)
    if not files:
        text = "nothing to write: no START line for these writers"
        shown.result(text, text, ends=ends)
    _say_stale(_stale(project, sk, names, files, record))
    _say_some(some)
    if written and ends and shown.person():
        shown.next_step("", "", "read the first lines of each file, then commit them")
    if none:
        _say_none(none)
    if files.refused:
        refused = [p for p in files.problems if p.code == REFUSED]
        if not look.err().person:
            look.err().write()
        look.problems(_with_package(files.refused, refused))
        shown.gap(look.err())
        _fail(
            "no installed writer starts these flows",
            "Each START line needs a writer that knows it.",
            "Install the writer, or change the line, then run the command again.",
        )
    return 1 if none or files.refused else 0


def _say_stale(stale: list[str]) -> None:
    if not stale:
        return
    shown.gap()
    shown.plain("\nno START line asks for these files any more; remove them, or they go on:")
    said = "No START line asks for these files now. Remove them, or they go on."
    for path in stale:
        shown.tell(f"  {path}", "extra", path, *([said] if path == stale[-1] else []))


def _say_some(some: list[Missed]) -> None:
    """Another writer starts them, so this is no failure."""
    if some:
        shown.gap()
        shown.plain("\n" + "\n".join(line for one in some for line in one.lines()))
    if shown.person():
        for one in some:
            text = f"{', '.join(one.writers)} {_do(one.writers)} not start:"
            shown.tell("", "note", text, *(f"  {line}" for line in one.flows()))


def _say_none(none: Missed) -> None:
    err = look.err()
    if not err.person:
        err.write("\n" + "\n".join(none.lines()))
    for flow, others in none.missed:
        shown.gap(err)
        _fail(
            f"no writer that was asked starts {flow}",
            f"Its START line is for {', '.join(others)}.",
            f"Run the command for it too: uv run skein trigger init --writer {others[0]}",
        )


def _hash(content: str | None) -> str:
    return hashlib.sha256((content or "").encode()).hexdigest()


def _content(path: Path) -> str | None:
    """The text of the file, with the line ends that a writer gives. None without a file."""
    if not path.exists():
        return None
    return path.read_bytes().decode("utf-8", errors="replace").replace("\r\n", "\n")


def _record(project: Path) -> dict[str, str]:
    path = project / RECORD
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {str(name): str(value) for name, value in data["files"].items()}
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"{RECORD} cannot be read: restore it or remove it") from error


def _print_files(files: dict[str, str], current: dict[str, str | None]) -> None:
    for path, content in files.items():
        mark = "+" if current[path] is None else "=" if current[path] == content else "~"
        word = {**shown.MARKS, "=": "same"}[mark]
        shown.gap()
        shown.tell(f"{mark} {path}", word, path, style="name")
        shown.gap()
        look.out().write(content.rstrip("\n") if shown.person() else f"\n{content}")


def _write(
    project: Path,
    files: dict[str, str],
    current: dict[str, str | None],
    record: dict[str, str],
    ends: bool,
) -> bool:
    """Whether a file was written."""
    changes = Changes(project)
    for path, content in files.items():
        if current[path] != content:
            target = project / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            changes.wrote(target, existed=current[path] is not None)
    kept = {path: value for path, value in record.items() if (project / path).exists()}
    now = kept | {path: _hash(content) for path, content in files.items()}
    if now != record:
        target = project / RECORD
        existed = target.exists()
        target.write_text(json.dumps({"files": now}, indent=2, sort_keys=True) + "\n")
        changes.wrote(target, existed)
    if changes:
        shown.done("wrote the files that start the flows", ends=ends)
        shown.changes(changes)
        if ends:  # after a failure the next step is its correction
            shown.plain("\nnext: read the first lines of each file, then commit them")
    elif files:
        shown.result("up to date: " + ", ".join(files), "up to date", *files, ends=ends)
    return bool(changes)


def _stale(
    project: Path,
    sk: Skein,
    names: list[str] | None,
    files: Iterable[str],
    record: dict[str, str],
) -> list[str]:
    """The files of an earlier run that no installed writer gives now."""
    left = sorted(path for path in set(record) - set(files) if (project / path).exists())
    if not left or names is None:
        return left
    everything = sk.triggers()
    if any(p.code != REFUSED for p in everything.problems):
        return []  # a writer that cannot be asked may still want its file
    return [path for path in left if path not in everything]


@dataclass(frozen=True)
class Missed:
    """The flows that these writers do not start, each with the writers that do."""

    writers: list[str]
    missed: list[tuple[str, list[str]]]

    def flows(self) -> list[str]:
        return [f"{flow} ({', '.join(others)} {_do(others)})" for flow, others in self.missed]

    def lines(self) -> list[str]:
        head = f"{', '.join(self.writers)} {_do(self.writers)} not start:"
        return [head, *(f"  {line}" for line in self.flows())]


def _missed(
    sk: Skein, names: list[str] | None, files: TriggerFiles
) -> tuple[list[Missed], Missed | None]:
    """The flows that a writer which was asked does not start: those that another one of them
    starts, and those that only a writer starts that was not asked. The lines that no installed
    writer accepts are not among them."""
    refused = {start.flow for start in files.refused}
    flows = [start.flow for start in files.starts if start.flow not in refused]
    taken = {name: {start.flow for start in lines} for name, lines in files.accepted.items()}
    started = set().union(*taken.values())
    if set(flows) <= started:
        everybody = taken
    else:
        accepted = sk.triggers().accepted
        everybody = {name: {start.flow for start in lines} for name, lines in accepted.items()}

    def block(writers: list[str], missed: list[str]) -> Missed | None:
        if not missed:
            return None
        return Missed(
            writers,
            [(flow, [n for n, theirs in everybody.items() if flow in theirs]) for flow in missed],
        )

    some = [
        block([name], [flow for flow in flows if flow in started - own])
        for name, own in taken.items()
    ]
    none = block(list(taken), [flow for flow in flows if flow not in started])
    return [one for one in some if one is not None], none


def _do(names: list[str]) -> str:
    return "does" if len(names) == 1 else "do"


def _install(writer: catalog.Writer) -> str:
    return f'{writer.name} is in {writer.package}: uv add "{requirement(writer.package)}"'


def _with_package(refused: Sequence[StartLine], problems: Sequence[Problem]) -> list[Problem]:
    """The problems, with the package to install in place of the hint when the catalog knows one."""
    installed, _ = load_triggers()
    out = []
    for start, problem in zip(refused, problems, strict=True):
        module = start.step_id.partition(":")[0].partition(".")[0]
        writer = next((w for w in catalog.WRITERS if w.steps == module), None)
        if writer is not None and writer.name not in installed:
            problem = Problem(problem.code, problem.message, problem.location, _install(writer))
        out.append(problem)
    return out


command = TriggerCommand()
