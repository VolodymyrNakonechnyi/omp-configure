"""Decision agent: combines the evidence of all agents into a risk score, risk level and actions per file,
and a quality index with prioritised recommendations for the whole repository."""
from __future__ import annotations

import json
import math
from pathlib import Path

from ..model import Blackboard
from .base import Agent

FEATURES = ["cc_max", "sloc", "mi_inv", "style_density", "security_score", "dup_ratio", "commits", "authors", "prior_bugfixes", "no_test"]

ACTIONS = {
    "security": "Усунути потенційну вразливість",
    "refactor": "Спростити складні функції (рефакторинг)",
    "tests": "Додати модульні тести",
    "review": "Посилене рецензування змін (гаряча точка)",
    "dedupe": "Усунути дублювання коду",
    "lint": "Виправити помилки, знайдені лінтером",
}


def feature_vector(metrics: dict[str, float]) -> dict[str, float]:
    """Indicators used by the decision agent; mi_inv grows as maintainability falls."""
    out = {name: float(metrics.get(name, 0.0)) for name in FEATURES}
    out["mi_inv"] = 100.0 - float(metrics.get("mi", 100.0))
    return out


def percentile_ranks(values: list[float]) -> list[float]:
    """Rank in [0, 1] with ties averaged; a constant column gets 0.5."""
    n = len(values)
    if n == 0:
        return []
    order = sorted(range(n), key=lambda i: values[i])
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2
        i = j + 1
    if n == 1 or values[order[0]] == values[order[-1]]:
        return [0.5] * n
    return [r / (n - 1) for r in ranks]


def rule_scores(vectors: list[dict[str, float]], weights: dict[str, float]) -> list[float]:
    """Weighted mean of within-project percentile ranks of the indicators."""
    if not vectors:
        return []
    columns = {name: percentile_ranks([v[name] for v in vectors]) for name in weights}
    total = sum(weights.values())
    return [sum(weights[name] * columns[name][i] for name in weights) / total for i in range(len(vectors))]


def model_scores(vectors: list[dict[str, float]], model: dict) -> list[float]:
    """Logistic model trained by the study (scripts/run_study.py) on log1p-transformed indicators."""
    out = []
    for v in vectors:
        z = model["intercept"]
        for name, mean, std, coef in zip(model["features"], model["mean"], model["std"], model["coef"]):
            z += coef * (math.log1p(max(v[name], 0.0)) - mean) / (std or 1.0)
        out.append(1.0 / (1.0 + math.exp(-z)))
    return out


def grade(index: float) -> str:
    for bound, letter in ((85, "A"), (70, "B"), (55, "C"), (40, "D")):
        if index >= bound:
            return letter
    return "E"


class DecisionAgent(Agent):
    name = "decision"

    def run(self, board: Blackboard) -> str:
        cfg = self.config["decision"]
        records = list(board.files.values())
        vectors = [feature_vector(r.metrics) for r in records]
        mode = cfg["mode"]
        if mode == "model" and Path(cfg["model_path"]).exists():
            scores = model_scores(vectors, json.loads(Path(cfg["model_path"]).read_text(encoding="utf-8")))
        else:
            mode = "rule"
            scores = rule_scores(vectors, cfg["weights"])
        if cfg.get("budget", "files") == "lines":
            priority = [s / max(r.metrics.get("sloc", 0.0), 1.0) for s, r in zip(scores, records)]
        else:
            priority = scores
        order = sorted(range(len(records)), key=lambda i: priority[i], reverse=True)
        n_high = math.ceil(cfg["high_share"] * len(records))
        n_medium = math.ceil(cfg["medium_share"] * len(records))
        for position, i in enumerate(order):
            rec = records[i]
            rec.risk = scores[i]
            rec.risk_level = "high" if position < n_high else "medium" if position < n_high + n_medium else "low"
            if rec.metrics.get("security_high", 0) > 0:
                rec.risk_level = "critical"
            rec.actions = self._actions(rec, rec.risk_level in ("critical", "high"))
        self._summarize(board, records)
        return f"mode={mode}, {sum(r.risk_level in ('critical', 'high') for r in records)} files need attention"

    def _actions(self, rec, priority: bool) -> list[str]:
        m = rec.metrics
        cc = self.config["complexity"]["function_cc_threshold"]
        out = []
        if m.get("security_high", 0) > 0 or m.get("security_score", 0) >= 3:
            out.append("security")
        if m.get("complex_functions", 0) > 0 and (m.get("cc_max", 0) > 2 * cc or m.get("mi", 100) < 20 or priority):
            out.append("refactor")
        if priority and m.get("no_test", 0) and m.get("functions", 0) > 0:
            out.append("tests")
        if priority and (m.get("prior_bugfixes", 0) >= 2 or m.get("commits", 0) >= 10):
            out.append("review")
        if m.get("dup_ratio", 0) > 0.25:
            out.append("dedupe")
        if m.get("style_severe", 0) > 0:
            out.append("lint")
        return out

    def _summarize(self, board: Blackboard, records) -> None:
        rm = board.repo_metrics
        functions = sum(r.metrics.get("functions", 0) for r in records)
        complex_share = sum(r.metrics.get("complex_functions", 0) for r in records) / functions if functions else 0.0
        sloc = max(rm.get("sloc", 0.0), 1.0)
        components = {
            "maintainability": min(rm.get("mi_weighted", 0.0), 100.0) / 100.0,
            "simplicity": max(0.0, 1.0 - 5.0 * complex_share),
            "tests": min(1.0, 0.5 * rm.get("modules_with_tests", 0.0) + 0.5 * min(rm.get("test_ratio", 0.0), 1.0)),
            "style": max(0.0, 1.0 - rm.get("style_violations", 0.0) / sloc * 10.0),
            "security": max(0.0, 1.0 - (rm.get("security_high", 0.0) * 5 + rm.get("security_issues", 0.0)) / sloc * 20.0),
            "duplication": max(0.0, 1.0 - 4.0 * rm.get("dup_ratio", 0.0)),
        }
        weights = {"maintainability": 0.25, "simplicity": 0.2, "tests": 0.2, "style": 0.1, "security": 0.15, "duplication": 0.1}
        index = 100.0 * sum(weights[k] * components[k] for k in weights)
        rm.update({f"q_{k}": v for k, v in components.items()})
        rm["complex_function_share"] = complex_share
        rm["quality_index"] = index
        rm["grade"] = grade(index)
        level_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        recommendations = []
        for key, title in ACTIONS.items():
            targets = sorted((r for r in records if key in r.actions), key=lambda r: (level_rank[r.risk_level], -r.risk))
            if not targets:
                continue
            recommendations.append(
                {
                    "action": key,
                    "title": title,
                    "files": [r.path for r in targets],
                    "sloc": sum(r.metrics.get("sloc", 0) for r in targets),
                    "priority": min(level_rank[r.risk_level] for r in targets),
                }
            )
        board.recommendations = sorted(recommendations, key=lambda x: (x["priority"], -len(x["files"])))
