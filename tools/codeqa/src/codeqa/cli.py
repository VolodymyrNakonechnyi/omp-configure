"""Command line: codeqa analyze <github-url|path> [--at DATE] [--out DIR]; codeqa compare <path> --base main; codeqa ui."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .agents.decision import ACTIONS
from .config import load_config
from .coordinator import Coordinator
from .report import LEVEL_UA, write_html, write_json, write_markdown


def analyze(args) -> int:
    config = load_config(args.config)
    if args.mode:
        config["decision"]["mode"] = args.mode
    if args.budget:
        config["decision"]["budget"] = args.budget
    board = Coordinator(config, at=args.at, progress=lambda a, s: print(f"[{a}] {s}", file=sys.stderr)).run(args.source)
    out = Path(args.out)
    write_json(board, out / "report.json")
    write_html(board, out / "report.html")
    write_markdown(board, out / "report.md")
    rm = board.repo_metrics
    print(f"Оцінка: {rm['grade']} (індекс якості {rm['quality_index']:.1f}/100), файлів {int(rm['source_files'])}, SLOC {int(rm['sloc'])}")
    print("Рекомендації:")
    for r in board.recommendations:
        print(f"  - {r['title']}: {len(r['files'])} файл(ів)")
    print("Найризикованіші файли:")
    for rec in sorted(board.files.values(), key=lambda r: r.risk, reverse=True)[: args.top]:
        print(f"  {rec.risk:.2f} {LEVEL_UA[rec.risk_level]:>9}  {rec.path}  [{', '.join(ACTIONS[a] for a in rec.actions)}]")
    print(f"Звіт: {out / 'report.html'}")
    return 0


def compare_cmd(args) -> int:
    from .compare import compare, write_json as cmp_json, write_markdown as cmp_md

    config = load_config(args.config)
    result = compare(args.source, args.base, config, progress=lambda a, s: print(f"[{a}] {s}", file=sys.stderr))
    out = Path(args.out)
    cmp_json(result, out / "compare.json")
    cmp_md(result, out / "compare.md")
    b, h, s = result["base"], result["head"], result["summary"]
    print(f"{b['grade']} {b['quality_index']:.1f} → {h['grade']} {h['quality_index']:.1f} ({result['quality_delta']:+.1f}); "
          f"змінено {result['changed']['total']}, проаналізовано {result['changed']['analysed']}; "
          f"ризикованіших {s['riskier']}, нових знахідок {s['new_findings']}, без тестів {len(s['changed_without_tests'])}")
    print(f"Звіт: {out / 'compare.md'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="codeqa", description="Мультиагентна система аналізу якості коду GitHub-проєктів")
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser("analyze", help="проаналізувати репозиторій")
    a.add_argument("source", help="URL GitHub-репозиторію або локальний шлях")
    a.add_argument("--at", help="дата знімка, наприклад 2024-06-01 (типово – остання версія)")
    a.add_argument("--out", default="artifacts/analysis", help="тека для report.json і report.html")
    a.add_argument("--config", help="YAML з порогами і вагами агентів")
    a.add_argument("--mode", choices=["rule", "model"], help="спосіб оцінювання ризику агентом рішення")
    a.add_argument("--budget", choices=["files", "lines"], help="бюджет перевірки: у файлах (типово) чи в рядках коду")
    a.add_argument("--top", type=int, default=10)
    a.set_defaults(func=analyze)
    c = sub.add_parser("compare", help="порівняти поточний стан локального репозиторію з базовою гілкою")
    c.add_argument("source", help="шлях до локального git-репозиторію")
    c.add_argument("--base", default="main", help="базова гілка або коміт (порівняння з merge-base)")
    c.add_argument("--out", default="artifacts/compare", help="тека для compare.json і compare.md")
    c.add_argument("--config", help="YAML з порогами і вагами агентів")
    c.set_defaults(func=compare_cmd)
    u = sub.add_parser("ui", help="графічний інтерфейс")
    u.set_defaults(func=lambda _args: __import__("codeqa.ui", fromlist=["main"]).main())
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
