"""`skein add service`: a table `[services.<name>]` for a model on a machine of the project
(docs/commands.md · add service)."""

from __future__ import annotations

import re

from skein_tools import catalog, shown
from skein_tools.installing import by_hand, fail, project_and_uv, uv_add
from skein_tools.platform import read_toml
from skein_tools.project import Changes, add_tables, with_tables
from skein_tools.requirements import is_dependency, requirement
from skein_tools.shown import Refusal
from skein_tools.templates import render

NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")  # what a flow can write in [ ]
TAKEN = ("log", "tracing")  # the core's own services
MODEL = re.compile(r"[A-Za-z0-9_~/][A-Za-z0-9_.:/@+ -]*")  # a name of a registry, or a path
FIRST_PORT = 18080  # the default of the server


def add_service(name: str, model: str, runner: str) -> int:
    found = next((r for r in catalog.RUNNERS if r.name == runner), None)
    if found is None:
        known = ", ".join(r.name for r in catalog.RUNNERS)
        return fail(
            "service",
            Refusal(
                f"unknown runner {runner!r}; known: {known}",
                "The runner is the program that loads the model.",
                "Choose a known one.",
            ),
        )
    if not NAME.fullmatch(name):
        return fail(
            "service",
            Refusal(
                f"{name!r}: a flow writes the name in [ ]; use letters, digits and _",
                "Another character would end the name there.",
                "Choose such a name, and begin it with a letter or _.",
            ),
        )
    if name in TAKEN:
        return fail(
            "service",
            Refusal(
                f"{name} is a service of the core; choose another name",
                "Its table in skein.toml has other settings.",
                f"Name it by what it does: uv run skein add service assistant --model {model}",
            ),
        )
    if not MODEL.fullmatch(model):
        return fail(
            "service",
            Refusal(
                f"{model!r} cannot be the name of the model",
                "The runner finds the model by this name.",
                "Write it as its source does, such as gemma4 or mistralai/Timestral-5M.",
            ),
        )
    project = project_and_uv("service")
    if isinstance(project, int):
        return project
    toml = project / "skein.toml"
    data = read_toml(project)
    services = data.get("services", {})
    if name in services:
        return fail(
            "service",
            Refusal(
                f"skein.toml has [services.{name}] already; change it there",
                "The command never changes a service that is there.",
                "Edit its table, or choose another name.",
            ),
        )
    if name in data.get("drivers", {}):
        return fail(
            "service",
            Refusal(
                f"skein.toml has [drivers.{name}], and WITH [{name}] needs one",
                "A line could not say whether it means the driver or the service.",
                "Choose another name for the service.",
            ),
        )

    tables = [t for t in services.values() if isinstance(t, dict)]
    used = {
        t.get("port", FIRST_PORT) for t in tables if "port" in t or t.get("use") == catalog.SERVICE
    }
    port = next(p for p in range(FIRST_PORT, FIRST_PORT + len(used) + 1) if p not in used)
    text = render(
        "service.toml", name=name, use=catalog.SERVICE, runner=runner, model=model, port=str(port)
    )
    try:
        with_tables(toml.read_text(encoding="utf-8"), text)
    except ValueError as error:
        return by_hand("service", error, text)

    changes = Changes(project)
    package = catalog.SERVICE_PACKAGE
    if not is_dependency(project / "pyproject.toml", package, [runner]):
        args = ["uv", "add", requirement(package, [runner])]
        if not uv_add(project, args, changes, "service"):
            return 1
    changes.wrote(toml, True, add_tables(toml, text))
    shown.done(
        f"added the service {name}", "It starts with a run that serves it, and stops with it."
    )
    shown.changes(changes)
    serve = ["BACKGROUND:", f"  SERVE the model [{name}]"]
    line = f"WITH the model [{name}]"
    shown.flow("\nin a flow:\n" + "\n".join(f"  {text}" for text in serve), serve)
    shown.tell(
        f"and under each line that uses it:\n    {line}",
        "flow",
        line,
        "It stands under each line that uses the model.",
    )
    needs, *more = found.needs.splitlines()
    shown.gap()
    shown.tell(f"\n{found.needs}", "note", needs, *more)
    command = f"uv run skein config services.{name}"
    shown.next_step(f"\nnext: {command}", command)
    return 0
