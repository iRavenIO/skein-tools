"""`skein add driver` and `skein add steps` (docs/commands.md)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from skein_tools import catalog, runner
from skein_tools.project import Changes, bind_driver, bound, find_project, set_yaml_key, use_steps
from skein_tools.requirements import is_dependency, parse, requirement
from skein_tools.settings import (
    config_folder,
    read_settings,
    secret_hint,
    unset,
    write_settings,
)

UV_MISSING = "skein-tools needs uv: https://docs.astral.sh/uv/"


class AddCommand:
    help = "Install and bind a driver (add driver), or use a step package (add steps)."

    def arguments(self, parser: argparse.ArgumentParser) -> None:
        what = parser.add_subparsers(dest="what", required=True, metavar="driver|steps")
        driver = what.add_parser("driver", help="Install a driver, bind it, write its settings.")
        driver.add_argument("binding", help=", ".join(catalog.bindings()))
        driver.add_argument(
            "--use",
            required=True,
            help="a provider of the catalog, fake:<file>, or module:Class",
        )
        driver.add_argument("--model", default=None, help="the model name, written as model:")
        steps = what.add_parser("steps", help="Install a step package and use it.")
        steps.add_argument("package", help="data, ai, or a full requirement")

    def run(self, args: argparse.Namespace) -> int:
        if args.what == "driver":
            return add_driver(args.binding, args.use, args.model)
        return add_steps(args.package)


def _fail(what: str, message: str) -> int:
    print(f"skein add {what}: {message}", file=sys.stderr)
    return 2


def _project_and_uv(what: str) -> Path | int:
    project = find_project(Path.cwd())
    if project is None:
        return _fail(what, "no skein.toml here or above; run skein init")
    if runner.get().which("uv") is None:
        return _fail(what, UV_MISSING)
    return project


def _uv_add(project: Path, args: list[str], changes: Changes, what: str) -> bool:
    done = runner.get().run(args, project)
    changes.ran(args)
    if done.code == 0:
        return True
    print(f"skein add {what}: {' '.join(args)} failed (exit {done.code}):", file=sys.stderr)
    print((done.stderr or done.stdout).rstrip(), file=sys.stderr)
    if changes:
        print("Changed so far:\n" + "\n".join(changes.lines()), file=sys.stderr)
    return False


def add_driver(binding: str, use: str, model: str | None) -> int:
    fake = use.startswith("fake:")
    full = not fake and ":" in use
    driver: catalog.Driver | None = None
    contract: str | None = None
    if fake:
        contract = catalog.CONTRACTS.get(binding)
        if contract is None:
            known = ", ".join(catalog.CONTRACTS)
            return _fail("driver", f"no contract for a fake {binding!r}; known: {known}")
        package = catalog.default_driver(binding).package
    elif not full:
        driver = catalog.driver(binding, use)
        if driver is None:
            return _fail(
                "driver",
                f"unknown binding and provider {binding} --use {use}; "
                f"known: {catalog.known_pairs()}; or --use fake:<file> or module:Class",
            )
        package = driver.package
    found = _project_and_uv("driver")
    if isinstance(found, int):
        return found
    project = found
    changes = Changes(project)

    # 1. Install, unless the package with its extra is a dependency already.
    if not full:
        extras = [driver.extra] if driver is not None and driver.extra else []
        if not is_dependency(project / "pyproject.toml", package, extras):
            args = ["uv", "add", requirement(package, extras)]
            if not _uv_add(project, args, changes, "driver"):
                return 1

    # 2. Bind.
    target = driver.use if driver is not None else use
    toml = project / "skein.toml"
    changed, old = bind_driver(toml, binding, target, contract)
    changes.wrote(toml, existed=True, changed=changed)
    if old is not None and old != target:
        print(f"drivers.{binding}: use was {old}")
    if full:
        print("\n".join(changes.lines()))
        print(f"\nnext: uv run skein config drivers.{binding}")
        return 0

    # 3 and 4. Settings and secrets.
    settings = read_settings(project, binding, changes)
    secrets: list[str] = []
    if isinstance(settings, str):
        print(f"skein add driver: cannot read the settings of drivers.{binding}: {settings}")
    else:
        values = {}
        if model is not None:
            if any(s.name == "model" for s in settings):
                values["model"] = model
            else:
                print(f"drivers.{binding} has no setting model; --model is not written")
        secrets = write_settings(project, binding, settings, changes)
        if values:
            path = config_folder(project) / "drivers" / f"{binding}.yaml"
            existed = path.exists()
            doc = next((s.doc for s in settings if s.name == "model"), "")
            changes.wrote(path, existed, set_yaml_key(path, "model", model, doc))

    # 5. Show what the core sees now.
    print("\n".join(changes.lines()))
    for name in unset(project, secrets):
        print(secret_hint(name))
    args = ["uv", "run", "skein", "config", f"drivers.{binding}"]
    done = runner.get().run(args, project)
    print(f"\n$ {' '.join(args)}")
    for text in (done.stdout, done.stderr):
        if text.strip():
            print(text.rstrip())
    return 0


KEY = re.compile(r"^[a-z][a-z0-9]*$")


def add_steps(text: str) -> int:
    wanted = text.strip()
    entry: catalog.StepPackage | None = None
    if KEY.match(wanted):
        entry = catalog.step_package(wanted)
        if entry is None:
            known = ", ".join(p.key for p in catalog.STEP_PACKAGES)
            return _fail(
                "steps", f"unknown step package {wanted!r}; known: {known}, or a requirement"
            )
        name, extras, spec = entry.package, frozenset[str](), requirement(entry.package)
    else:
        parsed = parse(wanted)
        if parsed is None:
            return _fail("steps", f"{wanted!r} is not a requirement (name @ git+..., name>=1)")
        (name, extras), spec = parsed, wanted
    found = _project_and_uv("steps")
    if isinstance(found, int):
        return found
    project = found
    changes = Changes(project)

    installed = is_dependency(project / "pyproject.toml", name, extras)
    if not installed and not _uv_add(project, ["uv", "add", spec], changes, "steps"):
        return 1
    toml = project / "skein.toml"
    changes.wrote(toml, existed=True, changed=use_steps(toml, name))

    needs = _installed_needs(project, name, changes)
    if needs is None:
        needs = {b: () for b in entry.needs} if entry else {}
        if entry:
            needs.update(dict(entry.optional))
    elif entry:
        optional = dict(entry.optional)
        needs = {b: optional.get(b, ()) for b in needs}
    print("\n".join(changes.lines()) if changes else f"{name} is used already")
    have = bound(toml)
    for binding, only in needs.items():
        if binding in have:
            continue
        line = f"uv run skein add driver {binding}"
        if binding in catalog.bindings():
            line += f" --use {catalog.default_driver(binding).provider}"
        print(line + (f"     # only for {', '.join(only)}" if only else ""))

    check = ["uv", "run", "skein", "check"]
    done = runner.get().run(check, project)
    print(f"\nskein check: {'ok' if done.code == 0 else f'exit {done.code}'}")
    for out in (done.stdout, done.stderr):
        if out.strip():
            print(out.rstrip())
    return 0


def _installed_needs(
    project: Path, name: str, changes: Changes
) -> dict[str, tuple[str, ...]] | None:
    """binding -> () for the bindings the installed steps of `name` declare, read with
    `skein catalog --format json`; None when it cannot be read or has no step of it."""
    args = ["uv", "run", "skein", "catalog", "--format", "json"]
    done = runner.get().run(args, project)
    try:
        steps = json.loads(done.stdout)
    except ValueError:
        return None
    module = name.replace("-", "_") + "."
    ours = [s for s in steps if isinstance(s, dict) and str(s.get("id", "")).startswith(module)]
    if not ours:
        return None
    found: dict[str, tuple[str, ...]] = {}
    for step in ours:
        for binding in step.get("drivers") or {}:
            found.setdefault(str(binding), ())
    return dict(sorted(found.items(), key=lambda item: _order(item[0])))


def _order(binding: str) -> tuple[int, str]:
    known = catalog.bindings()
    return (known.index(binding) if binding in known else len(known), binding)


command = AddCommand()
