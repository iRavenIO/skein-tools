"""`skein init [<folder>]`: a Skein project that runs at once, without a key
(docs/commands.md · init)."""

from __future__ import annotations

import argparse
import os
import shlex
from collections.abc import Sequence
from pathlib import Path

import tomlkit

from skein_tools import catalog, runner, shown
from skein_tools.make import step_source
from skein_tools.project import (
    Changes,
    add_gitignore,
    stands_alone,
    use_managed_python,
    workspace_of,
)
from skein_tools.requirements import requirement
from skein_tools.settings import (
    read_settings,
    tell_address,
    tell_secrets,
    tell_value,
    unread,
    write_settings,
)
from skein_tools.shown import NO_UV, Refusal
from skein_tools.templates import render

GITIGNORE = [".env", ".runs/", "logs/", ".venv/"]
FAKE_MODEL = "fake:fixtures/model.yaml"
CHECK_AGAIN = "uv run skein check"
NEXT = """\
uv run skein run flows/hello.skein --input name=Mira
uv run skein add driver model --use anthropic     # a real model
uv run skein make step <name>                     # a step of your own"""
AGAIN = "Correct it, remove skein.toml, then run skein init again. It keeps the other files."


class InitCommand:
    help = "Make a Skein project that runs at once, without a key."

    def arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("folder", nargs="?", default=".", help="made if missing (default .)")
        parser.add_argument(
            "--steps",
            default="data,ai",
            metavar="LIST",
            help="step packages, a comma list of: "
            + ", ".join(p.key for p in catalog.STEP_PACKAGES)
            + "; or none (default data,ai)",
        )
        parser.add_argument(
            "--model",
            default=None,
            metavar="NAME",
            help="fake, or a model provider or profile: "
            + ", ".join(_models())
            + " (default fake)",
        )
        parser.add_argument(
            "--python", default="3.12", metavar="VERSION", help="passed to uv init (default 3.12)"
        )

    def run(self, args: argparse.Namespace) -> int:
        return init(Path(args.folder), args.steps, args.model, args.python)


def _models() -> tuple[str, ...]:
    """The names `--model` takes besides fake: the providers, then the profiles."""
    return (*catalog.providers("model"), *(p.name for p in catalog.profiles()))


def _step_packages(text: str) -> list[catalog.StepPackage] | Refusal:
    if text.strip() == "none":
        return []
    found = []
    for key in (k.strip() for k in text.split(",") if k.strip()):
        package = catalog.step_package(key)
        if package is None:
            known = ", ".join(p.key for p in catalog.STEP_PACKAGES)
            return Refusal(
                f"unknown step package {key!r}; known: {known}, or none",
                "--steps takes the short names of the step packages.",
                "Choose from the known ones, with a comma between them.",
            )
        found.append(package)
    return found


def _drivers(
    packages: list[catalog.StepPackage], model: str | None
) -> list[tuple[str, catalog.Driver | None]]:
    """(binding, driver) in the catalog's order; None is the fake model."""
    needed = {binding for package in packages for binding in package.needs}
    if model is not None:
        needed.add("model")
    chosen: list[tuple[str, catalog.Driver | None]] = []
    for binding in catalog.bindings():
        if binding not in needed:
            continue
        if binding == "model" and (model or "fake") == "fake":
            chosen.append((binding, None))
        elif binding == "model":
            chosen.append((binding, catalog.driver("model", model or "")))
        else:
            chosen.append((binding, catalog.default_driver(binding)))
    return chosen


def skein_toml(packages: list[catalog.StepPackage], drivers: Sequence[tuple[str, object]]) -> str:
    doc = tomlkit.document()
    skein = tomlkit.table()
    skein["flows"] = "flows/"
    doc["skein"] = skein
    use = tomlkit.table()
    steps = tomlkit.array()
    steps.extend(["steps/", *(p.package for p in packages)])
    use["steps"] = steps
    doc["use"] = use
    if drivers:
        tables = tomlkit.table(is_super_table=True)
        for binding, driver in drivers:
            table = tomlkit.table()
            if isinstance(driver, catalog.Driver):
                table["use"] = driver.use
            else:
                table.add(tomlkit.comment("A fake model: answers from the file, no key needed."))
                table["use"] = FAKE_MODEL
                table["contract"] = catalog.CONTRACTS[binding]
            tables[binding] = table
        doc["drivers"] = tables
    return tomlkit.dumps(doc)


def requirements(
    packages: list[catalog.StepPackage], drivers: list[tuple[str, catalog.Driver | None]]
) -> list[str]:
    """The core, the step packages and the driver packages (extras merged), in order."""
    extras: dict[str, set[str]] = {}
    for binding, driver in drivers:
        name = driver.package if driver else catalog.default_driver(binding).package
        extras.setdefault(name, set())
        if driver is not None and driver.extra:
            extras[name].add(driver.extra)
    return [
        requirement(catalog.CORE),
        *(requirement(p.package) for p in packages),
        *(requirement(name, sorted(e)) for name, e in extras.items()),
    ]


def init(folder: Path, steps: str, model: str | None, python: str) -> int:
    root = folder.resolve()
    if (root / "skein.toml").exists():
        return shown.fail(
            "init",
            Refusal(
                f"{root / 'skein.toml'} exists: this is a project already",
                "skein init makes new projects only.",
                f"Name another folder, or see what this one needs: {_check_of(root)}",
            ),
        )
    packages = _step_packages(steps)
    if isinstance(packages, Refusal):
        return shown.fail("init", packages)
    profile: catalog.Profile | None = None
    if model is not None and model != "fake" and catalog.driver("model", model) is None:
        profile = catalog.profile(model)
        if profile is None:
            known = ", ".join(("fake", *_models()))
            hint = "" if catalog.profiles() else f"; {catalog.unknown_profile(model)}"
            return shown.fail(
                "init",
                Refusal(
                    f"unknown model provider {model!r}; known: {known}{hint}",
                    "The name says which driver is installed for the model.",
                    "Choose a known one, or leave --model out and add a model later.",
                ),
            )
        model = profile.provider
    if runner.get().which("uv") is None:
        return shown.fail("init", NO_UV)
    drivers = _drivers(packages, model)
    taken = None if (root / "pyproject.toml").exists() else workspace_of(root)
    if taken is not None:
        above, inside = taken
        return shown.fail(
            "init",
            Refusal(
                f"the workspace of {above} takes this folder in",
                "uv allows no project with a workspace of its own inside another workspace.",
                f'Add exclude = ["{inside}"] to [tool.uv.workspace] of that file, then run the '
                "command again.",
            ),
        )

    changes = Changes(root)
    try:
        return _init(root, packages, drivers, python, changes, profile)
    except Exception:
        if changes:
            shown.changes(changes, failed=True)
        raise


def _write(changes: Changes, path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    changes.wrote(path, existed=False)


def _init(
    root: Path,
    packages: list[catalog.StepPackage],
    drivers: list[tuple[str, catalog.Driver | None]],
    python: str,
    changes: Changes,
    profile: catalog.Profile | None,
) -> int:
    if not root.exists():
        root.mkdir(parents=True)
    if not (root / "pyproject.toml").exists():
        # Not a member of a project above: nothing outside this folder changes.
        args = ["uv", "init", "--bare", "--python", python, "--no-workspace"]
        if not _uv(args, root, changes):
            return 1
        use_managed_python(root / "pyproject.toml")
        stands_alone(root / "pyproject.toml")

    _write(changes, root / "skein.toml", skein_toml(packages, drivers))
    feature = root / "flows" / "hello.skein"
    if not feature.exists():
        _write(changes, feature, render("hello.skein"))
    for path, text in (
        (root / "steps" / "__init__.py", ""),
        (root / "steps" / "hello.py", _hello()),
    ):
        if not path.exists():
            _write(changes, path, text)
    if any(binding == "model" and driver is None for binding, driver in drivers):
        fixture = root / "fixtures" / "model.yaml"
        if not fixture.exists():
            _write(changes, fixture, render("model.yaml"))
    gitignore = root / ".gitignore"
    existed = gitignore.exists()
    if add_gitignore(gitignore, GITIGNORE):
        changes.wrote(gitignore, existed)
    readme = root / "README.md"
    if not readme.exists():
        _write(changes, readme, render("README.md", name=root.name))
    env_example = root / ".env.example"
    if not env_example.exists():
        _write(
            changes,
            env_example,
            "# The secrets of the bound drivers. Copy to .env and fill in; never commit .env.\n",
        )

    main = ["uv", "add", *requirements(packages, drivers)]
    # pytest too: without it, `uv run pytest` finds one outside the project, without skein.
    dev = ["uv", "add", "--dev", requirement(catalog.TOOLS), "pytest"]
    if not _uv(main, root, changes) or not _uv(dev, root, changes):
        return 1

    secrets: list[str] = []
    missing: list[tuple[str, str]] = []
    for binding, driver in drivers:
        if driver is None:
            continue  # the fake model has no settings
        # The profile is written also when the settings cannot be read: without it, the key
        # would go to the wrong server.
        values = {"profile": profile.name} if profile and binding == "model" else None
        settings = read_settings(root, binding)
        if isinstance(settings, str):
            here = root == Path.cwd().resolve()
            unread("init", binding, settings, None if here else _from_here(root))
            settings = []
        secrets += write_settings(root, binding, settings, changes, values)
        missing += [
            (binding, s.name)
            for s in settings
            if s.missing and not s.secret and s.name not in (values or {})
        ]

    changes.ran(shown.CHECK)
    shown.done(f"made the project {root.name}")
    shown.changes(changes)
    checked = shown.checked(root)
    shown.gap()
    tell_secrets(root, secrets)
    if profile is not None and not profile.has_address:
        tell_address(profile)
    for binding, name in missing if shown.person() else []:
        if not (name == "base_url" and profile and not profile.has_address):  # said above
            tell_value(root, binding, name)
    here = root == Path.cwd().resolve()
    before = "" if here else f"cd {shlex.quote(_from_here(root))}"
    if checked.code != 0:
        next_lines, command, what = CHECK_AGAIN, CHECK_AGAIN, "correct the line, then"
    else:
        real = any(binding == "model" and driver for binding, driver in drivers)
        lines = [line for line in NEXT.splitlines() if not (real and "add driver model" in line)]
        next_lines, command, what = "\n".join(lines), lines[0], ""
    line = f"\nnext, in {root}:\n{next_lines}"
    shown.next_step(line, command, what, before=before, as_is=True)
    return 0


def _check_of(root: Path) -> str:
    """`skein check` of the project in `root`, to copy where the command stands."""
    if root == Path.cwd().resolve():
        return CHECK_AGAIN
    return f"uv run --directory {shlex.quote(_from_here(root))} skein check"


def _from_here(root: Path) -> str:
    here = Path.cwd().resolve()
    return os.path.relpath(root, here) if root.is_relative_to(here) else str(root)


def _hello() -> str:
    source, _ = step_source(
        "hello",
        pattern="hello is said to {name}",
        example_text="Mira",
        param="name",
        param_doc="The name to greet.",
        value='f"Hello, {name}!"',
        doc="Say hello to a name.",
    )
    return source


def _uv(args: list[str], root: Path, changes: Changes) -> bool:
    ended = shown.run(args, root)
    changes.ran(args, ended.code)
    if ended.code != 0:
        why = "The project is not complete without its packages."
        do = AGAIN if (root / "skein.toml").exists() else shown.AGAIN
        shown.failed_run("init", args, ended, changes, why, do)
    return ended.code == 0


command = InitCommand()
