"""Shared execution contract for local and remote sessions."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Result:
    output: str = ""
    log: str = ""
    failed: bool = False


class EngineError(RuntimeError):
    """The session cannot safely start or continue."""


class Engine(Protocol):
    def execute(self, code: str) -> Result: ...
    def close(self) -> None: ...
