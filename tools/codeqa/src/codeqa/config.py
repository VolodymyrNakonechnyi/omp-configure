"""Configuration: thresholds and weights of the agents, read from YAML."""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml

DEFAULTS: dict[str, Any] = {
    "repository": {
        "cache_dir": "data/repos",
        "languages": ["python", "typescript"],
        "exclude_dirs": ["docs", "doc", "examples", "example", "benchmarks", "vendor", "_vendor", "third_party", "build", "dist", ".git", ".tox", "venv", ".venv", "migrations", "profiling", "fixtures", "node_modules", "coverage", "out", ".next", "public", "drizzle"],
        "max_file_bytes": 300000,
    },
    "complexity": {"function_cc_threshold": 10, "long_function_lines": 60, "max_params": 6},
    "style": {"select": ["E", "F", "W", "B", "SIM"], "ignore": ["E501"], "line_length": 120, "oxlint": ["npx", "-y", "oxlint@1.79.0"]},
    "security": {"severity_weights": {"LOW": 1, "MEDIUM": 3, "HIGH": 5}, "confidence_weights": {"LOW": 0.5, "MEDIUM": 0.8, "HIGH": 1.0}},
    "duplication": {"window": 6, "min_chars": 30},
    "history": {
        "lookback_days": 365,
        "horizon_days": 365,
        "bugfix_pattern": r"\b(fix(e[sd]|ing)?|bugs?|defects?|regressions?|crash(es|ed)?|errors?|broken|incorrect|wrong|faults?|issues?)\b",
        "exclude_pattern": r"\b(typos?|docs?|documentation|changelog|readme|lint(ing|er|s)?|format(ting|ter)?|spelling|grammar|ruff|pyupgrade|flake8|isort|black|mypy|pyright|pylint|pre-commit(\.ci)?|typing|type hints?|annotations?)\b",
        "max_fix_files": 10,
    },
    "decision": {
        "mode": "rule",
        "budget": "files",
        "model_path": "configs/risk_model.json",
        "weights": {
            "cc_max": 1.0,
            "sloc": 1.0,
            "mi_inv": 0.5,
            "style_density": 0.5,
            "security_score": 0.5,
            "dup_ratio": 0.5,
            "commits": 1.5,
            "authors": 1.0,
            "prior_bugfixes": 1.5,
            "no_test": 0.5,
        },
        "high_share": 0.2,
        "medium_share": 0.3,
    },
}


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    """Defaults overridden by an optional YAML file."""
    if path is None:
        return copy.deepcopy(DEFAULTS)
    with Path(path).open(encoding="utf-8") as handle:
        return _merge(DEFAULTS, yaml.safe_load(handle) or {})
