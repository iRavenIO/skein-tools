"""Requirement strings: every package comes from GitHub, from `main` (docs/DECISIONS.md)."""

from __future__ import annotations

import re
import tomllib
from collections.abc import Iterable
from pathlib import Path

from skein_tools.catalog import folder_of, repository_of

_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[([^\]]*)\])?")
# What may follow the name and extras: a URL, version specifiers, or markers (PEP 508).
_REST = re.compile(r"^\s*(?:@\s*\S.*|(?:===|==|!=|<=|>=|~=|<|>)\s*[\w.*+!-].*|;.*)?$")


def requirement(package: str, extras: Iterable[str] = ()) -> str:
    """`name[extras] @ git+https://github.com/iRavenIO/<repo>@main#subdirectory=packages/<x>`;
    the core and skein-tools have no subdirectory."""
    repo = repository_of(package)
    wanted = sorted(set(extras))
    name = f"{package}[{','.join(wanted)}]" if wanted else package
    text = f"{name} @ git+{repo.url}@main"
    if repo.packages:
        text += f"#subdirectory=packages/{folder_of(package)}"
    return text


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def parse(text: str) -> tuple[str, frozenset[str]] | None:
    """The normalized name and the extras of a requirement string."""
    found = _NAME.match(text)
    if found is None or not _REST.match(text[found.end() :]):
        return None
    extras = frozenset(e.strip() for e in (found.group(2) or "").split(",") if e.strip())
    return normalize(found.group(1)), extras


def _listed(pyproject: Path) -> list[str]:
    """The requirements of `[project] dependencies` and of every dependency group."""
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    listed: list[object] = list(data.get("project", {}).get("dependencies", []))
    for group in data.get("dependency-groups", {}).values():
        listed.extend(group)
    return [item for item in listed if isinstance(item, str)]


def requirement_names(pyproject: Path) -> list[str]:
    """The normalized name of every package `pyproject.toml` asks for, optional ones too,
    each once, in the file's order."""
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    optional = data.get("project", {}).get("optional-dependencies", {}).values()
    texts = [*_listed(pyproject), *(str(item) for extra in optional for item in extra)]
    return list(dict.fromkeys(p[0] for p in map(parse, texts) if p is not None))


def is_dependency(pyproject: Path, name: str, extras: Iterable[str] = ()) -> bool:
    """Whether `pyproject.toml` already depends on `name` with every one of `extras`, in
    `[project] dependencies` or in a dependency group."""
    if not pyproject.is_file():
        return False
    wanted = normalize(name), frozenset(extras)
    for item in _listed(pyproject):
        parsed = parse(item)
        if parsed is not None and parsed[0] == wanted[0] and wanted[1] <= parsed[1]:
            return True
    return False
