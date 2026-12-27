"""The review of D2: the address of every package, the provider of forecast, and what `add driver`
says is missing, with the real answers of the core."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from skein.cli import main

from skein_tools import catalog, runner
from skein_tools.requirements import requirement
from skein_tools.runner import Completed, FakeRunner
from tests.look.picture import plain
from tests.test_shown import Person

ROOT = Path(__file__).parents[1]
ANSWERS = Path(__file__).parent / "answers"


def folders(repository: str, listed: str) -> set[str]:
    beside = ROOT.parent / repository / "packages"
    if beside.is_dir():
        return {one.name for one in beside.iterdir() if (one / "pyproject.toml").is_file()}
    return set((ANSWERS / listed).read_text(encoding="utf-8").split())


def test_the_address_of_every_package_names_its_folder() -> None:
    drivers = {one.package for one in catalog.DRIVERS}
    drivers |= {*catalog.CONTRACT_ONLY.values(), catalog.SERVICE_PACKAGE}
    for packages, repository, listed in (
        (drivers, "Drivers", "driver_packages.txt"),
        ({one.package for one in catalog.STEP_PACKAGES}, "Steps", "step_packages.txt"),
    ):
        real = folders(repository, listed)
        found = {one: requirement(one).partition("#subdirectory=packages/")[2] for one in packages}
        assert {one: folder for one, folder in found.items() if folder not in real} == {}


def test_forecast_has_a_provider() -> None:
    found = catalog.driver("forecast", "local")
    assert found is not None and found.use == "skein_drivers_forecast:LocalForecast"
    assert "forecast" not in catalog.CONTRACT_ONLY


class Real(FakeRunner):
    """`skein config` answers for real; nothing is installed."""

    def run(self, args: list[str], cwd: Path) -> Completed:
        answered = super().run(args, cwd)
        if args[:4] != ["uv", "run", "skein", "config"]:
            return answered
        skein = str(Path(sys.executable).parent / "skein")
        done = subprocess.run(
            [skein, *args[3:]], cwd=cwd, capture_output=True, text=True, check=False, timeout=60
        )
        return Completed(done.returncode, done.stdout, done.stderr)


SERVICES = [one.binding for one in catalog.DRIVERS if one.provider == "api"]


@pytest.mark.parametrize("binding", SERVICES)
def test_a_missing_value_is_said_once_and_only_a_required_one(
    binding: str, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (project / "pyproject.toml").write_text('[project]\nname = "shop"\ndependencies = []\n')
    monkeypatch.setattr(runner, "RUNNER", Real())
    person = Person(monkeypatch)
    person.reads(400)
    assert main(["add", "driver", binding]) == 0
    seen = plain(person.text.getvalue())
    assert "(C003)" not in seen and "(C005)" not in seen, seen
    missing = [line for line in seen.splitlines() if "missing" in line]  # a note may name others
    optional = ("CLIENT_KEY", "PRIVATE_KEY", "WEBHOOK_URL")
    assert not any(f"__{name}" in line for name in optional for line in missing), seen
