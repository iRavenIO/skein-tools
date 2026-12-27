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
    first = ("files", "search", "model", "speech", "decide", "vectors", "forecast")
    wave = ("http", "graphql", "shell", "email", "github", "gitlab", "jira", "slack", "mcp")
    services = (
        "argo_cd", "argo_workflows", "artifactory", "azure_devops", "bitbucket", "confluence",
        "discord", "gitea", "jenkins", "linear", "mattermost", "nexus", "notion", "oci", "sentry",
        "snyk", "sonarqube", "teams", "telegram", "youtrack",
    )  # fmt: skip
    assert catalog.bindings() == (*first, *wave, *services)
    assert all(len(catalog.providers(b)) == 1 for b in (*wave, *services))
    assert catalog.providers("model") == ("openai", "anthropic", "minimax", "gemini")
    assert catalog.providers("files") == ("local", "s3")
    assert catalog.providers("decide") == ("typesafe", "openrouter", "perplexity", "openai")
    assert catalog.providers("forecast") == ("local",)
    assert catalog.providers("sql") == ()
    assert catalog.contract_package("sql") == "skein-drivers-sql"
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
    assert catalog.repository_of("skein-core").url == "https://github.com/iRavenIO/Skein"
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


def test_every_contract_has_a_provider_or_is_named_as_having_none() -> None:
    assert set(catalog.CONTRACTS) == set(catalog.bindings()) | set(catalog.CONTRACT_ONLY)
    assert not set(catalog.bindings()) & set(catalog.CONTRACT_ONLY)


def test_the_profiles_are_those_of_the_installed_package() -> None:
    from skein_drivers_model.compatible import profiles

    installed = profiles()
    assert {p.name: p.provider for p in catalog.profiles()} == {
        name: row["api"] for name, row in installed.items()
    }
    deepseek, qwen = catalog.profile("deepseek"), catalog.profile("qwen")
    assert deepseek is not None and deepseek.provider == "openai" and deepseek.has_address
    assert qwen is not None and not qwen.has_address
    # A name has one meaning in `init --model`.
    assert not {p.name for p in catalog.profiles()} & {"fake", *catalog.providers("model")}


def test_without_the_model_package_there_are_no_profiles(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(catalog, "PROFILE_PACKAGE", "no_such_package")
    assert catalog.profiles() == () and catalog.profile("deepseek") is None
    assert "not installed here" in catalog.unknown_profile("deepseek")


def test_the_with_line_of_a_binding() -> None:
    assert catalog.with_line("model") == "WITH the model driver [model]"
