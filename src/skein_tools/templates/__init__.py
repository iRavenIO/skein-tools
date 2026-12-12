"""The templates of skein-tools (string.Template, `${name}` placeholders)."""

from __future__ import annotations

from importlib.resources import files
from string import Template


def render(template: str, **values: str) -> str:
    """The template `<template>.tmpl` with every placeholder filled; a missing one raises."""
    text = files(__package__).joinpath(f"{template}.tmpl").read_text(encoding="utf-8")
    return Template(text).substitute(values)
