"""Requirement strings: a package comes from PyPI by its name, or from GitHub while PyPI does not
have it (docs/DECISIONS.md). And the move of a project from the git addresses to the names."""

from __future__ import annotations

import re
import tomllib
import urllib.error
import urllib.request
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

import tomlkit

from skein_tools.catalog import CORE, GITHUB, VERSIONS, folder_of, repository_of

_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[([^\]]*)\])?")
# What may follow the name and extras: a URL, version specifiers, or markers (PEP 508).
_REST = re.compile(r"^\s*(?:@\s*\S.*|(?:===|==|!=|<=|>=|~=|<|>)\s*[\w.*+!-].*|;.*)?$")


@cache
def on_pypi(package: str) -> bool:
    """Whether PyPI has the package. Without an answer: yes, so that `uv` says what is wrong."""
    address = f"https://pypi.org/simple/{package}/"
    try:
        with urllib.request.urlopen(urllib.request.Request(address, method="HEAD"), timeout=5):
            return True
    except urllib.error.HTTPError as error:
        return error.code != 404
    except OSError:
        return True


def requirement(package: str, extras: Iterable[str] = ()) -> str:
    """`name[extras]>=<version>` for a package of the catalog, or `name[extras]` when the catalog
    knows no oldest version of it. While PyPI does not have the package:
    `name[extras] @ git+https://github.com/iRavenIO/<repo>@main#subdirectory=packages/<x>`.
    KeyError for a package outside the catalog."""
    repository = repository_of(package)
    if on_pypi(package):
        return _named(package, extras)
    wanted = sorted(set(extras))
    name = f"{package}[{','.join(wanted)}]" if wanted else package
    folder = f"#subdirectory=packages/{folder_of(package)}" if repository.packages else ""
    return f"{name} @ git+{repository.url}@main{folder}"


def _named(name: str, extras: Iterable[str]) -> str:
    wanted = sorted(set(extras))
    text = f"{name}[{','.join(wanted)}]" if wanted else name
    oldest = VERSIONS.get(normalize(name))
    return f"{text}>={oldest}" if oldest else text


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


# `name[extras] @ git+https://github.com/iRavenIO/<repo>[@<ref>][#subdirectory=...][ ; marker]`
_ADDRESS = re.compile(
    rf"^\s*(?P<name>[A-Za-z0-9._-]+)\s*(?:\[(?P<extras>[^\]]*)\])?\s*@\s*"
    rf"git\+{re.escape(GITHUB)}[A-Za-z0-9._-]+?(?:\.git)?(?:@(?P<ref>[^#\s;]+))?(?:#\S*)?"
    r"(?P<marker>\s+;.*)?\s*$"
)
# What the commands wrote. Any other ref is a choice of the person.
_WRITTEN_REFS = (None, "main")
OLD_CORE = "skein"  # the name of the core up to 0.10; on PyPI it is another project


@dataclass(frozen=True)
class Moved:
    """The `pyproject.toml` with names in place of git addresses (`text` is None when nothing
    changes), the packages that moved, and those that keep an address with a tag or a commit."""

    text: str | None
    moved: tuple[str, ...] = ()
    pinned: tuple[str, ...] = ()


def _requirement_lists(doc: Any) -> list[Any]:
    project = doc.get("project", {})
    lists = [project.get("dependencies", [])]
    lists += project.get("optional-dependencies", {}).values()
    lists += doc.get("dependency-groups", {}).values()
    lists.append(doc.get("tool", {}).get("uv", {}).get("dev-dependencies", []))
    return lists


def _today(name: str) -> str:
    return CORE if normalize(name) == OLD_CORE else name


def _from_sources(doc: Any, moved: list[str], pinned: list[str]) -> None:
    """Drop each `[tool.uv.sources]` entry that takes a Skein package from `main` on GitHub."""
    uv = doc.get("tool", {}).get("uv", {})
    sources = uv.get("sources", {})
    for key in list(sources):
        name, source = normalize(_today(str(key))), sources[key]
        if not name.startswith("skein-") or not hasattr(source, "get"):
            continue
        if not str(source.get("git", "")).startswith(GITHUB):
            continue
        ref = source.get("rev") or source.get("branch")
        if "tag" in source or ref not in _WRITTEN_REFS:
            pinned.append(name)
            continue
        if not on_pypi(name):
            continue
        del sources[key]
        moved.append(name)
    if "sources" in uv and not sources:
        del uv["sources"]


def to_names(text: str, also_moved: Iterable[str] = ()) -> Moved:
    """A `pyproject.toml` with the Skein packages by their names. `also_moved`: those whose source
    another file of the workspace lost, so that their bare names get a version here. A package
    that PyPI does not have keeps its address."""
    doc = tomlkit.parse(text)
    moved: list[str] = []
    pinned: list[str] = []
    _from_sources(doc, moved, pinned)
    bare = {*moved, *also_moved}
    for listed in _requirement_lists(doc):
        for index, item in enumerate(listed):
            if not isinstance(item, str):
                continue
            found = _ADDRESS.match(item)
            if found and normalize(_today(found["name"])).startswith("skein-"):
                name = normalize(_today(found["name"]))
                if found["ref"] not in _WRITTEN_REFS:
                    pinned.append(name)
                    continue
                if not on_pypi(name):
                    continue
                extras = [e.strip() for e in (found["extras"] or "").split(",") if e.strip()]
                marker = (found["marker"] or "").strip()
                listed[index] = _named(_today(found["name"]), extras) + marker
                moved.append(name)
                continue
            parsed = parse(item)
            if parsed and parsed[0] == OLD_CORE and CORE in bare:
                item = listed[index] = CORE + item.strip()[len(OLD_CORE) :]
                parsed = parse(item)
            if parsed and parsed[0] in bare and re.fullmatch(r"[A-Za-z0-9._-]+(\[[^\]]*\])?", item):
                listed[index] = _named(item.partition("[")[0], parsed[1])
    edited = tomlkit.dumps(doc)
    return Moved(
        None if edited == text else edited,
        tuple(dict.fromkeys(moved)),
        tuple(dict.fromkeys(pinned)),
    )
