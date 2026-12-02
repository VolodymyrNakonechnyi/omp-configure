"""Coordinator: runs the agents over a shared blackboard and isolates their failures."""
from __future__ import annotations

import time
from typing import Any, Callable

from .agents import (
    ComplexityAgent,
    DecisionAgent,
    DuplicationAgent,
    HistoryAgent,
    RepositoryAgent,
    SecurityAgent,
    StyleAgent,
    TestAgent,
)
from .config import load_config
from .model import Blackboard, Message

ANALYSIS_AGENTS = ("complexity", "style", "security", "testing", "duplication", "history")


class Coordinator:
    """Repository agent first, then the independent analysis agents, then the decision agent.

    An analysis agent that fails is logged and skipped: the decision agent still works with the
    evidence the remaining agents produced (missing indicators count as zero)."""

    def __init__(self, config: dict[str, Any] | None = None, at: str | None = None, with_labels: bool = False,
                 skip: tuple[str, ...] = (), progress: Callable[[str, str], None] | None = None, ref: str | None = None):
        self.config = config or load_config()
        self.at = at
        self.ref = ref
        self.with_labels = with_labels
        self.skip = set(skip)
        self.progress = progress

    def agents(self):
        cfg = self.config
        yield RepositoryAgent(cfg, at=self.at, ref=self.ref)
        for agent in (ComplexityAgent(cfg), StyleAgent(cfg), SecurityAgent(cfg), TestAgent(cfg), DuplicationAgent(cfg), HistoryAgent(cfg, with_labels=self.with_labels)):
            if agent.name not in self.skip:
                yield agent
        yield DecisionAgent(cfg)

    def run(self, source: str) -> Blackboard:
        board = Blackboard(source=source)
        for agent in self.agents():
            if self.progress:
                self.progress(agent.name, "start")
            start = time.perf_counter()
            try:
                detail = agent.run(board)
                status = "ok"
            except Exception as exc:
                if agent.name in ("repository", "decision"):
                    raise
                detail, status = f"{type(exc).__name__}: {exc}", "failed"
            board.messages.append(Message(agent.name, status, detail, time.perf_counter() - start))
            if self.progress:
                self.progress(agent.name, f"{status}: {detail}")
        return board
