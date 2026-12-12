"""A driver's settings, read with the core (`skein config --json`) and written where they
belong: YAML for plain settings, `.env.example` for secrets (docs/commands.md · add driver)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import tomlkit

from skein_tools import runner
from skein_tools.project import Changes, add_env_example, merge_yaml


@dataclass(frozen=True)
class Setting:
    name: str  # the key under the binding: `model`, `api_key`
    secret: bool
    missing: bool  # required, no default, and no value yet
    doc: str


def config_folder(project: Path) -> Path:
    """`[skein] config` of `skein.toml`, `config/` by default (core docs/17)."""
    doc = tomlkit.parse((project / "skein.toml").read_text(encoding="utf-8"))
    skein = doc.get("skein") or {}
    return project / str(skein.get("config", "config/"))


def env_name(binding: str, name: str) -> str:
    """`model`, `api_key` -> `SKEIN_DRIVERS__MODEL__API_KEY` (core docs/17)."""
    return f"SKEIN_DRIVERS__{binding.upper().replace('-', '_')}__{name.upper()}"


def read_settings(project: Path, binding: str, changes: Changes) -> list[Setting] | str:
    """The settings of `drivers.<binding>`, or the reason they cannot be read."""
    args = ["uv", "run", "skein", "config", f"drivers.{binding}", "--json"]
    done = runner.get().run(args, project)
    changes.ran(args)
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
    """Write `config/drivers/<binding>.yaml` (plain settings that still need a value, and
    `values`) and `.env.example` (every secret). Returns the secret variable names."""
    given = dict(values or {})
    wanted: dict[str, Any] = {
        s.name: None for s in settings if s.missing and not s.secret and s.name not in given
    }
    wanted.update(given)
    comments = {s.name: s.doc for s in settings if s.doc}
    if settings:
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
        changes.wrote(path, existed, merge_yaml(path, wanted, comments) or not existed)
    secrets = [env_name(binding, s.name) for s in settings if s.secret]
    env_example = project / ".env.example"
    existed = env_example.exists()
    if add_env_example(env_example, secrets):
        changes.wrote(env_example, existed)
    return secrets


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
