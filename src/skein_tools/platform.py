"""`skein add executor`, `skein add store` and `skein add tracer`: the packages of Platform and
their tables in `skein.toml` (docs/commands.md)."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

from skein_tools import catalog, shown
from skein_tools.installing import by_hand, fail, project_and_uv, uv_add
from skein_tools.project import Changes, add_env_example, add_tables, bind_driver, with_tables
from skein_tools.requirements import is_dependency, requirement
from skein_tools.settings import read_settings, tell_secrets, unread, write_settings
from skein_tools.shown import Refusal
from skein_tools.templates import render

S3_BINDING = "storage"  # as templates/store_s3.toml.tmpl names it
HEADERS = "SKEIN_SERVICES__TRACING__HEADERS"  # the one secret of the tracer
LOCAL = '[executors]\norder = ["local"]  # a line goes to the first one that offers its tags\n\n'
LOCAL += '[executors.local]\ntype = "local"\n\n'


def add_part(kind: str, name: str) -> int:
    """Add the package `name` of this kind: executor, store or tracer."""
    part = catalog.part(kind, name)
    if part is None:
        known = ", ".join(p.name for p in catalog.PLATFORM if p.kind == kind)
        return fail(
            kind,
            Refusal(
                f"unknown {kind} {name!r}; known: {known}",
                "The command installs the packages that its catalog knows.",
                f"Run: uv run skein add {kind} {known.partition(',')[0]}",
            ),
        )
    project = project_and_uv(kind)
    if isinstance(project, int):
        return project
    add = {"executor": _add_executor, "store": _add_s3, "tracer": _add_tracer}[kind]
    return add(project, part)


def _install(project: Path, part: catalog.Part, changes: Changes) -> bool:
    if is_dependency(project / "pyproject.toml", part.package):
        return True
    return uv_add(project, ["uv", "add", requirement(part.package)], changes, part.kind)


def read_toml(project: Path) -> dict[str, Any]:
    return tomllib.loads((project / "skein.toml").read_text(encoding="utf-8"))


def _name(project: Path) -> str:
    """The name of the project as a part of the name of an image or of a key."""
    path = project / "pyproject.toml"
    data = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    name = str(data.get("project", {}).get("name") or project.name)
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "project"


def _add_executor(project: Path, part: catalog.Part) -> int:
    toml = project / "skein.toml"
    changes = Changes(project)
    instances = read_toml(project).get("executors", {})
    same = [
        name
        for name, table in instances.items()
        if isinstance(table, dict) and table.get("type", name) == part.name
    ]
    text = render(f"executor_{part.name}.toml", name=_name(project))
    if not instances:
        text = LOCAL + text
    if not same:
        try:
            with_tables(toml.read_text(encoding="utf-8"), text, part.name)
        except ValueError as error:
            return by_hand("executor", error, text)
    if not _install(project, part, changes):
        return 1
    if same:
        _kept(f"skein.toml has [executors.{same[0]}] of this type: it is kept", changes)
    else:
        changes.wrote(toml, True, add_tables(toml, text, part.name))
        shown.done(f"added the executor {part.name}")
        shown.changes(changes)
    image, doctor = "uv run skein image build", "uv run skein doctor"
    shown.next_step(f"\nnext: {image}, then {doctor}", image, "make the image of its workers")
    return 0


def _add_tracer(project: Path, part: catalog.Part) -> int:
    toml = project / "skein.toml"
    changes = Changes(project)
    table = read_toml(project).get("tracing")
    kept = table is not None and table.get("use") == part.name
    if table is not None and not kept:
        return fail(
            "tracer",
            Refusal(
                "skein.toml has a [tracing] already; a run has one. Remove it first",
                "The command never replaces a tracer.",
                "Remove the table [tracing], then run the command again.",
            ),
        )
    text = render(f"tracing_{part.name}.toml", name=_name(project))
    if not kept:
        try:
            with_tables(toml.read_text(encoding="utf-8"), text)
        except ValueError as error:
            return by_hand("tracer", error, text)
    if not _install(project, part, changes):
        return 1
    if kept:
        _kept("skein.toml has this tracer: it is kept", changes)
        return 0
    changes.wrote(toml, True, add_tables(toml, text))
    env_example = project / ".env.example"
    existed = env_example.exists()
    changes.wrote(env_example, existed, bool(add_env_example(env_example, [HEADERS])))
    shown.done(f"added the tracer {part.name}")
    shown.changes(changes)
    shown.gap()
    shown.tell(
        f"when the receiver wants a key: {HEADERS}, as name=value (in .env)",
        "note",
        "when the receiver wants a key, set it in .env, as name=value:",
        HEADERS,
    )
    write, command = (
        "write the address of your receiver in [tracing] endpoint",
        "uv run skein config services.tracing",
    )
    shown.next_step(f"\nnext: {write}, then {command}", command, f"{write}, then")
    return 0


def _kept(text: str, changes: Changes) -> None:
    """The project had it before; at most the package was missing."""
    shown.result(text, text)
    if changes or not shown.person():
        shown.changes(changes)


def _add_s3(project: Path, part: catalog.Part) -> int:
    toml = project / "skein.toml"
    changes = Changes(project)
    use = next(d.use for d in catalog.DRIVERS if (d.binding, d.provider) == ("files", "s3"))
    data = read_toml(project)
    url = str(data.get("store", {}).get("url", "")) if "store" in data else None
    kept = url is not None and url.startswith(f"{part.name}://")
    if url is not None and not kept:
        return fail(
            "store",
            Refusal(
                "skein.toml has a [store] already; its runs stay there. Remove it first",
                "The command never replaces a store, and it moves no runs.",
                "Remove the table [store], then run the command again.",
            ),
        )
    bound = data.get("drivers", {}).get(S3_BINDING, {}).get("use", use)
    if not kept and bound != use:
        return fail(
            "store",
            Refusal(
                f"[drivers.{S3_BINDING}] of skein.toml is {bound}; rename it first",
                f"The store reads its address and its key from the binding {S3_BINDING}.",
                "Give that binding another name, also in the flows, then run the command again.",
            ),
        )
    text = render("store_s3.toml", name=_name(project))
    if not kept:
        try:
            with_tables(toml.read_text(encoding="utf-8"), text)
        except ValueError as error:
            return by_hand("store", error, text)
    if not _install(project, part, changes):
        return 1
    if kept:
        _kept(f"skein.toml has the store {url}: it is kept", changes)
        return 0
    changes.wrote(toml, True, add_tables(toml, text))
    bind_driver(toml, S3_BINDING, use)
    settings = read_settings(project, S3_BINDING)
    secrets: list[str] = []
    if isinstance(settings, str):
        unread("add store", S3_BINDING, settings)
    else:
        secrets = write_settings(project, S3_BINDING, settings, changes)
    shown.done(f"added the store {part.name}")
    shown.changes(changes)
    shown.gap()
    tell_secrets(project, secrets)
    shown.gap()
    shown.note(
        f"for another store than AWS: endpoint_url, region and addressing_style in "
        f"drivers/{S3_BINDING}.yaml of the config folder"
    )
    write, command = (
        "write your bucket in place of my-bucket in [store] url",
        "uv run skein doctor",
    )
    shown.next_step(f"\nnext: {write}, then {command}", command, f"{write}, then")
    return 0
