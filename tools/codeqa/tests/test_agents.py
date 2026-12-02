from __future__ import annotations

from codeqa.agents.complexity import max_nesting
from codeqa.agents.duplication import normalized_lines
from codeqa.agents.history import is_bugfix
from codeqa.agents.repository import is_test_file
from codeqa.agents.testing import module_names
from codeqa.config import DEFAULTS
import ast
import re


def test_repository_lists_sources_and_tests(board):
    assert set(board.files) == {"pkg/__init__.py", "pkg/core.py", "pkg/unsafe.py", "pkg/copy.py"}
    assert board.test_files == ["tests/test_core.py"]


def test_repository_excludes_docs(board):
    assert "docs/conf.py" not in board.files


def test_snapshot_is_taken_before_date(board):
    assert board.snapshot_date.startswith("2023-05-01")


def test_is_test_file():
    assert is_test_file("tests/x.py")
    assert is_test_file("pkg/test_x.py")
    assert is_test_file("pkg/x_test.py")
    assert is_test_file("conftest.py")
    assert not is_test_file("pkg/testing_utils.py")


def test_complexity_metrics(board):
    core = board.files["pkg/core.py"].metrics
    assert core["cc_max"] > 10
    assert core["complex_functions"] == 1
    assert core["nesting"] >= 4
    assert core["sloc"] > 20
    assert 0 <= core["mi"] <= 100


def test_complexity_finding(board):
    rules = {f.rule for f in board.files["pkg/core.py"].findings}
    assert "high-complexity" in rules


def test_max_nesting():
    tree = ast.parse("def f():\n    if a:\n        for b in c:\n            while d:\n                pass\n")
    assert max_nesting(tree) == 3


def test_style_unused_import(board):
    core = board.files["pkg/core.py"]
    assert core.metrics["style_violations"] >= 1
    assert any(f.rule == "F401" for f in core.findings)


def test_security_eval(board):
    unsafe = board.files["pkg/unsafe.py"]
    assert unsafe.metrics["security_score"] > 0
    assert any(f.agent == "security" and f.rule == "B307" for f in unsafe.findings)
    assert board.files["pkg/core.py"].metrics["security_score"] == 0


def test_testing_agent(board):
    assert board.files["pkg/core.py"].metrics["has_test"] == 1
    assert board.files["pkg/unsafe.py"].metrics["has_test"] == 0
    assert board.repo_metrics["test_ratio"] > 0


def test_module_names():
    assert module_names("src/pkg/sub/mod.py") == {"mod", "sub.mod", "pkg.sub.mod"}
    assert module_names("pkg/__init__.py") == {"pkg"}


def test_duplication(board):
    assert board.files["pkg/copy.py"].metrics["dup_ratio"] > 0.5
    assert board.files["pkg/unsafe.py"].metrics["dup_lines"] > 0
    assert board.files["pkg/core.py"].metrics["dup_lines"] == 0


def test_normalized_lines_skip_blank_and_comments():
    assert [t for _, t in normalized_lines("a = 1\n\n# c\n  b  =  2\n")] == ["a = 1", "b = 2"]


def test_history_before_snapshot(board):
    core = board.files["pkg/core.py"].metrics
    assert core["commits"] == 2
    assert core["prior_bugfixes"] == 1
    assert core["authors"] == 1
    assert board.files["pkg/copy.py"].metrics["commits"] == 1


def test_history_labels_after_snapshot(board):
    assert board.files["pkg/unsafe.py"].labels["defective"] == 1
    assert board.files["pkg/core.py"].labels["defective"] == 0
    assert board.files["pkg/copy.py"].labels["defective"] == 0
    assert board.files["pkg/copy.py"].labels["future_changes"] == 1


def test_bugfix_pattern():
    fix = re.compile(DEFAULTS["history"]["bugfix_pattern"], re.I)
    exclude = re.compile(DEFAULTS["history"]["exclude_pattern"], re.I)
    assert is_bugfix("Fix crash when url is empty", fix, exclude)
    assert is_bugfix("Fixes #12: wrong header", fix, exclude)
    assert not is_bugfix("Fix typo in README", fix, exclude)
    assert not is_bugfix("Add prefix option", fix, exclude)
    assert not is_bugfix("fix ruff pyupgrade findings", fix, exclude)
    assert not is_bugfix("[pre-commit.ci] auto fixes from pre-commit.com hooks", fix, exclude)
    assert not is_bugfix("Fix bug in parser", fix, exclude, [f"m{i}.py" for i in range(11)], 10)
    assert is_bugfix("Fix bug in parser", fix, exclude, ["a.py", "README.md"], 10)
