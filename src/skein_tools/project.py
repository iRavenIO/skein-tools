"""The project's files: find the project, and edit `skein.toml`, YAML settings,
`.env.example` and `.gitignore` without losing comments or order. Every function is
idempotent and says whether it changed the file."""

from __future__ import annotations

import re
import shlex
import tomllib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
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


def _table(parent: Any, name: str, *, super_table: bool = False, file: str = SKEIN_TOML) -> Table:
    found = parent.get(name)
    if found is None:
        found = tomlkit.table(is_super_table=super_table)
        parent[name] = found
    if not isinstance(found, Table):
        raise ValueError(f"{name} in {file} is not a table")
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


def with_tables(text: str, tables: str, order: str | None = None) -> str:
    """`skein.toml` with `tables` at its end, and the instance `order` in `[executors] order`,
    if there is an order. Raises ValueError when that would change anything else."""
    before = tomllib.loads(text)
    doc = tomlkit.parse(text.rstrip("\n") + "\n\n" + tables if text.strip() else tables)
    listed = doc.get("executors", {}).get("order") if order is not None else None
    if order is not None and listed is not None and order not in listed:
        listed.append(order)
    edited = tomlkit.dumps(doc)
    if not _contains(tomllib.loads(edited), before):
        raise ValueError("the rest of the file would change")
    return edited


def _contains(new: Any, old: Any) -> bool:
    """Whether every table, key and item of `old` is in `new`."""
    if isinstance(old, dict):
        return isinstance(new, dict) and all(k in new and _contains(new[k], old[k]) for k in old)
    if isinstance(old, list):
        return isinstance(new, list) and new[: len(old)] == old
    return bool(new == old)


def add_tables(toml_path: Path, tables: str, order: str | None = None) -> bool:
    edited = with_tables(toml_path.read_text(encoding="utf-8"), tables, order)
    return _write_if_changed(toml_path, edited)


def stands_alone(pyproject: Path) -> None:
    """Give the project an empty `[tool.uv.workspace]`, so that `uv` takes it as its own root and
    never as a part of a project in a folder above."""
    text = pyproject.read_text(encoding="utf-8") if pyproject.is_file() else ""
    if text and "[tool.uv.workspace]" not in text:
        pyproject.write_text(f"{text.rstrip()}\n\n[tool.uv.workspace]\n", encoding="utf-8")


def workspace_of(folder: Path) -> tuple[Path, str] | None:
    """The `pyproject.toml` above whose workspace takes `folder` in as a member, and the folder
    as that file would name it."""
    for above in folder.parents:
        path = above / "pyproject.toml"
        if not path.is_file():
            continue
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
            continue  # uv says what is wrong with it
        workspace = data.get("tool", {}).get("uv", {}).get("workspace")
        if not isinstance(workspace, dict):
            continue
        parts = folder.relative_to(above).parts
        members = any(_covers(one, parts) for one in workspace.get("members", []))
        excluded = any(_covers(one, parts) for one in workspace.get("exclude", []))
        if members and not excluded:
            return path, "/".join(parts)
    return None


def _covers(pattern: str, parts: tuple[str, ...]) -> bool:
    """A glob of a workspace: `*` stays in one folder, `**` stands for any number of them."""
    wanted = [one for one in pattern.split("/") if one not in ("", ".")]
    if not wanted:
        return not parts
    if wanted[0] == "**":
        rest = "/".join(wanted[1:])
        return any(_covers(rest, parts[n:]) for n in range(len(parts) + 1))
    return (
        bool(parts)
        and fnmatchcase(parts[0], wanted[0])
        and _covers("/".join(wanted[1:]), parts[1:])
    )


def use_managed_python(pyproject: Path) -> bool:
    """Tell uv to use its own Python: the one from python.org for macOS cannot load SQLite
    extensions, which `drivers.vectors` needs."""
    text = pyproject.read_text(encoding="utf-8") if pyproject.is_file() else ""
    document = tomlkit.parse(text)
    tool = _table(document, "tool", super_table=True, file=pyproject.name)
    _table(tool, "uv", file=pyproject.name)["python-preference"] = "only-managed"
    return _write_if_changed(pyproject, tomlkit.dumps(document))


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


DEFAULTS_HEAD = "# These settings have a value already. Remove the first # to set another one."


def name_yaml_defaults(path: Path, values: Mapping[str, Any], comments: Mapping[str, str]) -> bool:
    """Name each setting of `values` that the file does not name yet, as `# key: value` after its
    comment. The file says the same as before."""
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    lines: list[str] = []
    for key, value in values.items():
        if re.search(rf"^(?:# )?{re.escape(key)}\s*:", text, flags=re.M):
            continue
        lines.extend(f"# {line}".rstrip() for line in comments.get(key, "").splitlines())
        if value is None:
            lines.append(f"# {key}:")
        elif isinstance(value, (list, dict)):  # on one line, so that one mark is enough
            flow = yaml.safe_dump(value, default_flow_style=True, width=10**6).rstrip()
            lines.append(f"# {key}: {flow}")
        else:
            written = yaml.safe_dump({key: value}, default_flow_style=False, width=10**6)
            lines.extend(f"# {line}" for line in written.rstrip().splitlines())
    if not lines:
        return False
    if text and not text.endswith("\n"):
        text += "\n"
    head = [] if DEFAULTS_HEAD in text else ["", DEFAULTS_HEAD]
    return _write_if_changed(path, text + "\n".join([*head, *lines]) + "\n")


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
    broke: list[list[str]] = field(default_factory=list)  # those of `commands` that failed
    told: list[list[str]] = field(default_factory=list)  # those that a person has a row of

    def before(self, path: Path) -> bool:
        """Call before writing `path`; gives whether it exists."""
        return path.exists()

    def wrote(self, path: Path, existed: bool, changed: bool = True) -> None:
        if changed and path not in self.files:
            self.files[path] = "~" if existed else "+"

    def ran(self, args: list[str], code: int = 0) -> None:
        self.commands.append(list(args))
        if code:
            self.broke.append(list(args))

    def shown(self) -> list[tuple[str, str]]:
        """Each file as a path from the project, and its mark."""
        return [
            (str(path.relative_to(self.root) if path.is_relative_to(self.root) else path), mark)
            for path, mark in self.files.items()
        ]

    def lines(self) -> list[str]:
        out = [f"{mark} {path}" for path, mark in self.shown()]
        out.extend(f"ran: {shlex.join(args)}" for args in self.commands)
        return out

    def __bool__(self) -> bool:
        return bool(self.files or self.commands)
