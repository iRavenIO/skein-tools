"""`skein add driver` knows every driver (D2.a): the packages of the repository Drivers when it
lies beside this one, else the list of them in the test data."""

from __future__ import annotations

from pathlib import Path

from skein_tools import catalog

ROOT = Path(__file__).parents[1]
BESIDE = ROOT.parent / "Drivers" / "packages"
LISTED = Path(__file__).parent / "answers" / "driver_packages.txt"
NO_DRIVER = {"openapi"}  # what other driver packages are made with


def listed() -> set[str]:
    return set(LISTED.read_text(encoding="utf-8").split())


def packages() -> set[str]:
    if BESIDE.is_dir():
        return {one.name for one in BESIDE.iterdir() if (one / "pyproject.toml").is_file()}
    return listed()


def names() -> list[str]:
    return sorted(f"skein-drivers-{one.replace('_', '-')}" for one in packages() - NO_DRIVER)


def test_the_list_in_the_test_data_is_that_of_the_repository() -> None:
    assert listed() == packages()


def test_the_catalog_has_every_driver_package() -> None:
    known = {one.package for one in catalog.DRIVERS}
    known |= {*catalog.CONTRACT_ONLY.values(), catalog.SERVICE_PACKAGE}
    assert [one for one in names() if one not in known] == []


def test_the_page_of_the_catalog_names_every_driver_package() -> None:
    page = (ROOT / "docs" / "catalog.md").read_text(encoding="utf-8")
    assert [one for one in names() if f"`{one}`" not in page] == []
