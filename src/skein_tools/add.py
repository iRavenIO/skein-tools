"""`skein add driver` and `skein add steps` (docs/commands.md). The other forms of `skein add` are
in platform.py."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import yaml
from skein import look

from skein_tools import catalog, shown
from skein_tools.installing import fail, project_and_uv, uv_add
from skein_tools.platform import add_part
from skein_tools.project import Changes, bind_driver, bound, set_yaml_key, use_steps
from skein_tools.requirements import is_dependency, parse, requirement
from skein_tools.runner import Completed
from skein_tools.service import add_service
from skein_tools.settings import (
    config_folder,
    env_name,
    read_settings,
    tell_address,
    tell_secrets,
    tell_value,
    unread,
    write_settings,
)
from skein_tools.shown import Refusal


class AddCommand:
    help = "Add a driver, steps, a service, an executor, a store, a tracer or the editor help."

    def arguments(self, parser: argparse.ArgumentParser) -> None:
        what = parser.add_subparsers(
            dest="what", required=True, metavar="driver|steps|service|executor|store|tracer|editor"
        )
        driver = what.add_parser(
            "driver",
            help="Install a driver, bind it, write its settings.",
            description="Install a driver, bind it, write its settings.",
        )
        driver.add_argument("binding", help=", ".join(catalog.bindings()))
        driver.add_argument(
            "--use",
            default=None,
            metavar="PROVIDER",
            help="a provider of the catalog, fake:<file>, or module:Class",
        )
        driver.add_argument(
            "--profile",
            default=None,
            metavar="NAME",
            help="a known model server, such as deepseek (model only)",
        )
        driver.add_argument(
            "--model", default=None, metavar="NAME", help="the model name, written as model:"
        )
        steps = what.add_parser(
            "steps",
            help="Install a step package and use it.",
            description="Install a step package and use it.",
        )
        steps.add_argument(
            "package",
            help=f"{', '.join(p.key for p in catalog.STEP_PACKAGES)}, or a full requirement",
        )
        service = what.add_parser(
            "service",
            help="Install the model server and write a service.",
            description="Install the model server and write a service.",
        )
        service.add_argument("name", help="its name in a flow: SERVE the model [name]")
        service.add_argument(
            "--model",
            required=True,
            metavar="NAME",
            help="as its source writes it, such as gemma4 or mistralai/Timestral-5M",
        )
        service.add_argument(
            "--runner",
            default=catalog.RUNNERS[0].name,
            metavar="NAME",
            help=f"{', '.join(r.name for r in catalog.RUNNERS)} "
            f"(default: {catalog.RUNNERS[0].name})",
        )
        for kind, does in (
            ("executor", "Install an executor type and write an instance of it."),
            ("store", "Install a run store and write [store]."),
            ("tracer", "Install a tracer and write [tracing]."),
        ):
            names = ", ".join(p.name for p in catalog.PLATFORM if p.kind == kind)
            added = what.add_parser(kind, help=does, description=does)
            added.add_argument("name", help=names)

        what.add_parser(
            "editor",
            help="Install the language server for your editor.",
            description="Install the language server for your editor.",
        )

    def run(self, args: argparse.Namespace) -> int:
        if args.what == "driver":
            return add_driver(args.binding, args.use, args.model, args.profile)
        if args.what == "steps":
            return add_steps(args.package)
        if args.what == "service":
            return add_service(args.name, args.model, args.runner)
        if args.what == "editor":
            return add_editor()
        return add_part(args.what, args.name)


def _profile(binding: str, use: str | None, name: str) -> catalog.Profile | Refusal:
    """The profile `name`, or why it cannot be used here."""
    if binding != "model":
        return Refusal(
            f"--profile is for the binding model, not {binding}",
            "A profile names a server for models.",
            f"Remove --profile, or run: uv run skein add driver model --profile {name}",
        )
    found = catalog.profile(name)
    if found is None:
        return Refusal(
            catalog.unknown_profile(name),
            "The profiles come from the package skein-drivers-model.",
            "Choose a known profile, or a provider with --use.",
        )
    if use not in (None, found.provider):
        return Refusal(
            f"the profile {name} goes with --use {found.provider}, not {use}",
            "The server of the profile speaks the language of one provider.",
            "Remove --use: the profile chooses the provider.",
        )
    return found


def add_driver(
    binding: str, use: str | None, model: str | None, profile_name: str | None = None
) -> int:
    profile: catalog.Profile | None = None
    if profile_name is not None:
        checked = _profile(binding, use, profile_name)
        if isinstance(checked, Refusal):
            return fail("driver", checked)
        profile, use = checked, checked.provider
    if binding == "local":
        return fail(
            "driver",
            Refusal(
                "local is a service that starts with a run, not a driver: "
                "uv run skein add service <name> --model <model>",
                "A model on your own machine has to be started before a line can ask it.",
                "Add a service, with a name of your own and the name of the model.",
                seen=(
                    "local is a service that starts with a run, not a driver",
                    "Add a service, with a name of your own and the name of the model: "
                    "uv run skein add service <name> --model <model>",
                ),
            ),
        )
    if use is None:
        providers = catalog.providers(binding)
        if len(providers) > 1:
            return fail(
                "driver",
                Refusal(
                    "--use is missing (or --profile, for a model server)",
                    f"{binding} has more than one provider: {', '.join(providers)}.",
                    f"Choose one, such as: uv run skein add driver {binding} --use {providers[0]}",
                ),
            )
        use = providers[0] if providers else ""  # without one, the reason is said below
    fake = use.startswith("fake:")
    full = not fake and ":" in use
    driver: catalog.Driver | None = None
    contract: str | None = None
    if fake:
        contract = catalog.CONTRACTS.get(binding)
        if contract is None:
            known = ", ".join(catalog.CONTRACTS)
            return fail(
                "driver",
                Refusal(
                    f"no contract for a fake {binding!r}; known: {known}",
                    "A fake answers in the form of a contract, and this name has none.",
                    "Choose from the known ones.",
                ),
            )
        package = catalog.contract_package(binding)
    elif not full:
        driver = catalog.driver(binding, use)
        if driver is None and binding in catalog.CONTRACT_ONLY:
            return _own_class(binding)
        if driver is None:
            return _unknown(binding, use)
        package = driver.package
    found = project_and_uv("driver")
    if isinstance(found, int):
        return found
    project = found
    changes = Changes(project)

    # 1. Install, unless the package with its extra is a dependency already.
    if not full:
        extras = [driver.extra] if driver is not None and driver.extra else []
        if not is_dependency(project / "pyproject.toml", package, extras):
            args = ["uv", "add", requirement(package, extras)]
            if not uv_add(project, args, changes, "driver"):
                return 1

    # 2. Bind.
    target = driver.use if driver is not None else use
    toml = project / "skein.toml"
    changed, old = bind_driver(toml, binding, target, contract)
    changes.wrote(toml, existed=True, changed=changed)
    was = f"use was {old}" if old is not None and old != target else ""
    if was:
        shown.plain(f"drivers.{binding}: {was}")
    bound_to = f"{binding} is bound to {target}"
    if full:
        shown.done(bound_to, *([was] if was else []))
        shown.changes(changes)
        needed = catalog.CONTRACT_ONLY.get(binding)
        if needed and not is_dependency(project / "pyproject.toml", needed):
            shown.gap()
            said, how = f"the contract is in {needed}", f'uv add "{requirement(needed)}"'
            # A person finds the command below, as the next step.
            shown.tell(f"{said}: {how}", "missing", said)
        command = f"uv run skein config drivers.{binding}"
        step = command
        if shown.person() and needed and not is_dependency(project / "pyproject.toml", needed):
            step = f'uv add "{requirement(needed)}"'  # without it, the settings cannot be read
        shown.next_step(f"\nnext: {command}", step)
        return 0

    # 3 and 4. Settings and secrets.
    path = config_folder(project) / "drivers" / f"{binding}.yaml"
    settings = read_settings(project, binding)
    secrets: list[str] = []
    no_model = ""
    if isinstance(settings, str):
        unread("add driver", binding, settings)
    else:
        doc = next((s.doc for s in settings if s.name == "model"), None)
        secrets = write_settings(project, binding, settings, changes)
        if model is not None and doc is None:
            no_model = f"drivers.{binding} has no setting model; --model is not written"
            shown.plain(no_model)
        elif model is not None:
            existed = path.exists()
            changes.wrote(path, existed, set_yaml_key(path, "model", model, doc or ""))
    if profile is not None:
        existed = path.exists()
        changes.wrote(path, existed, set_yaml_key(path, "profile", profile.name))

    # 5. Show what the core sees now.
    shown.done(bound_to, *([was] if was else []))
    shown.changes(changes)
    shown.gap()
    tell_secrets(project, secrets)
    if profile is not None and not profile.has_address:
        tell_address(profile)
    shown.gap()
    if no_model and shown.person():
        shown.note(no_model)
    kept = _kept_profile(project) if binding == "model" and profile is None else None
    if kept:
        shown.note(
            f"the settings file still has the profile {kept}: remove it for the provider's own"
        )
    if profile is not None:
        shown.note("base_url and structured_mode in the settings file win over the profile")
    if driver is not None and driver.note:
        shown.tell(f"note: {driver.note}", "note", driver.note)
    line = catalog.with_line(binding)
    shown.gap()
    shown.tell(f"under a step line of a flow: {line}", "flow", line, "It stands under a step line.")
    args = ["uv", "run", "skein", "config", f"drivers.{binding}"]
    shown.gap()
    ended = shown.run(args, project)
    if shown.person():
        _say_missing(project, binding, ended, secrets, profile)
        return 0
    shown.plain(f"\n$ {' '.join(args)}")
    for text in (ended.stdout, ended.stderr):
        shown.said(text)
    return 0


def _say_missing(
    project: Path,
    binding: str,
    ended: Completed,
    secrets: list[str],
    profile: catalog.Profile | None,
) -> None:
    """What `skein config` says is missing and was not said above, and the one step to take."""
    prefix = f"drivers.{binding}."
    names = [
        line.removeprefix(prefix).partition(" = ")[0]
        for line in ended.stdout.splitlines()
        if line.startswith(prefix) and line.endswith("(missing)")
    ]
    said = set(secrets)
    if profile is not None and not profile.has_address:
        said.add(env_name(binding, "base_url"))
    for name in names:
        if env_name(binding, name) not in said:
            tell_value(project, binding, name)
    if ended.code != 0:
        shown.said(_other(ended, [f"{prefix}{name}" for name in names]), look.err())
    command = f"uv run skein config drivers.{binding}" if names else "uv run skein check"
    shown.next_step("", command)


def _other(ended: Completed, told: list[str]) -> str:
    """The problems of a failed `skein config` but those of a missing value that was said."""
    blocks: list[list[str]] = []
    for line in (ended.stderr or ended.stdout).splitlines():
        if line.startswith(" ") and blocks:
            blocks[-1].append(line)
        else:
            blocks.append([line])
    return "\n".join(
        line
        for block in blocks
        if not (_no_value(block[0]) and any(_names(block[0], one) for one in told))
        for line in block
    )


def _no_value(line: str) -> bool:
    """The core's codes for a value that is not there: none given, or `name:` left empty."""
    return "(C003)" in line or "(C005)" in line


def _names(line: str, address: str) -> bool:
    return re.search(rf" {re.escape(address)}[ :]", line) is not None


def add_editor() -> int:
    """`skein lsp` for this project: the package, in the development group."""
    found = project_and_uv("editor")
    if isinstance(found, int):
        return found
    changes = Changes(found)
    if is_dependency(found / "pyproject.toml", catalog.EDITOR):
        text = f"{catalog.EDITOR} is a dependency already"
        shown.result(text, text)
    else:
        args = ["uv", "add", "--dev", requirement(catalog.EDITOR)]
        if not uv_add(found, args, changes, "editor"):
            return 1
        shown.done(f"{catalog.EDITOR} is in the development group")
        shown.changes(changes)
    page = "https://github.com/iRavenIO/skein-editor"
    build = "make vsix && code --install-extension vscode/skein-*.vsix"
    shown.gap()
    shown.tell(
        f"VS Code: clone {page}, run there: {build}\n"
        "Then open the folder of this project and trust it.\n"
        f"Neovim and Helix: {page}/blob/main/docs/language-server.md",
        "next",
        f"VS Code: clone {page} and run there:",
        build,
        "Then open the folder of this project and trust it.",
        f"Neovim and Helix: {page}/blob/main/docs/language-server.md",
    )
    return 0


def _kept_profile(project: Path) -> str | None:
    """The profile an earlier command wrote; an existing key keeps its value."""
    path = config_folder(project) / "drivers" / "model.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else None
    value = data.get("profile") if isinstance(data, dict) else None
    return str(value) if value else None


def _unknown(binding: str, use: str) -> int:
    """A person sees the known pairs below the failure, each on a line of its own."""
    known = catalog.known_pairs()
    what = f"unknown binding and provider {binding}{f' --use {use}' if use else ''}"
    do = "Choose a known pair, or name a class of your own."
    refusal = Refusal(
        f"{what}; known: {known}; or --use fake:<file> or module:Class",
        "The command installs the drivers that its catalog knows.",
        do,
        seen=(what, do),
    )
    status = fail("driver", refusal)
    err = look.err()
    if err.person:
        own = [f"{binding} --use {one}" for one in ("fake:<file>", "module:Class")]
        shown.said("\n".join([*known.split(", "), *own]), err, "known", style=None)
    return status


def _own_class(binding: str) -> int:
    package = catalog.CONTRACT_ONLY[binding]
    what = f"{package} has the contract of {binding} and no provider yet"
    write = f"Write a class for {catalog.CONTRACTS[binding]} in your project"
    fail(
        "driver",
        Refusal(
            f"{what}. {write}",
            "The command installs the drivers that its catalog knows.",
            "Then bind your class, or use --use fake:<file> for scripted answers.",
            seen=(
                what,
                f"{write} and bind it with --use <module:Class>. "
                "For scripted answers: --use fake:<file>.",
            ),
        ),
    )
    install = f'uv add "{requirement(package)}"'
    bind = f"uv run skein add driver {binding} --use <module:Class>"
    shown.next_step(f"  {install}\n  {bind}", install, "the contract", failed=True)
    return 2


KEY = re.compile(r"^[a-z][a-z0-9]*$")


def add_steps(text: str) -> int:
    wanted = text.strip()
    entry: catalog.StepPackage | None = None
    if KEY.match(wanted):
        entry = catalog.step_package(wanted)
        if entry is None:
            known = ", ".join(p.key for p in catalog.STEP_PACKAGES)
            why = "The command takes the short names of its catalog, or a requirement."
            if wanted in ("local", *catalog.CONTRACTS):
                return fail(
                    "steps",
                    Refusal(
                        f"{wanted} has no step package; known: {known}. "
                        "Write a step of your own: uv run skein make step <name>",
                        why,
                        "Choose a known one, or write the step.",
                        seen=(
                            f"{wanted} has no step package; known: {known}",
                            "Choose a known one, or write a step of your own: "
                            "uv run skein make step <name>",
                        ),
                    ),
                )
            return fail(
                "steps",
                Refusal(
                    f"unknown step package {wanted!r}; known: {known}, or a requirement",
                    why,
                    "Choose a known one, or write what uv add takes.",
                ),
            )
        name, extras, spec = entry.package, frozenset[str](), requirement(entry.package)
    else:
        parsed = parse(wanted)
        if parsed is None:
            return fail(
                "steps",
                Refusal(
                    f"{wanted!r} is not a requirement (name @ git+..., name>=1)",
                    "The command takes a short name of its catalog, or what uv add takes.",
                    "Correct it, and put it between quotes.",
                ),
            )
        (name, extras), spec = parsed, wanted
    found = project_and_uv("steps")
    if isinstance(found, int):
        return found
    project = found
    changes = Changes(project)

    installed = is_dependency(project / "pyproject.toml", name, extras)
    if not installed and not uv_add(project, ["uv", "add", spec], changes, "steps"):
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
    if changes:
        shown.done(f"the project uses {name}")
        shown.changes(changes)
    else:
        shown.result(f"{name} is used already", f"{name} is used already")
    left = [(binding, only) for binding, only in needs.items() if binding not in bound(toml)]
    if left or (entry is not None and entry.note):
        shown.gap()
    for binding, only in left:
        line = f"uv run skein add driver {binding}"
        if binding in catalog.CONTRACT_ONLY:
            line += " --use <module:Class>"
        elif binding in catalog.bindings():
            line += f" --use {catalog.default_driver(binding).provider}"
        some = f", only for {', '.join(only)}" if only else ""
        shown.tell(
            line + (f"     # only for {', '.join(only)}" if only else ""),
            "missing",
            f"a driver for {binding}{some}",
            line,
        )
    if entry is not None and entry.note:
        shown.gap()
        shown.tell(f"note: {entry.note}", "note", entry.note)
    shown.checked(project)
    return 0


def _installed_needs(
    project: Path, name: str, changes: Changes
) -> dict[str, tuple[str, ...]] | None:
    """binding -> () for the bindings the installed steps of `name` declare, read with
    `skein catalog --format json`; None when it cannot be read or has no step of it."""
    args = ["uv", "run", "skein", "catalog", "--format", "json"]
    done = shown.run(args, project)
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
