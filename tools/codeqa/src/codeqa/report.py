"""Reports of the analysis: machine-readable JSON and a self-contained HTML page."""
from __future__ import annotations

import html
import json
from pathlib import Path

from .agents.decision import ACTIONS
from .model import Blackboard

LEVEL_UA = {"critical": "критичний", "high": "високий", "medium": "середній", "low": "низький"}
LEVEL_COLOR = {"critical": "#b3261e", "high": "#e8710a", "medium": "#c9a400", "low": "#2e7d32"}


def write_json(board: Blackboard, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(board.as_dict(), ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return path


def write_html(board: Blackboard, path: Path, top: int = 30) -> Path:
    rm = board.repo_metrics
    esc = html.escape
    files = sorted(board.files.values(), key=lambda r: r.risk, reverse=True)
    rows = []
    for rec in files[:top]:
        m = rec.metrics
        rows.append(
            f"<tr><td>{esc(rec.path)}</td><td style='color:{LEVEL_COLOR[rec.risk_level]}'>{LEVEL_UA[rec.risk_level]}</td>"
            f"<td>{rec.risk:.2f}</td><td>{int(m.get('sloc', 0))}</td><td>{int(m.get('cc_max', 0))}</td><td>{m.get('mi', 0):.0f}</td>"
            f"<td>{int(m.get('commits', 0))}</td><td>{int(m.get('prior_bugfixes', 0))}</td><td>{esc('; '.join(ACTIONS[a] for a in rec.actions))}</td></tr>"
        )
    recs = "".join(
        f"<li><b>{esc(r['title'])}</b>: {len(r['files'])} файл(ів), {int(r['sloc'])} рядків коду – {esc(', '.join(r['files'][:5]))}{' …' if len(r['files']) > 5 else ''}</li>"
        for r in board.recommendations
    )
    agents = "".join(f"<tr><td>{esc(m.agent)}</td><td>{esc(m.status)}</td><td>{m.seconds:.2f} с</td><td>{esc(m.detail)}</td></tr>" for m in board.messages)
    page = f"""<!doctype html><html lang="uk"><head><meta charset="utf-8"><title>Якість коду: {esc(board.source)}</title>
<style>body{{font-family:sans-serif;margin:24px;color:#1b1b1b}}table{{border-collapse:collapse;margin:12px 0}}td,th{{border:1px solid #ccc;padding:4px 8px;font-size:13px;text-align:left}}th{{background:#eef}}.grade{{font-size:40px;font-weight:bold}}</style></head><body>
<h1>Звіт про якість коду</h1>
<p>Джерело: {esc(board.source)}<br>Знімок: {esc(str(board.snapshot))} ({esc(str(board.snapshot_date))})</p>
<p class="grade">Оцінка {esc(str(rm.get('grade', '?')))} · індекс якості {rm.get('quality_index', 0):.1f} / 100</p>
<p>Файлів: {int(rm.get('source_files', 0))}, рядків коду: {int(rm.get('sloc', 0))}, тестових файлів: {int(rm.get('test_files', 0))},
індекс супроводжуваності: {rm.get('mi_weighted', 0):.1f}, порушень стилю: {int(rm.get('style_violations', 0))},
потенційних вразливостей: {int(rm.get('security_issues', 0))}, дубльованих рядків: {rm.get('dup_ratio', 0):.1%}</p>
<h2>Рекомендації</h2><ol>{recs}</ol>
<h2>Файли з найвищим ризиком</h2>
<table><tr><th>Файл</th><th>Ризик</th><th>Оцінка</th><th>SLOC</th><th>CC max</th><th>MI</th><th>Комітів</th><th>Баг-фіксів</th><th>Дії</th></tr>{''.join(rows)}</table>
<h2>Робота агентів</h2><table><tr><th>Агент</th><th>Статус</th><th>Час</th><th>Результат</th></tr>{agents}</table>
<p><i>Рекомендації мають допоміжний характер: остаточне рішення про зміни ухвалює розробник.</i></p>
</body></html>"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page, encoding="utf-8")
    return path


def write_markdown(board: Blackboard, path: Path, top: int = 15) -> Path:
    """Short report for pull requests and coding agents."""
    rm = board.repo_metrics
    lines = [
        f"# Якість коду: {board.source}",
        "",
        f"Знімок `{str(board.snapshot)[:10]}` ({board.snapshot_date}) · **оцінка {rm.get('grade', '?')}** · індекс якості {rm.get('quality_index', 0):.1f}/100",
        "",
        f"Файлів {int(rm.get('source_files', 0))}, SLOC {int(rm.get('sloc', 0))}, MI {rm.get('mi_weighted', 0):.1f}, порушень стилю {int(rm.get('style_violations', 0))}, "
        f"потенційних вразливостей {int(rm.get('security_issues', 0))}, дублювання {rm.get('dup_ratio', 0):.1%}, модулів з тестами {rm.get('modules_with_tests', 0):.0%}.",
        "",
        "## Рекомендації",
        "",
    ]
    for r in board.recommendations:
        lines.append(f"- **{r['title']}** ({len(r['files'])}): " + ", ".join(f"`{f}`" for f in r["files"][:6]) + (" …" if len(r["files"]) > 6 else ""))
    lines += ["", "## Файли з найвищим ризиком", "", "| Файл | Рівень | Ризик | SLOC | V(G) | MI | Комітів | Дії |", "|---|---|---|---|---|---|---|---|"]
    for rec in sorted(board.files.values(), key=lambda r: r.risk, reverse=True)[:top]:
        m = rec.metrics
        lines.append(f"| `{rec.path}` | {LEVEL_UA[rec.risk_level]} | {rec.risk:.2f} | {int(m.get('sloc', 0))} | {int(m.get('cc_max', 0))} | {m.get('mi', 0):.0f} | {int(m.get('commits', 0))} | "
                     + "; ".join(ACTIONS[a] for a in rec.actions) + " |")
    findings = [(rec.path, f) for rec in board.files.values() for f in rec.findings if f.severity in ("critical", "high", "medium") and f.agent in ("security", "complexity")]
    if findings:
        lines += ["", "## Знахідки середньої і високої серйозності", ""]
        lines += [f"- `{p}:{f.line or '?'}` [{f.agent}/{f.rule}] {f.message}" for p, f in findings[:40]]
    lines += ["", "_Рекомендації мають допоміжний характер: рішення ухвалює розробник._", ""]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
