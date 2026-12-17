"""The contract every feature implements."""

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Feature:
    """Each features/<name>/entrypoint.py exports one of these as `feature`."""

    name: str
    summary: str
    run: Callable[[list[str]], int]
