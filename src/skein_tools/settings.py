"""A driver's settings, read with the core (`skein config --json`) and written where they
belong: YAML for plain settings, `.env.example` for secrets (docs/commands.md · add driver)."""

from __future__ import annotations

import json
import os
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import tomlkit
from skein import look

from skein_tools import catalog, shown
from skein_tools.project import Changes, add_env_example, merge_yaml, name_yaml_defaults
from skein_tools.shown import Refusal


@dataclass(frozen=True)
class Setting:
    name: str  # the key under the binding: `model`, `api_key`
    secret: bool
    missing: bool  # required, no default, and no value yet
    doc: str
    default: Any = None  # None too when the value comes from somewhere else


def config_folder(project: Path) -> Path:
    """`[skein] config` of `skein.toml`, `config/` by default (core docs/17)."""
    doc = tomlkit.parse((project / "skein.toml").read_text(encoding="utf-8"))
    skein = doc.get("skein") or {}
    return project / str(skein.get("config", "config/"))


def env_name(binding: str, name: str) -> str:
    """`model`, `api_key` -> `SKEIN_DRIVERS__MODEL__API_KEY` (core docs/17)."""
    return f"SKEIN_DRIVERS__{binding.upper().replace('-', '_')}__{name.upper()}"


def read_settings(project: Path, binding: str) -> list[Setting] | str:
    """The settings of `drivers.<binding>`, or the reason they cannot be read."""
    args = ["uv", "run", "skein", "config", f"drivers.{binding}", "--json"]
    done = shown.run(args, project)
    try:
        data: Any = json.loads(done.stdout)
        items = data["settings"]
    except (ValueError, KeyError, TypeError):
        return (done.stderr or done.stdout).strip() or f"exit status {done.code}"
    prefix = f"drivers.{binding}."
    return [
        Setting(
            str(item["address"]).removeprefix(prefix),
            bool(item.get("secret")),
            item.get("source") == "missing",
            str(item.get("doc") or ""),
            item.get("value") if item.get("source") == "default" else None,
        )
        for item in items
    ]


def write_settings(
    project: Path,
    binding: str,
    settings: list[Setting],
    changes: Changes,
    values: dict[str, Any] | None = None,
) -> list[str]:
    """Write `config/drivers/<binding>.yaml` (plain settings that still need a value, `values`,
    and the others as comments) and `.env.example` (every secret). Returns the variable names of
    the secrets that have to be set."""
    given = dict(values or {})
    wanted: dict[str, Any] = {
        s.name: None for s in settings if s.missing and not s.secret and s.name not in given
    }
    wanted.update(given)
    comments = {s.name: s.doc for s in settings if s.doc}
    if settings or given:
        path = config_folder(project) / "drivers" / f"{binding}.yaml"
        existed = path.exists()
        if not existed:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                f"# Settings of drivers.{binding}. Every setting, its value and its source:\n"
                f"#   uv run skein config drivers.{binding}\n"
                "# Secrets never go here: set them in the environment or in .env.\n",
                encoding="utf-8",
            )
        changed = merge_yaml(path, wanted, comments)
        others = {s.name: s.default for s in settings if not s.secret and s.name not in wanted}
        named = name_yaml_defaults(path, others, comments)
        changes.wrote(path, existed, changed or named or not existed)
    secrets = [env_name(binding, s.name) for s in settings if s.secret]
    env_example = project / ".env.example"
    existed = env_example.exists()
    if add_env_example(env_example, secrets):
        changes.wrote(env_example, existed)
    return [env_name(binding, s.name) for s in settings if s.secret and s.missing]


def unset(project: Path, names: list[str]) -> list[str]:
    """The names that have no value in the environment or in the project's `.env`."""
    dotenv: set[str] = set()
    path = project / ".env"
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.removeprefix("export ").partition("=")
            if sep and value.strip():
                dotenv.add(key.strip())
    return [n for n in names if not os.environ.get(n) and n not in dotenv]


def secret_hint(name: str) -> str:
    return f"set {name} (in .env, or: read -s KEY && export {name}=$KEY)"


def no_address(profile: catalog.Profile) -> str:
    return (
        f"the profile {profile.name} has no address: "
        "set base_url in the settings file of drivers.model"
    )


def tell_secrets(project: Path, names: list[str]) -> None:
    """How to set each secret that has no value yet."""
    for name in unset(project, names):
        shell = f"read -s KEY && export {name}=$KEY"
        shown.tell(secret_hint(name), "missing", name, "set it in .env, or:", shell)


def tell_value(project: Path, binding: str, name: str) -> None:
    """A required setting that is no secret and has no value: where to write it. For a person."""
    path = config_folder(project) / "drivers" / f"{binding}.yaml"
    where = path.relative_to(project) if path.is_relative_to(project) else path
    what = f"{name} of drivers.{binding}"
    if (binding, name) == ("model", "model"):
        what = "the name of the model"
    shown.gap()
    shown.tell("", "missing", what, f"write {name} in {where}")


def tell_address(profile: catalog.Profile) -> None:
    said, _, how = no_address(profile).partition(": ")
    shown.tell(no_address(profile), "missing", said, how)


def unread(command: str, binding: str, reason: str, folder: str | None = None) -> None:
    """The settings of a binding could not be read; the command goes on without them."""
    first, *more = reason.splitlines()
    if more:
        shown.said(reason, look.err())
    shown.warn(
        command,
        Refusal(
            f"cannot read the settings of drivers.{binding}: {first}",
            "So nothing is said here about the settings that still need a value.",
            f"Correct it, then see them with: {_config(binding, folder)}",
        ),
    )


def _config(binding: str, folder: str | None) -> str:
    """`folder`: that of the project, when the command does not stand in it."""
    run = "uv run" if folder is None else f"uv run --directory {shlex.quote(folder)}"
    return f"{run} skein config drivers.{binding}"
