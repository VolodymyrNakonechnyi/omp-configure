"""Common interface of all agents."""
from __future__ import annotations

from typing import Any

from ..model import Blackboard


class Agent:
    """An agent reads the blackboard, adds its own knowledge and returns a short status line."""

    name = "agent"
    requires: tuple[str, ...] = ()

    def __init__(self, config: dict[str, Any]):
        self.config = config

    def run(self, board: Blackboard) -> str:
        raise NotImplementedError
