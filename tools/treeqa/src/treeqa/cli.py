"""treeqa command line: analyze, routes, query, diff, rules, languages, mcp."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from .languages import SPECS, parser, spec_for
from .metrics import text
from .project import Config, analyze_project, diff_project, list_files, read
from .rules import enclosing_function, load_rules, run_query


def render_analyze(report: dict, top: int) -> str:
    s = report["summary"]
    langs = ", ".join(f"{k} {v}" for k, v in sorted(s["languages"].items()))
    out = [f"{s['files']} files ({langs}) · {s['sloc']} SLOC · {s['functions']} functions · mean V(G) {s['mean_cyclomatic']} · p90 {s['p90_cyclomatic']} · {s['seconds']} s",
           f"routes {s['routes']} (public {s['public_routes']}) · import cycles {s['cycles']} · findings {s['by_severity']}", ""]
    for f in report["findings"][:top]:
        cwe = f" ({f['cwe']})" if f["cwe"] else ""
        out.append(f"- {f['severity']:<6} {f['rule']}{cwe} {f['file']}:{f['line']} – {f['message']}")
    if len(report["findings"]) > top:
        out.append(f"… {len(report['findings']) - top} more")
    for cycle in report["graph"]["cycles"][:5]:
        out.append(f"cycle: {' → '.join(cycle)}")
    return "\n".join(out)


def render_routes(routes: list[dict]) -> str:
    rows = [f"{'METHOD':<7}{'PATH':<42}{'AUTH':<14}{'GUARDS / ROLES':<34}HANDLER"]
    for r in routes:
        rows.append(f"{r['method']:<7}{r['path'][:41]:<42}{r['auth']:<14}{', '.join(r['guards'] + r['roles'])[:33]:<34}{r['handler']}")
    return "\n".join(rows)


def render_diff(d: dict) -> str:
    out = [f"{len(d['files'])} changed files against {d['base']} ({d['merge_base'][:7]})", ""]
    out.append(f"routes changed ({len(d['routes'])}):")
    for r in d["routes"]:
        before, after = r.get("before"), r.get("after")
        detail = ""
        if before and after:
            detail = "; ".join(f"{k} {before[k]} → {after[k]}" for k in before if before[k] != after[k])
        out.append(f"- {r['change']} {r['route']} {detail}".rstrip())
    out.append(f"\nattention ({len(d['attention'])}):")
    out += [f"- {a['severity']} {a['file']}:{a['line']} {a['route']}: {a['reason']}" for a in d["attention"]]
    out.append(f"\nnew findings ({len(d['new_findings'])}):")
    out += [f"- {f['severity']:<6} {f['rule']} {f['file']}:{f['line']} – {f['message']}" for f in d["new_findings"]]
    out.append(f"fixed findings ({len(d['fixed_findings'])})")
    out.append(f"\nfunctions with changed complexity ({len(d['functions'])}):")
    for f in d["functions"][:20]:
        b = f["before"]
        was = f"{b['cyclomatic']}/{b['cognitive']}" if b else "new"
        out.append(f"- {f['file']}:{f['line']} {f['function']} V(G)/C {was} → {f['after']['cyclomatic']}/{f['after']['cognitive']}")
    return "\n".join(out)


def query(root: Path, lang: str, source: str, files: str | None, limit: int) -> list[dict]:
    config = Config.load(root)
    hits = []
    for name in list_files(root, config):
        spec = spec_for(name)
        if spec is None or spec.name != lang or (files and not re.search(files, name)):
            continue
        data = read(root, name)
        if data is None:
            continue
        tree = parser(lang).parse(data)
        lines = data.decode("utf-8", "replace").splitlines()
        for _, caps in run_query(tree.root_node, lang, source):
            node = (caps.get("report") or next(iter(caps.values())))[0]
            hits.append({"file": name, "line": node.start_point.row + 1, "scope": enclosing_function(node, spec),
                         "captures": {k: text(v[0])[:80] for k, v in caps.items()},
                         "code": lines[node.start_point.row].strip()[:160]})
            if len(hits) >= limit:
                return hits
    return hits


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="treeqa", description="Language-independent AST analysis for code review agents")
    ap.add_argument("--root", default=".", help="project root")
    ap.add_argument("--config", help="treeqa.yml (default: <root>/treeqa.yml)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("analyze")
    a.add_argument("--ref")
    a.add_argument("--top", type=int, default=25)
    a.add_argument("--out")
    a.add_argument("--json", action="store_true")
    r = sub.add_parser("routes")
    r.add_argument("--json", action="store_true")
    q = sub.add_parser("query")
    q.add_argument("language", choices=sorted(SPECS))
    q.add_argument("query")
    q.add_argument("--files")
    q.add_argument("--limit", type=int, default=50)
    d = sub.add_parser("diff")
    d.add_argument("--base", required=True)
    d.add_argument("--out")
    d.add_argument("--json", action="store_true")
    sub.add_parser("rules")
    sub.add_parser("languages")
    sub.add_parser("mcp")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    config = Config.load(root, args.config)

    if args.cmd == "analyze":
        report = analyze_project(root, config, args.ref)
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(report["summary"] | {"findings": report["findings"][: args.top]}, indent=1, ensure_ascii=False) if args.json else render_analyze(report, args.top))
    elif args.cmd == "routes":
        routes = analyze_project(root, config)["routes"]
        print(json.dumps(routes, indent=1) if args.json else render_routes(routes))
    elif args.cmd == "query":
        print(json.dumps(query(root, args.language, args.query, args.files, args.limit), indent=1, ensure_ascii=False))
    elif args.cmd == "diff":
        result = diff_project(root, args.base, config)
        if args.out:
            Path(args.out).parent.mkdir(parents=True, exist_ok=True)
            Path(args.out).write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(result, indent=1, ensure_ascii=False) if args.json else render_diff(result))
    elif args.cmd == "rules":
        for rule in load_rules(config.rules, config.builtin_rules):
            print(f"{rule.id:<36} {rule.severity:<7} {rule.cwe:<8} {', '.join(sorted(rule.queries))}")
        print("api/guarded-route-is-public          high    CWE-306  route model")
        print("api/mutation-without-auth            medium  CWE-306  route model")
        print("complexity/function                  low              metrics")
    elif args.cmd == "languages":
        for spec in SPECS.values():
            print(f"{spec.name:<11} {' '.join(spec.extensions)}")
    elif args.cmd == "mcp":
        from .mcp import serve
        serve(root, args.config)
    return 0


if __name__ == "__main__":
    sys.exit(main())
