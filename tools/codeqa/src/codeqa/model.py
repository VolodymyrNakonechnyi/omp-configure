"""Shared data model: the blackboard that agents read from and write to."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SEVERITY_ORDER = {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}


@dataclass
class Finding:
    """A single problem reported by an agent for a file (and optionally a line)."""

    agent: str
    rule: str
    severity: str
    message: str
    line: int | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"agent": self.agent, "rule": self.rule, "severity": self.severity, "message": self.message, "line": self.line}


@dataclass
class FileRecord:
    """Everything the agents know about one source file."""

    path: str
    metrics: dict[str, float] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    labels: dict[str, float] = field(default_factory=dict)
    risk: float = 0.0
    risk_level: str = "low"
    actions: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "risk": self.risk,
            "risk_level": self.risk_level,
            "actions": self.actions,
            "metrics": self.metrics,
            "findings": [f.as_dict() for f in self.findings],
        }


@dataclass
class Message:
    """Log entry of the coordinator: which agent did what and how long it took."""

    agent: str
    status: str
    detail: str
    seconds: float


@dataclass
class Blackboard:
    """Common workspace of the multi-agent system for one repository snapshot."""

    source: str
    workdir: Path | None = None
    ref: str | None = None
    snapshot: str | None = None
    snapshot_date: str | None = None
    files: dict[str, FileRecord] = field(default_factory=dict)
    test_files: list[str] = field(default_factory=list)
    repo_metrics: dict[str, float] = field(default_factory=dict)
    recommendations: list[dict[str, Any]] = field(default_factory=list)
    messages: list[Message] = field(default_factory=list)

    def record(self, path: str) -> FileRecord:
        if path not in self.files:
            self.files[path] = FileRecord(path)
        return self.files[path]

    def set_metric(self, path: str, name: str, value: float) -> None:
        self.record(path).metrics[name] = float(value)

    def add_finding(self, path: str, finding: Finding) -> None:
        self.record(path).findings.append(finding)

    def metric_column(self, name: str, default: float = 0.0) -> dict[str, float]:
        return {path: rec.metrics.get(name, default) for path, rec in self.files.items()}

    def as_dict(self) -> dict[str, Any]:
        ranked = sorted(self.files.values(), key=lambda r: r.risk, reverse=True)
        return {
            "source": self.source,
            "snapshot": self.snapshot,
            "snapshot_date": self.snapshot_date,
            "repo_metrics": self.repo_metrics,
            "recommendations": self.recommendations,
            "files": [r.as_dict() for r in ranked],
            "messages": [m.__dict__ for m in self.messages],
        }
