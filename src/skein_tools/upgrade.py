"""`skein upgrade`: every Skein package of a project together (docs/commands.md). A project that
still takes them from git addresses is moved to their names on PyPI first."""

from __future__ import annotations

import argparse
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from skein import look
from skein.look import Cell

from skein_tools import catalog, runner, shown
from skein_tools.project import Changes, find_project
from skein_tools.requirements import Moved, normalize, requirement, requirement_names, to_names
from skein_tools.shown import NO_PROJECT, NO_UV, Refusal

SYNC = ["uv", "sync"]
# Run by the new core, after `uv sync`. Each may run twice; it changes old forms only.
MIGRATIONS = [["uv", "run", "skein", "migrate", what] for what in ("with", "requires")]
MIGRATIONS_SINCE = (0, 7)
NARROW = 72  # columns that the table of two versions and two commits needs


class UpgradeCommand:
    help = "Upgrade every Skein package of the project together."

    def arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--dry-run", action="store_true", help="print the uv commands and change nothing"
        )

    def run(self, args: argparse.Namespace) -> int:
        return upgrade(args.dry_run)


@dataclass(frozen=True)
class Locked:
    version: str
    commit: str  # short; empty for a package that does not come from git

    def __str__(self) -> str:
        return "  ".join(part for part in (self.version, self.commit) if part)


def _is_skein(name: str) -> bool:
    return name.startswith("skein-")


def _lock_path(project: Path) -> Path:
    """The `uv.lock` that uv writes: of the workspace the project is in, else its own."""
    for folder in (project, *project.parents):
        path = folder / "pyproject.toml"
        if path.is_file():
            tool = tomllib.loads(path.read_text(encoding="utf-8")).get("tool", {})
            if "workspace" in tool.get("uv", {}):
                return folder / "uv.lock"
    return project / "uv.lock"


def _locked(path: Path) -> dict[str, Locked]:
    """The Skein packages of `uv.lock` that come from git or an index, not from a folder."""
    if not path.is_file():
        return {}
    data: dict[str, Any] = tomllib.loads(path.read_text(encoding="utf-8"))
    found = {}
    for package in data.get("package", []):
        name, source = normalize(str(package.get("name", ""))), package.get("source", {})
        if _is_skein(name) and ("git" in source or "registry" in source):
            commit = str(source.get("git", "")).partition("#")[2][:8]
            found[name] = Locked(str(package.get("version", "")), commit)
    return found


def _moves(files: list[Path]) -> dict[Path, Moved]:
    """What each `pyproject.toml` becomes: the workspace's first, as its sources count for the
    members too."""
    found: dict[Path, Moved] = {}
    gone: list[str] = []
    for path in files:
        if path.is_file():
            found[path] = to_names(path.read_text(encoding="utf-8"), gone)
            gone += found[path].moved
    return found


def _say_moves(moves: dict[Path, Moved], dry_run: bool) -> None:
    moved = list(dict.fromkeys(name for one in moves.values() for name in one.moved))
    pinned = list(dict.fromkeys(name for one in moves.values() for name in one.pinned))
    if moved:
        how = "would move" if dry_run else "moves"
        shown.note(f"{how} from a git address to PyPI: {', '.join(moved)}")
    if pinned:
        shown.note(
            f"keeps a git address with a tag or a commit: {', '.join(pinned)}; "
            "remove it to take the package from PyPI"
        )


def _restore(path: Path, before: bytes | None) -> None:
    if before is None:
        path.unlink(missing_ok=True)
    elif not path.is_file() or path.read_bytes() != before:
        path.write_bytes(before)


def _change(old: Locked | None, new: Locked | None) -> str:
    if new is None:
        return "not in uv.lock any more" if old else "not in uv.lock"
    if old is None:
        return f"new  {new}"
    if old == new:
        return "unchanged"
    parts = []
    if old.commit != new.commit:
        parts.append(f"{old.commit or 'no commit'} -> {new.commit or 'no commit'}")
    if old.version != new.version:
        parts.append(f"{old.version} -> {new.version}")
    return "  ".join(parts)


def upgrade(dry_run: bool) -> int:
    project = find_project(Path.cwd())
    if project is None:
        return shown.fail("upgrade", NO_PROJECT)
    pyproject = project / "pyproject.toml"
    if not pyproject.is_file():
        return shown.fail(
            "upgrade",
            Refusal(
                f"no pyproject.toml in {project}",
                "It has the packages of the project.",
                "Make one with: uv init --bare",
            ),
        )
    lock = _lock_path(project)
    old = _locked(lock)
    names = [name for name in requirement_names(pyproject) if _is_skein(name)]
    names += sorted(set(old) - set(names))
    if not names:
        return shown.fail(
            "upgrade",
            Refusal(
                "no Skein package in pyproject.toml or uv.lock",
                "So there is nothing to upgrade.",
                f'Add the core: uv add "{requirement(catalog.CORE)}"',
            ),
        )
    if runner.get().which("uv") is None:
        return shown.fail("upgrade", NO_UV)

    commands = [
        ["uv", "lock", *(part for name in names for part in ("--upgrade-package", name))],
        SYNC,
    ]
    before_it = [f"  {name}  {old.get(name, 'not in uv.lock')}" for name in names]
    shown.plain("\n".join(["before:", *before_it]))
    moves = _moves(list(dict.fromkeys([lock.parent / "pyproject.toml", pyproject])))
    if dry_run:
        _say_moves(moves, dry_run)
        _dry_run(names, old, [*commands, *MIGRATIONS])
        return 0

    before = lock.read_bytes() if lock.is_file() else None
    edited = {path: one.text for path, one in moves.items() if one.text is not None}
    kept = {path: path.read_bytes() for path in edited}
    changes = Changes(project)

    def put_back() -> None:
        _restore(lock, before)
        for path, data in kept.items():
            _restore(path, data)

    try:
        for path, text in edited.items():
            path.write_text(text, encoding="utf-8")
        for args in commands:
            ended = shown.run(args, project)
            changes.ran(args, ended.code)
            if ended.code != 0:
                put_back()
                return _failed(args, ended, bool(edited))
    except BaseException:  # also Ctrl-C: the files must not stay half upgraded
        put_back()
        raise
    for path in edited:
        changes.wrote(path, existed=True)

    new = _locked(lock)
    every = list(dict.fromkeys([*names, *new]))
    lines = [f"  {name}  {_change(old.get(name), new.get(name))}" for name in every]
    shown.plain("\n".join(["\nafter:", *lines]))
    after = lock.read_bytes() if lock.is_file() else None
    changes.wrote(lock, existed=before is not None, changed=after != before)
    told = _migrate(project, changes) if _has_migrations(new.get(catalog.CORE)) else []
    left = [one.args for one in told if one.left]
    if shown.person():
        _say_versions(every, old, new, ends=not left)
        shown.gap()
        for one in told:
            word = "failed" if one.left else "ran"
            shown.tell("", word, " ".join(one.args), *one.lines)
    _say_moves(moves, dry_run)
    shown.plain("")
    shown.gap()
    shown.changes(changes)
    if left:
        shown.gap(look.err())
        return shown.fail(
            "upgrade",
            Refusal(
                "the packages are upgraded, but some lines keep an old form",
                "A migration leaves a line that it cannot change without a doubt.",
                "Change them by hand, then run: " + " && ".join(" ".join(args) for args in left),
            ),
            status=1,
        )
    command = "uv run skein check"
    shown.next_step(f"\nnext: {command}", command)
    return 0


def _dry_run(names: list[str], old: dict[str, Locked], commands: list[list[str]]) -> None:
    lines = [" ".join(args) for args in commands]
    shown.plain("\n".join(["\nwould run:", *(f"  {line}" for line in lines)]))
    if not shown.person():
        return
    shown.done("this is a dry run: nothing is changed")
    _table([[name, *_cells(old.get(name))] for name in names], ("package", "version", "commit"))
    shown.gap()
    for line in lines:
        shown.tell("", "plan", line)
    shown.next_step("", "uv run skein upgrade", "do it with")


def _cells(found: Locked | None) -> tuple[str | Cell, str | Cell]:
    if found is None:
        return Cell("not in uv.lock", "dim"), ""
    return found.version, Cell(found.commit, "dim")


def _table(rows: list[list[str | Cell]], heads: tuple[str, ...]) -> None:
    screen = look.out()
    for line in look.table(screen, rows, heads):
        screen.write(line)


def _say_versions(
    names: list[str], old: dict[str, Locked], new: dict[str, Locked], ends: bool
) -> None:
    """What each package was and is, for a person: first how many have moved."""
    moved = [name for name in names if old.get(name) != new.get(name)]
    shown.done(
        f"upgraded {len(moved)} of {len(names)} packages" if moved else "every package is current",
        ends=ends,
    )
    width = look.out().width
    if width is not None and width < NARROW:
        for name in names:
            was, now = old.get(name), new.get(name)
            word = "kept" if was == now else "changed" if was and now else "new"
            shown.tell("", word, name, *([] if was == now else _change(was, now).split("  ")))
        return
    rows: list[list[str | Cell]] = []
    for name in names:
        was, now = old.get(name), new.get(name)
        same = (Cell("unchanged", "dim"), "") if was == now else _cells(now)
        rows.append([name, *_cells(was), *same])
    _table(rows, ("package", "before", "", "now", ""))


def _has_migrations(core: Locked | None) -> bool:
    """A requirement that names an old tag keeps a core without them."""
    found = re.match(r"(\d+)\.(\d+)", core.version) if core else None
    return found is not None and (int(found[1]), int(found[2])) >= MIGRATIONS_SINCE


@dataclass(frozen=True)
class Migrated:
    """What one migration said, and whether it `left` a line in its old form."""

    args: list[str]
    lines: list[str]
    left: bool

    @property
    def name(self) -> str:
        return " ".join(self.args[2:])


def _migrate(project: Path, changes: Changes) -> list[Migrated]:
    """Run the migrations. A person sees what they say later, below the result: it is known only
    now whether the command ends well."""
    told = []
    for args in MIGRATIONS:
        ended = shown.run(args, project)
        changes.ran(args, ended.code)
        changes.told.append(args)  # its row has what it said
        texts = [ended.stdout, ended.stderr if ended.code else ""]  # uv writes its progress there
        lines = [line for line in "\n".join(texts).splitlines() if line.strip()]
        one = Migrated(args, lines, ended.code != 0)
        shown.plain("\n".join([f"\n{one.name}:", *(f"  {line}" for line in lines)]))
        told.append(one)
    return told


def _failed(args: list[str], ended: runner.Completed, moved: bool) -> int:
    why = "uv.lock was not changed: it is as it was before the command."
    if moved:
        why += " pyproject.toml is also as it was."
    do = shown.AGAIN
    if args == SYNC:
        do = "The installed packages may be changed; uv sync installs those of uv.lock."
        if look.err().person:
            do = "The installed packages may be changed. To install those of uv.lock: uv sync"
    return shown.failed_run("upgrade", args, ended, None, why, do, status=2)


command = UpgradeCommand()
