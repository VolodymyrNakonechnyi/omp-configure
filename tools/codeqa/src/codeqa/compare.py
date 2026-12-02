"""Change-level comparison: the same repository at a base commit and in its current state.

Used for reviewing a branch or an OpenSpec change: which changed files became riskier, which findings
appeared or disappeared, and how the project grade moved.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, Callable

from . import gitutil
from .agents.decision import ACTIONS
from .coordinator import Coordinator
from .model import Blackboard
from .report import LEVEL_UA

LEVEL_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}
QUALITY_PARTS = ("q_maintainability", "q_simplicity", "q_tests", "q_style", "q_security", "q_duplication")
FILE_METRICS = ("sloc", "cc_max", "mi", "style_density", "security_score", "dup_ratio", "has_test", "commits")


def changed_files(repo: Path, base: str) -> dict[str, str]:
    """Path → status (A, M, D) between base and the working tree, untracked files included."""
    status: dict[str, str] = {}
    for line in gitutil.git(repo, "diff", "--name-status", "--no-renames", base).splitlines():
        code, _, path = line.partition("\t")
        status[path] = code[0]
    for path in gitutil.git(repo, "ls-files", "--others", "--exclude-standard").splitlines():
        status.setdefault(path, "A")
    return status


def _findings(record: dict | None) -> Counter:
    if not record:
        return Counter()
    return Counter((f["agent"], f["rule"], f.get("severity") or "", f["message"]) for f in record["findings"])


def _file_row(path: str, status: str, before: dict | None, after: dict | None) -> dict[str, Any]:
    row: dict[str, Any] = {"path": path, "status": status}
    for side, rec in (("before", before), ("after", after)):
        row[side] = None if rec is None else {
            "risk": round(rec["risk"], 3),
            "risk_level": rec["risk_level"],
            "actions": rec["actions"],
            "metrics": {k: rec["metrics"].get(k) for k in FILE_METRICS if k in rec["metrics"]},
        }
    old, new = _findings(before), _findings(after)
    row["new_findings"] = [{"agent": a, "rule": r, "severity": sev, "message": m, "count": n} for (a, r, sev, m), n in (new - old).items()]
    row["fixed_findings"] = [{"agent": a, "rule": r, "severity": sev, "message": m, "count": n} for (a, r, sev, m), n in (old - new).items()]
    if before and after:
        row["risk_delta"] = round(after["risk"] - before["risk"], 3)
        row["level_change"] = LEVEL_ORDER[after["risk_level"]] - LEVEL_ORDER[before["risk_level"]]
    return row


def compare(source: str, base: str, config: dict, progress: Callable[[str, str], None] | None = None) -> dict[str, Any]:
    repo = Path(source).resolve()
    base_sha = gitutil.git(repo, "merge-base", base, "HEAD").strip()
    head_sha = gitutil.git(repo, "rev-parse", "HEAD").strip()
    status = changed_files(repo, base_sha)

    before: Blackboard = Coordinator(config, ref=base_sha, progress=progress).run(str(repo))
    after: Blackboard = Coordinator(config, progress=progress).run(str(repo))
    b, a = before.as_dict(), after.as_dict()
    b_files = {f["path"]: f for f in b["files"]}
    a_files = {f["path"]: f for f in a["files"]}

    analysed = [p for p in status if p in a_files or p in b_files]
    files = [_file_row(p, status[p], b_files.get(p), a_files.get(p)) for p in sorted(analysed)]
    files.sort(key=lambda r: -(r["after"] or r["before"])["risk"])
    rb, ra = b["repo_metrics"], a["repo_metrics"]
    return {
        "source": str(repo),
        "base": {"ref": base, "sha": base_sha, "grade": rb["grade"], "quality_index": rb["quality_index"]},
        "head": {"sha": head_sha, "working_tree": True, "grade": ra["grade"], "quality_index": ra["quality_index"]},
        "quality_delta": round(ra["quality_index"] - rb["quality_index"], 2),
        "grade_change": rb["grade"] != ra["grade"],
        "parts": {k: {"before": rb.get(k), "after": ra.get(k)} for k in QUALITY_PARTS},
        "repo_metrics": {k: {"before": rb.get(k), "after": ra.get(k)} for k in ("source_files", "sloc", "test_files", "modules_with_tests", "security_issues", "style_violations", "dup_ratio")},
        "changed": {
            "total": len(status),
            "analysed": len(files),
            "not_analysed": sorted(p for p in status if p not in a_files and p not in b_files),
        },
        "files": files,
        "summary": {
            "riskier": sum(1 for r in files if r.get("level_change", 0) > 0),
            "safer": sum(1 for r in files if r.get("level_change", 0) < 0),
            "new_high_or_critical": [r["path"] for r in files if r["after"] and r["after"]["risk_level"] in ("high", "critical") and (not r["before"] or r["before"]["risk_level"] not in ("high", "critical"))],
            "new_findings": sum(sum(f["count"] for f in r["new_findings"]) for r in files),
            "fixed_findings": sum(sum(f["count"] for f in r["fixed_findings"]) for r in files),
            "new_security": [f"{r['path']}: {f['rule']} ({f['severity'] or '?'}) {f['message']}" for r in files for f in r["new_findings"] if f["agent"] == "security"],
            "new_security_high": [f"{r['path']}: {f['rule']} {f['message']}" for r in files for f in r["new_findings"] if f["agent"] == "security" and (f["severity"] or "").lower() in ("high", "critical")],
            "changed_without_tests": [r["path"] for r in files if r["after"] and not r["after"]["metrics"].get("has_test")],
        },
    }


def _fmt(value: Any, digits: int = 2) -> str:
    if value is None:
        return "–"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def write_markdown(result: dict[str, Any], path: Path) -> Path:
    b, h, s = result["base"], result["head"], result["summary"]
    sign = "+" if result["quality_delta"] >= 0 else ""
    lines = [
        "# codeqa: порівняння зі станом бази",
        "",
        f"База `{b['ref']}` ({b['sha'][:8]}): **{b['grade']}**, індекс {b['quality_index']:.1f} → поточний стан: **{h['grade']}**, індекс {h['quality_index']:.1f} ({sign}{result['quality_delta']:.1f}).",
        "",
        f"Змінено файлів: {result['changed']['total']}, проаналізовано: {result['changed']['analysed']}. "
        f"Ризикованіших: {s['riskier']}, менш ризикованих: {s['safer']}; нових знахідок: {s['new_findings']}, усунено: {s['fixed_findings']}.",
        "",
        "| Складова індексу | База | Зараз |",
        "| --- | --- | --- |",
        *[f"| {k} | {_fmt(v['before'])} | {_fmt(v['after'])} |" for k, v in result["parts"].items()],
        "",
        "## Змінені файли",
        "",
        "| Файл | Стан | Ризик: база → зараз | Рівень | V(G) max | Тест | Дії | Нові знахідки |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in result["files"]:
        bef, aft = r["before"], r["after"]
        risk = f"{_fmt(bef and bef['risk'])} → {_fmt(aft and aft['risk'])}"
        level = f"{LEVEL_UA[bef['risk_level']] if bef else '–'} → {LEVEL_UA[aft['risk_level']] if aft else 'видалено'}"
        m = (aft or bef)["metrics"]
        actions = ", ".join(ACTIONS[x] for x in (aft or {}).get("actions", [])) or "–"
        new = "; ".join(f"{f['rule']} ×{f['count']}" for f in r["new_findings"]) or "–"
        lines.append(f"| `{r['path']}` | {r['status']} | {risk} | {level} | {_fmt(m.get('cc_max'), 0)} | {'так' if m.get('has_test') else 'ні'} | {actions} | {new} |")
    if s["new_security"]:
        lines += ["", "## Нові знахідки безпеки", "", *[f"- {x}" for x in s["new_security"]]]
    if s["changed_without_tests"]:
        lines += ["", "## Змінені модулі без тестів", "", *[f"- `{x}`" for x in s["changed_without_tests"]]]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def write_json(result: dict[str, Any], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
