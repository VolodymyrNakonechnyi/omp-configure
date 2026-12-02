from __future__ import annotations

import json

import pytest

from codeqa import gitutil
from codeqa.cli import main
from codeqa.config import load_config
from codeqa.coordinator import Coordinator
from codeqa.report import write_html, write_json


def test_repo_slug():
    assert gitutil.repo_slug("https://github.com/psf/requests") == "psf__requests"
    assert gitutil.repo_slug("https://github.com/psf/requests.git") == "psf__requests"
    assert gitutil.repo_slug("git@github.com:pallets/flask.git") == "pallets__flask"


def test_git_log_parses_files(sample_repo):
    commits = gitutil.log(sample_repo, "HEAD")
    assert len(commits) == 5
    assert commits[-1].subject == "initial import"
    assert "pkg/core.py" in commits[-1].files


def test_commit_before(sample_repo):
    sha = gitutil.commit_before(sample_repo, "2023-02-01", "HEAD")
    assert gitutil.git(sample_repo, "log", "-1", "--format=%s", sha).strip() == "initial import"


def test_coordinator_messages(board):
    agents = [m.agent for m in board.messages]
    assert agents == ["repository", "complexity", "style", "security", "testing", "duplication", "history", "decision"]
    assert all(m.status == "ok" for m in board.messages)


def test_failed_agent_is_isolated(sample_repo, config, monkeypatch):
    from codeqa.agents import security

    def boom(self, board):
        raise RuntimeError("tool missing")

    monkeypatch.setattr(security.SecurityAgent, "run", boom)
    board = Coordinator(config, at="2023-07-01").run(str(sample_repo))
    failed = [m for m in board.messages if m.status == "failed"]
    assert [m.agent for m in failed] == ["security"]
    assert board.repo_metrics["grade"] in "ABCDE"


def test_skip_agent(sample_repo, config):
    board = Coordinator(config, at="2023-07-01", skip=("duplication",)).run(str(sample_repo))
    assert "duplication" not in [m.agent for m in board.messages]


def test_working_tree_without_git(tmp_path, config):
    (tmp_path / "m.py").write_text("def f(x):\n    return x\n", encoding="utf-8")
    board = Coordinator(config).run(str(tmp_path))
    assert list(board.files) == ["m.py"]
    assert board.files["m.py"].metrics["commits"] == 0


def test_large_files_skipped(tmp_path, config):
    (tmp_path / "small.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "huge.py").write_text("x = 1\n" * 1000, encoding="utf-8")
    config["repository"]["max_file_bytes"] = 1000
    board = Coordinator(config).run(str(tmp_path))
    assert list(board.files) == ["small.py"]
    assert board.repo_metrics["skipped_large_files"] == 1


def test_reports_written(board, tmp_path):
    data = json.loads(write_json(board, tmp_path / "r.json").read_text(encoding="utf-8"))
    assert data["files"][0]["risk"] >= data["files"][-1]["risk"]
    page = write_html(board, tmp_path / "r.html").read_text(encoding="utf-8")
    assert "Звіт про якість коду" in page and "pkg/core.py" in page


def test_config_override(tmp_path):
    path = tmp_path / "c.yaml"
    path.write_text("complexity:\n  function_cc_threshold: 3\n", encoding="utf-8")
    cfg = load_config(path)
    assert cfg["complexity"]["function_cc_threshold"] == 3
    assert cfg["complexity"]["max_params"] == 6


def test_cli_analyze(sample_repo, tmp_path, capsys):
    cfg = tmp_path / "c.yaml"
    cfg.write_text(f"repository:\n  cache_dir: {tmp_path / 'cache'}\n", encoding="utf-8")
    code = main(["analyze", str(sample_repo), "--at", "2023-07-01", "--out", str(tmp_path / "out"), "--config", str(cfg)])
    assert code == 0
    assert (tmp_path / "out" / "report.html").exists()
    assert "Рекомендації" in (tmp_path / "out" / "report.md").read_text(encoding="utf-8")
    assert "Оцінка" in capsys.readouterr().out


def test_cli_requires_command():
    with pytest.raises(SystemExit):
        main([])
