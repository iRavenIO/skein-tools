"""`skein doctor`: whether each executor instance has what the lines on it need
(docs/commands.md · doctor)."""

from __future__ import annotations

import argparse
import dataclasses
from collections.abc import Iterable
from pathlib import Path

from skein import Skein, look
from skein.api.starting import secret_names
from skein.cli.common import stopped_by
from skein.env.config import ExecutorInstance
from skein.executors.base import BaseExecutor
from skein.look.say import ended
from skein.model.plan import Plan, every_line
from skein.registry.settings import resolve_bindings, used_bindings
from skein.storage.project_archive import lock_hash

from skein_tools import catalog, shown
from skein_tools.image import SHORT, has_project, lock_of
from skein_tools.project import find_project
from skein_tools.shown import NO_PROJECT, Refusal

# The core's codes for a line that no step matches and for one that no instance takes.
UNPLACED = {"P002", "P022"}


class DoctorCommand:
    help = "Say whether each executor instance has its type, its image and its secrets."

    def arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--env", default=None, metavar="FILE", help="a file with variables, as for skein run"
        )

    def run(self, args: argparse.Namespace) -> int:
        return doctor(args.env)


@dataclasses.dataclass(frozen=True)
class Said:
    """What is said about one part of an instance. `how` corrects it: a command, which has its own
    line for a person. `hint` is a sentence that only a person gets."""

    text: str
    wrong: bool = False
    how: str = ""
    hint: str = ""
    absent: bool = False  # what is needed is not there

    def line(self) -> str:
        text = f"missing: {self.text}" if self.absent else self.text
        return f"{text}: {self.how}" if self.how else text

    def word(self) -> str:
        if self.wrong:
            return "missing" if self.absent else "wrong"
        return "note" if self.how else ""


def _show(name: str, said: dict[str, Said]) -> None:
    """An instance and its parts: for a person the whole result stands beside the name."""
    shown.tell(name, "failed" if any(s.wrong for s in said.values()) else "ok", name, style="name")
    for key, one in said.items():
        below = [text for text in (one.how, one.hint) if text]
        shown.tell(f"  {key:<8} {one.line()}", one.word(), f"{key:<8} {one.text}", *below)


def doctor(env_file: str | None) -> int:
    project = find_project(Path.cwd())
    if project is None:
        return shown.fail("doctor", NO_PROJECT)
    try:
        sk = Skein(project, env_file=env_file)
        sk.environment  # noqa: B018  reads the file
    except ValueError as error:
        return shown.fail(
            "doctor",
            Refusal(
                str(error),
                "The variables in it say which secrets are there.",
                "Give a file that is there after --env.",
            ),
        )
    if sk.config.problems:
        stopped_by(sk.config.problems)
        return 2

    plans, unread = _plans(sk)
    wrong = 0
    for number, (name, instance) in enumerate(sk.config.executors.items()):
        said = {
            "type": _type(sk, instance),
            "store": Said(instance.store),
            "project": Said(instance.project),
            **({"image": _image(sk, instance)} if "image" in instance.options else {}),
            "secrets": _secrets(sk, instance, plans),
        }
        if number:
            shown.gap()
        _show(name, said)
        wrong += any(item.wrong for item in said.values())
    for flow in unread:
        shown.gap()
        what = f"{flow} has problems, so not all its secrets are known"
        look.failure(
            what if look.err().person else f"{what}; run skein check",
            "A line with a problem does not say which secrets it needs.",
            "Correct the flow. To see its problems: uv run skein check",
            ends=False,
        )
    _end(len(sk.config.executors), wrong, len(unread))
    return 2 if wrong or unread else 0


def _end(instances: int, wrong: int, unread: int) -> None:
    """For a person: how it ended, as `skein check` says it."""
    if not shown.person():
        return
    total = f"{instances} instance{'' if instances == 1 else 's'}"
    if not wrong and not unread:
        ended(look.out(), "ok", f"{total}, nothing is missing")
        return
    parts = [f"{wrong} of {total}"] if wrong else []
    parts += [f"{unread} flow{'' if unread == 1 else 's'} with problems"] if unread else []
    ended(look.out(), "failed", ", ".join(parts))


def _plans(sk: Skein) -> tuple[list[Plan], list[str]]:
    """The plan of each flow, and the flows with a line whose step or instance is not known."""
    plans, unread = [], []
    for flow in sk.flows():
        result = sk.plan(flow)
        if result.plan is None or any(p.code in UNPLACED for p in result.problems):
            unread.append(sk.feature_key(flow))
        if result.plan is not None:
            plans.append(result.plan)
    return plans, unread


def _type(sk: Skein, instance: ExecutorInstance) -> Said:
    kind = instance.type
    if kind not in sk.registry.executor_types:
        part = catalog.part("executor", kind)
        how = f"uv run skein add executor {kind}" if part is not None else ""
        hint = "" if how else "Install the package that has this type."
        return Said(f"{kind}, not installed", True, how, hint)
    if instance.name not in sk.registry.executors:
        start = f"executors.{instance.name}: "
        reasons = [p.message for p in sk.registry.problems if p.message.startswith(start)]
        reason = reasons[0].removeprefix(start) if reasons else "it cannot be used"
        hint = f"Correct [executors.{instance.name}] in skein.toml."
        return Said(f"{kind}, installed, but {reason}", True, hint=hint)
    return Said(f"{kind}, installed")


def _image(sk: Skein, instance: ExecutorInstance) -> Said:
    image = str(instance.options["image"])
    lock = lock_hash(Path(sk.root))
    if lock is None:
        return Said(f"{image}, but the project has no uv.lock", True, "uv lock")
    built_for = lock_of(image)
    again = "uv run skein image build" + (" --full" if instance.project == "image" else "")
    if built_for is None:
        text = f"{image}, its tag does not say for which uv.lock it was built"
        return Said(text, how=again)
    if built_for != lock[:SHORT]:
        return Said(f"{image}, built for another uv.lock", True, again)
    if instance.project == "image" and not has_project(image):
        return Said(f"{image}, built for this uv.lock, but without the project", True, again)
    return Said(f"{image}, built for this uv.lock")


def _secrets(sk: Skein, instance: ExecutorInstance, plans: Iterable[Plan]) -> Said:
    executor = sk.registry.executors.get(instance.name)
    if executor is None:
        return Said("not asked, because the type cannot be used")
    names = list(dict.fromkeys(name for plan in plans for name in _needed(sk, instance, plan)))
    if not names:
        return Said("none needed")
    if isinstance(executor, BaseExecutor):
        executor.environment = sk.environment
    try:
        missing = executor.check_secrets(names)
    except Exception as error:  # a package's own code; a platform that does not answer
        text = f"cannot be asked: {type(error).__name__}: {error}"
        return Said(text, True, hint="Correct it, then run the command again.")
    if missing:
        it = "it" if len(missing) == 1 else "them"
        hint = f"Set {it} in .env, or where this instance reads its secrets."
        return Said(", ".join(missing), True, hint=hint, absent=True)
    return Said(f"none missing ({len(names)} needed)")


def _needed(sk: Skein, instance: ExecutorInstance, plan: Plan) -> list[str]:
    """The secrets of the lines of a plan on this instance, by the name of their variable. An
    OTHERWISE is a line of its own here: it can run on another instance than the line above it."""
    lines = tuple(
        dataclasses.replace(line, otherwise=None, scenario_otherwise=None)
        for line in every_line(plan.lines)
        if line.executor == instance.name
    )
    if not lines:
        return []
    part = dataclasses.replace(plan, lines=lines)
    bindings = used_bindings(part)
    if instance.store == "sync" or any(line.line.sublines.once is not None for line in lines):
        bindings += _store_binding(sk)
    resolved = resolve_bindings(sk.registry, bindings, sk.environment)
    unset = [name for found in resolved.values() for name in found.unset_env.values()]
    return [*secret_names(part, sk.registry, resolved), *unset]


def _store_binding(sk: Skein) -> list[str]:
    """The driver binding whose settings the workers need to open the run store."""
    if sk.store_access() is None:
        return []
    name = sk.config.store_binding or sk.config.store_url.partition("://")[0].lower()
    return [name] if name in sk.config.drivers else []


command = DoctorCommand()
