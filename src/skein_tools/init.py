"""`skein init [<folder>]`: a Skein project that runs at once, without a key
(docs/commands.md · init)."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

import tomlkit

from skein_tools import catalog, runner
from skein_tools.make import step_source
from skein_tools.project import Changes, add_gitignore
from skein_tools.requirements import requirement
from skein_tools.settings import read_settings, secret_hint, unset, write_settings
from skein_tools.templates import render

UV_MISSING = "skein-tools needs uv: https://docs.astral.sh/uv/"
GITIGNORE = [".env", ".runs/", "logs/", ".venv/"]
FAKE_MODEL = "fake:fixtures/model.yaml"
NEXT = """\
uv run skein run features/hello.feature --input name=Kousha
uv run skein add driver model --use anthropic     # a real model
uv run skein make step <name>                     # a step of your own"""


class InitCommand:
    help = "Make a Skein project that runs at once, without a key."

    def arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("folder", nargs="?", default=".", help="made if missing (default .)")
        parser.add_argument(
            "--steps",
            default="data,ai",
            help="step packages, a comma list of: "
            + ", ".join(p.key for p in catalog.STEP_PACKAGES)
            + "; or none (default data,ai)",
        )
        parser.add_argument(
            "--model",
            default=None,
            help="fake, or a model provider: "
            + ", ".join(catalog.providers("model"))
            + " (default fake)",
        )
        parser.add_argument("--python", default="3.12", help="passed to uv init (default 3.12)")

    def run(self, args: argparse.Namespace) -> int:
        return init(Path(args.folder), args.steps, args.model, args.python)


def _fail(message: str) -> int:
    print(f"skein init: {message}", file=sys.stderr)
    return 2


def _step_packages(text: str) -> list[catalog.StepPackage] | str:
    if text.strip() == "none":
        return []
    found = []
    for key in (k.strip() for k in text.split(",") if k.strip()):
        package = catalog.step_package(key)
        if package is None:
            known = ", ".join(p.key for p in catalog.STEP_PACKAGES)
            return f"unknown step package {key!r}; known: {known}, or none"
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
    skein["features"] = "features/"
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
        return _fail(f"{root / 'skein.toml'} exists: this is a project already")
    packages = _step_packages(steps)
    if isinstance(packages, str):
        return _fail(packages)
    if model is not None and model != "fake" and catalog.driver("model", model) is None:
        known = ", ".join(("fake", *catalog.providers("model")))
        return _fail(f"unknown model provider {model!r}; known: {known}")
    run = runner.get()
    if run.which("uv") is None:
        return _fail(UV_MISSING)
    drivers = _drivers(packages, model)

    changes = Changes(root)
    try:
        return _init(root, packages, drivers, python, changes)
    except Exception:
        if changes:
            print("skein init failed after these changes:", file=sys.stderr)
            print("\n".join(changes.lines()), file=sys.stderr)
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
) -> int:
    run = runner.get()
    if not root.exists():
        root.mkdir(parents=True)
    if not (root / "pyproject.toml").exists():
        args = ["uv", "init", "--bare", "--python", python]
        if not _uv(run, args, root, changes):
            return 1

    _write(changes, root / "skein.toml", skein_toml(packages, drivers))
    feature = root / "features" / "hello.feature"
    if not feature.exists():
        _write(changes, feature, render("hello.feature"))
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
    if not _uv(run, main, root, changes) or not _uv(run, dev, root, changes):
        return 1

    secrets: list[str] = []
    for binding, driver in drivers:
        if driver is None:
            continue  # the fake model has no settings
        settings = read_settings(root, binding, changes)
        if isinstance(settings, str):
            print(f"skein init: cannot read the settings of drivers.{binding}: {settings}")
            continue
        secrets += write_settings(root, binding, settings, changes)

    check = ["uv", "run", "skein", "check"]
    done = run.run(check, root)
    changes.ran(check)
    print("\n".join(changes.lines()))
    print(f"\nskein check: {'ok' if done.code == 0 else f'exit {done.code}'}")
    for text in (done.stdout, done.stderr):
        if text.strip():
            print(text.rstrip())
    for name in unset(root, secrets):
        print(secret_hint(name))
    print(f"\nnext, in {root}:\n{NEXT}")
    return 0


def _hello() -> str:
    source, _ = step_source(
        "hello",
        pattern="hello is said to {name}",
        example_text="Ada",
        param="name",
        param_doc="The name to greet.",
        value='f"Hello, {name}!"',
        doc="Say hello to a name.",
    )
    return source


def _uv(run: runner.Runner, args: list[str], root: Path, changes: Changes) -> bool:
    done = run.run(args, root)
    changes.ran(args)
    if done.code == 0:
        return True
    print(f"skein init: {' '.join(args)} failed (exit {done.code}):", file=sys.stderr)
    print((done.stderr or done.stdout).rstrip(), file=sys.stderr)
    print("Changed so far:", file=sys.stderr)
    print("\n".join(changes.lines()), file=sys.stderr)
    return False


command = InitCommand()
