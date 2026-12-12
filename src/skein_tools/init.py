"""The `init` command (docs/commands.md). Not built yet."""

from __future__ import annotations

import argparse


class _Stub:
    help = "Not built yet."

    def arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("rest", nargs=argparse.REMAINDER)

    def run(self, args: argparse.Namespace) -> int:
        print("not built yet")
        return 2


command = _Stub()
