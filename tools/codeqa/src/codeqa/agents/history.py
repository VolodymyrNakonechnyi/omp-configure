"""History agent: change activity of each file before the snapshot and, for evaluation, bug fixes after it."""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime, timedelta

from .. import gitutil
from ..languages import language_of
from ..model import Blackboard, Finding
from .base import Agent

DAY = 86400


def is_bugfix(subject: str, fix: re.Pattern, exclude: re.Pattern, files: list[str] | None = None, max_files: int | None = None) -> bool:
    """Keyword rule of Mockus and Votta; tooling chores and mass changes touching many source files are not fixes."""
    if max_files is not None and files is not None and sum(language_of(f) is not None for f in files) > max_files:
        return False
    return bool(fix.search(subject)) and not exclude.search(subject)


class HistoryAgent(Agent):
    name = "history"

    def __init__(self, config, with_labels: bool = False):
        super().__init__(config)
        self.with_labels = with_labels

    def run(self, board: Blackboard) -> str:
        if board.snapshot is None:
            for rec in board.files.values():
                rec.metrics.update({"commits": 0.0, "authors": 0.0, "prior_bugfixes": 0.0, "age_days": 0.0, "days_since_change": 0.0})
            return "no git history"
        cfg = self.config["history"]
        fix = re.compile(cfg["bugfix_pattern"], re.I)
        exclude = re.compile(cfg["exclude_pattern"], re.I)
        t0 = datetime.fromisoformat(board.snapshot_date)
        t0_ts = int(t0.timestamp())
        since_ts = t0_ts - cfg["lookback_days"] * DAY
        history = gitutil.log(board.workdir, board.snapshot)
        commits = defaultdict(int)
        authors = defaultdict(set)
        bugfixes = defaultdict(int)
        first_seen: dict[str, int] = {}
        last_seen: dict[str, int] = {}
        window_commits = 0
        for c in history:
            in_window = c.timestamp >= since_ts
            window_commits += int(in_window)
            bug = is_bugfix(c.subject, fix, exclude, c.files, cfg["max_fix_files"])
            for path in c.files:
                if path not in board.files:
                    continue
                first_seen[path] = min(first_seen.get(path, c.timestamp), c.timestamp)
                last_seen[path] = max(last_seen.get(path, c.timestamp), c.timestamp)
                if in_window:
                    commits[path] += 1
                    authors[path].add(c.author)
                    bugfixes[path] += int(bug)
        for path, rec in board.files.items():
            rec.metrics["commits"] = float(commits[path])
            rec.metrics["authors"] = float(len(authors[path]))
            rec.metrics["prior_bugfixes"] = float(bugfixes[path])
            rec.metrics["age_days"] = (t0_ts - first_seen[path]) / DAY if path in first_seen else 0.0
            rec.metrics["days_since_change"] = (t0_ts - last_seen[path]) / DAY if path in last_seen else 0.0
            if bugfixes[path] >= 3:
                rec.findings.append(Finding(self.name, "bug-prone", "medium", f"{bugfixes[path]} виправлень помилок за останній рік"))
        board.repo_metrics["commits_lookback"] = float(window_commits)
        board.repo_metrics["authors_lookback"] = float(len({c.author for c in history if c.timestamp >= since_ts}))
        if self.with_labels:
            self._label(board, t0, fix, exclude)
        return f"{window_commits} commits in the last {cfg['lookback_days']} days"

    def _label(self, board: Blackboard, t0: datetime, fix: re.Pattern, exclude: re.Pattern) -> None:
        """Ground truth for the study: was the file touched by a bug-fix commit within the horizon after t0."""
        horizon = t0 + timedelta(days=self.config["history"]["horizon_days"])
        future = gitutil.log(board.workdir, board.ref, since=t0.isoformat(), until=horizon.isoformat())
        fixes = defaultdict(int)
        changes = defaultdict(int)
        for c in future:
            if c.timestamp <= int(t0.timestamp()):
                continue
            bug = is_bugfix(c.subject, fix, exclude, c.files, self.config["history"]["max_fix_files"])
            for path in c.files:
                if path in board.files:
                    changes[path] += 1
                    fixes[path] += int(bug)
        for path, rec in board.files.items():
            rec.labels = {"future_bugfixes": float(fixes[path]), "defective": float(fixes[path] > 0), "future_changes": float(changes[path])}
        board.repo_metrics["future_commits"] = float(len(future))
