"""codeqa compare: a feature branch against main in a copy of the sample repository."""
from __future__ import annotations

import shutil
import subprocess

from codeqa.compare import compare, write_markdown

RISKY = '''def handle(event, mode):
    """New branchy feature."""
    if mode == 1:
        if event:
            return eval(event)
    elif mode == 2:
        for i in range(3):
            if i and event:
                return i
    elif mode == 3:
        while event:
            event = event[1:]
            if event == "x":
                break
    elif mode == 4 or event:
        return 4
    elif mode == 5:
        return 5
    elif mode == 6:
        return 6
    return 0
'''


def _branch(sample_repo, tmp_path):
    repo = tmp_path / "work"
    shutil.copytree(sample_repo, repo)
    subprocess.run(["git", "checkout", "-q", "-b", "feature"], cwd=repo, check=True)
    (repo / "pkg" / "feature.py").write_text(RISKY, encoding="utf-8")
    (repo / "pkg" / "copy.py").write_text("def other(x):\n    return x\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.name=dev", "-c", "user.email=d@x", "commit", "-q", "-m", "add feature"], cwd=repo, check=True)
    (repo / "pkg" / "draft.py").write_text("VALUE = 1\n", encoding="utf-8")
    return repo


def test_compare_reports_changed_files_and_new_findings(sample_repo, tmp_path, config):
    repo = _branch(sample_repo, tmp_path)
    result = compare(str(repo), "main", config)
    rows = {r["path"]: r for r in result["files"]}

    assert set(rows) == {"pkg/feature.py", "pkg/copy.py", "pkg/draft.py"}
    assert rows["pkg/feature.py"]["status"] == "A" and rows["pkg/feature.py"]["before"] is None
    assert rows["pkg/draft.py"]["status"] == "A"
    assert any(f["agent"] == "security" for f in rows["pkg/feature.py"]["new_findings"])
    assert rows["pkg/copy.py"]["status"] == "M"
    assert rows["pkg/copy.py"]["before"]["metrics"]["sloc"] > rows["pkg/copy.py"]["after"]["metrics"]["sloc"]
    assert result["summary"]["new_security"]
    assert "pkg/feature.py" in result["summary"]["changed_without_tests"]
    assert result["base"]["sha"] != result["head"]["sha"]


def test_compare_markdown(sample_repo, tmp_path, config):
    repo = _branch(sample_repo, tmp_path)
    path = write_markdown(compare(str(repo), "main", config), tmp_path / "compare.md")
    text = path.read_text(encoding="utf-8")
    assert "pkg/feature.py" in text and "Нові знахідки безпеки" in text
