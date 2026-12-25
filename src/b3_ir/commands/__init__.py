"""CLI commands kept in their own modules.

Each module exposes ``register(sub)``, which adds its parser to the subcommands and
sets ``handler``: a function that takes the parsed arguments and returns the exit code.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    Subparsers = argparse._SubParsersAction[argparse.ArgumentParser]

_REGISTER: tuple[Callable[[Subparsers], None], ...] = ()


def register(sub: Subparsers) -> None:
    for add in _REGISTER:
        add(sub)
