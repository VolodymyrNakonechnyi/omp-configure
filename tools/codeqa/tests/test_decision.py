from __future__ import annotations

import json
import math

from codeqa.agents.decision import FEATURES, feature_vector, grade, model_scores, percentile_ranks, rule_scores


def test_percentile_ranks_ties_and_bounds():
    assert percentile_ranks([1, 2, 2, 3]) == [0.0, 0.5, 0.5, 1.0]
    assert percentile_ranks([5, 5, 5]) == [0.5, 0.5, 0.5]
    assert percentile_ranks([7]) == [0.5]
    assert percentile_ranks([]) == []


def test_rule_scores_monotonic():
    weights = {"a": 1.0, "b": 1.0}
    scores = rule_scores([{"a": 1, "b": 1}, {"a": 2, "b": 2}, {"a": 3, "b": 3}], weights)
    assert scores == sorted(scores)
    assert scores[0] == 0.0 and scores[-1] == 1.0


def test_feature_vector_inverts_mi():
    v = feature_vector({"mi": 30.0, "sloc": 10})
    assert v["mi_inv"] == 70.0
    assert set(v) == set(FEATURES)


def test_model_scores_logistic():
    model = {"features": ["sloc"], "mean": [0.0], "std": [1.0], "coef": [1.0], "intercept": 0.0}
    low, high = model_scores([{"sloc": 0.0}, {"sloc": 100.0}], model)
    assert low == 0.5
    assert math.isclose(high, 1 / (1 + math.exp(-math.log1p(100.0))))


def test_grade_bounds():
    assert grade(90) == "A" and grade(70) == "B" and grade(55) == "C" and grade(40) == "D" and grade(10) == "E"


def test_decision_levels_and_actions(board):
    unsafe = board.files["pkg/unsafe.py"]
    assert unsafe.risk_level in ("critical", "high", "medium", "low")
    levels = [r.risk_level for r in board.files.values()]
    assert levels.count("high") + levels.count("critical") >= 1
    assert "security" in unsafe.actions
    assert "dedupe" in board.files["pkg/copy.py"].actions


def test_decision_risk_in_unit_interval(board):
    assert all(0.0 <= r.risk <= 1.0 for r in board.files.values())


def test_recommendations_sorted_by_priority(board):
    priorities = [r["priority"] for r in board.recommendations]
    assert priorities == sorted(priorities)
    assert all(r["files"] for r in board.recommendations)


def test_quality_index(board):
    rm = board.repo_metrics
    assert 0 <= rm["quality_index"] <= 100
    assert rm["grade"] in "ABCDE"


def test_model_mode(sample_repo, config, tmp_path):
    from codeqa.coordinator import Coordinator

    path = tmp_path / "model.json"
    path.write_text(json.dumps({"features": FEATURES, "mean": [0.0] * len(FEATURES), "std": [1.0] * len(FEATURES),
                                "coef": [0.1] * len(FEATURES), "intercept": -1.0}), encoding="utf-8")
    config["decision"].update({"mode": "model", "model_path": str(path)})
    board = Coordinator(config, at="2023-07-01").run(str(sample_repo))
    assert any("mode=model" in m.detail for m in board.messages)


def test_budget_lines_keeps_risk_and_reorders_levels(sample_repo, config):
    from codeqa.coordinator import Coordinator

    config["decision"]["budget"] = "lines"
    board = Coordinator(config, at="2023-07-01").run(str(sample_repo))
    by_files = Coordinator({**config, "decision": {**config["decision"], "budget": "files"}}, at="2023-07-01").run(str(sample_repo))
    assert {r.path: r.risk for r in board.files.values()} == {r.path: r.risk for r in by_files.files.values()}
    assert len([r for r in board.files.values() if r.risk_level in ("high", "critical")]) >= 1
