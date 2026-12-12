"""The project's files: find the project, and edit `skein.toml`, YAML settings,
`.env.example` and `.gitignore` without losing comments or order. Every function is
idempotent and says whether it changed the file."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import tomlkit
import yaml
from tomlkit.items import Table

SKEIN_TOML = "skein.toml"


def find_project(start: Path) -> Path | None:
    """The nearest ancestor of `start` (itself included) with a `skein.toml`."""
    here = start.resolve()
    for folder in (here, *here.parents):
        if (folder / SKEIN_TOML).is_file():
            return folder
    return None


def _write_if_changed(path: Path, text: str) -> bool:
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return True


def _table(parent: Any, name: str, *, super_table: bool = False) -> Table:
    found = parent.get(name)
    if found is None:
        found = tomlkit.table(is_super_table=super_table)
        parent[name] = found
    if not isinstance(found, Table):
        raise ValueError(f"{name} in {SKEIN_TOML} is not a table")
    return found


def bind_driver(
    toml_path: Path, binding: str, use: str, contract: str | None = None
) -> tuple[bool, str | None]:
    """Set `[drivers.<binding>] use`. A `contract` is written when given and removed when
    the new `use` is not a fake. Returns whether the file changed and the old `use`."""
    doc = tomlkit.parse(toml_path.read_text(encoding="utf-8"))
    table = _table(_table(doc, "drivers", super_table=True), binding)
    old = table.get("use")
    table["use"] = use
    if contract is not None:
        table["contract"] = contract
    elif not use.startswith("fake:") and "contract" in table:
        del table["contract"]
    changed = _write_if_changed(toml_path, tomlkit.dumps(doc))
    return changed, None if old is None else str(old)


def bound(toml_path: Path) -> dict[str, str]:
    """Every binding of `skein.toml` and its `use`."""
    doc = tomlkit.parse(toml_path.read_text(encoding="utf-8"))
    drivers = doc.get("drivers") or {}
    return {str(name): str(table.get("use", "")) for name, table in drivers.items()}


def use_steps(toml_path: Path, package: str) -> bool:
    """Append `package` to `[use] steps`, once. Without `steps`, the list starts from the
    core's default (`"steps/"` when the folder exists)."""
    doc = tomlkit.parse(toml_path.read_text(encoding="utf-8"))
    use = _table(doc, "use")
    steps = use.get("steps")
    if steps is None:
        default = ["steps/"] if (toml_path.parent / "steps").is_dir() else []
        steps = tomlkit.array()
        steps.extend(default)
        use["steps"] = steps
    if package in [str(item) for item in steps]:
        return False
    steps.append(package)
    return _write_if_changed(toml_path, tomlkit.dumps(doc))


def merge_yaml(path: Path, values: Mapping[str, Any], comments: Mapping[str, str]) -> bool:
    """Add the top-level keys of `values` that the file does not have, each after its
    comment. A key that exists keeps its value; the rest of the file is not touched. A
    value of None is written empty (`key:`)."""
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    existing = yaml.safe_load(text) if text.strip() else None
    if existing is None:  # empty, or comments only
        existing = {}
    if not isinstance(existing, dict):
        raise ValueError(f"{path} is not a mapping")
    added: list[str] = []
    for key, value in values.items():
        if key in existing:
            continue
        comment = comments.get(key)
        if comment:
            added.extend(f"# {line}".rstrip() for line in comment.splitlines())
        if value is None:
            added.append(f"{key}:")
        else:
            added.append(yaml.safe_dump({key: value}, default_flow_style=False).rstrip())
    if not added:
        return False
    if text and not text.endswith("\n"):
        text += "\n"
    return _write_if_changed(path, text + "\n".join(added) + "\n")


def set_yaml_key(path: Path, key: str, value: Any, comment: str = "") -> bool:
    """Set the top-level `key` to `value`: its line (and any indented lines under it) is
    replaced in place; a missing key is added at the end after `comment`."""
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    line = yaml.safe_dump({key: value}, default_flow_style=False).rstrip()
    lines = text.splitlines()
    start = next(
        (i for i, item in enumerate(lines) if re.match(rf"{re.escape(key)}\s*:", item)), None
    )
    if start is None:
        return merge_yaml(path, {key: value}, {key: comment} if comment else {})
    end = start + 1
    while end < len(lines) and lines[end].startswith((" ", "\t")):
        end += 1
    lines[start:end] = line.splitlines()
    return _write_if_changed(path, "\n".join(lines) + "\n")


def _add_lines(path: Path, lines: Iterable[str], present: Any) -> list[str]:
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    have = text.splitlines()
    added = [line for line in dict.fromkeys(lines) if not present(have, line)]
    if added:
        if text and not text.endswith("\n"):
            text += "\n"
        _write_if_changed(path, text + "\n".join(added) + "\n")
    return added


def add_env_example(path: Path, names: Iterable[str]) -> list[str]:
    """Add `NAME=` for every name the file does not have yet; never a value."""

    def present(have: list[str], line: str) -> bool:
        name = line.removesuffix("=")
        return any(h.strip().split("=", 1)[0].strip() == name for h in have)

    return [line.removesuffix("=") for line in _add_lines(path, [f"{n}=" for n in names], present)]


def add_gitignore(path: Path, lines: Iterable[str]) -> list[str]:
    """Add the lines the file does not have yet."""
    return _add_lines(path, lines, lambda have, line: line in (h.strip() for h in have))


@dataclass
class Changes:
    """What a command changed: one line per file (`+` new, `~` changed) and the `uv`
    commands it ran, printed at the end, or when it fails after changing something."""

    root: Path
    files: dict[Path, str] = field(default_factory=dict)
    commands: list[list[str]] = field(default_factory=list)

    def before(self, path: Path) -> bool:
        """Call before writing `path`; gives whether it exists."""
        return path.exists()

    def wrote(self, path: Path, existed: bool, changed: bool = True) -> None:
        if changed and path not in self.files:
            self.files[path] = "~" if existed else "+"

    def ran(self, args: list[str]) -> None:
        self.commands.append(list(args))

    def lines(self) -> list[str]:
        out = []
        for path, mark in self.files.items():
            try:
                shown = path.relative_to(self.root)
            except ValueError:
                shown = path
            out.append(f"{mark} {shown}")
        out.extend(f"ran: {' '.join(args)}" for args in self.commands)
        return out

    def __bool__(self) -> bool:
        return bool(self.files or self.commands)
