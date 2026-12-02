"""A small git repository with known properties, built for every test session."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

COMPLEX = '''import os


def route(kind, value, flag=False):
    """Deliberately branchy function."""
    if kind == "a":
        if value > 1:
            return 1
        elif value > 2:
            return 2
    elif kind == "b":
        for i in range(value):
            if i % 2:
                if flag:
                    return i
    elif kind == "c":
        while value:
            value -= 1
            if value == 3:
                break
    elif kind == "d" and flag:
        return 4
    elif kind == "e" or flag:
        return 5
    elif kind == "f":
        return 6
    return 0
'''

UNSAFE = '''def run(expr):
    return eval(expr)


def helper(x):
    total = 0
    for item in range(x):
        total += item * 2
        total -= item
        total += 1
        total *= 1
    return total
'''

COPY = '''def other(x):
    total = 0
    for item in range(x):
        total += item * 2
        total -= item
        total += 1
        total *= 1
    return total
'''

TEST = '''from pkg.core import route


def test_route():
    assert route("f", 0) == 6
'''


def _commit(repo: Path, message: str, date: str) -> None:
    env = {**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date, "GIT_AUTHOR_NAME": "dev", "GIT_AUTHOR_EMAIL": "d@x",
           "GIT_COMMITTER_NAME": "dev", "GIT_COMMITTER_EMAIL": "d@x"}
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-q", "-m", message], cwd=repo, check=True, env=env)


@pytest.fixture(scope="session")
def sample_repo(tmp_path_factory) -> Path:
    repo = tmp_path_factory.mktemp("sample")
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    (repo / "pkg").mkdir()
    (repo / "tests").mkdir()
    (repo / "docs").mkdir()
    (repo / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "pkg" / "core.py").write_text(COMPLEX, encoding="utf-8")
    (repo / "pkg" / "unsafe.py").write_text(UNSAFE, encoding="utf-8")
    (repo / "docs" / "conf.py").write_text("project = 'x'\n", encoding="utf-8")
    (repo / "tests" / "test_core.py").write_text(TEST, encoding="utf-8")
    _commit(repo, "initial import", "2023-01-01T12:00:00+00:00")
    (repo / "pkg" / "core.py").write_text(COMPLEX + "\n\nVERSION = 2\n", encoding="utf-8")
    _commit(repo, "Fix bug in route", "2023-03-01T12:00:00+00:00")
    (repo / "pkg" / "copy.py").write_text(COPY, encoding="utf-8")
    _commit(repo, "add copy helper", "2023-05-01T12:00:00+00:00")
    (repo / "pkg" / "unsafe.py").write_text(UNSAFE + "\n\nLIMIT = 1\n", encoding="utf-8")
    _commit(repo, "Fix crash in run", "2023-09-01T12:00:00+00:00")
    (repo / "pkg" / "copy.py").write_text(COPY + "\n\nN = 1\n", encoding="utf-8")
    _commit(repo, "Fix typo in docs", "2023-10-01T12:00:00+00:00")
    return repo


@pytest.fixture()
def config(tmp_path):
    from codeqa.config import load_config

    cfg = load_config()
    cfg["repository"]["cache_dir"] = str(tmp_path / "cache")
    cfg["decision"]["model_path"] = str(tmp_path / "missing.json")
    return cfg


@pytest.fixture()
def board(sample_repo, config):
    from codeqa.coordinator import Coordinator

    return Coordinator(config, at="2023-07-01", with_labels=True).run(str(sample_repo))
