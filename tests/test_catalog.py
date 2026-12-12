"""The catalog against the installed packages (T1.2, docs/catalog.md)."""

from __future__ import annotations

import importlib
from importlib.metadata import entry_points
from pathlib import Path
from typing import Any

import pytest
from skein import Skein

from skein_tools import catalog


def load(path: str) -> Any:
    module, name = path.split(":")
    return getattr(importlib.import_module(module), name)


@pytest.mark.parametrize("entry", catalog.DRIVERS, ids=lambda d: f"{d.binding}-{d.provider}")
def test_every_driver_row_imports_and_follows_its_contract(entry: catalog.Driver) -> None:
    cls = load(entry.use)
    assert issubclass(cls, load(catalog.CONTRACTS[entry.binding]))
    assert entry.package.startswith("skein-drivers-")


def test_every_contract_is_the_one_its_package_registers() -> None:
    registered = {e.name: e.load() for e in entry_points(group="skein.drivers")}
    for binding, path in catalog.CONTRACTS.items():
        assert load(path) is registered[binding], binding


def test_a_class_path_that_does_not_import_fails() -> None:
    with pytest.raises(AttributeError):
        load("skein_drivers_model.anthropic:NoSuchModel")


def test_lookups() -> None:
    assert catalog.bindings() == ("files", "search", "model", "speech")
    assert catalog.providers("model") == ("openai", "anthropic", "minimax")
    found = catalog.driver("model", "anthropic")
    assert found is not None and found.extra == "anthropic"
    assert catalog.driver("model", "local") is None
    assert catalog.default_driver("model").provider == "anthropic"
    assert catalog.default_driver("files").provider == "local"
    assert {catalog.default_driver(b).binding for b in catalog.bindings()} == set(
        catalog.bindings()
    )
    data = catalog.step_package("data")
    assert data is not None and data.package == "skein-steps-data"
    assert catalog.step_package("nothing") is None
    assert catalog.repository_of("skein").url == "https://github.com/iRavenIO/Skein"
    assert catalog.repository_of("skein-steps-ai").name == "skein-steps"
    with pytest.raises(KeyError):
        catalog.repository_of("requests")


def _installed_needs(tmp_path: Path, package: str) -> dict[str, set[str]]:
    """binding -> the names of the steps of `package` that declare it."""
    (tmp_path / "skein.toml").write_text(f'[use]\nsteps = ["{package}"]\n')
    needs: dict[str, set[str]] = {}
    for step in Skein(tmp_path).catalog():
        for binding in step["drivers"]:
            needs.setdefault(binding, set()).add(step["name"])
    return needs


@pytest.mark.parametrize("entry", catalog.STEP_PACKAGES, ids=lambda p: p.key)
def test_the_needs_column_agrees_with_the_installed_steps(
    tmp_path: Path, entry: catalog.StepPackage
) -> None:
    installed = _installed_needs(tmp_path, entry.package)
    optional = dict(entry.optional)
    assert set(installed) == set(entry.needs) | set(optional)
    for binding, steps in optional.items():
        assert installed[binding] == set(steps), binding
