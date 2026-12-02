"""Check treeqa metrics against astqa (equal to ESLint complexity) on this repository and against lizard on other repositories.

usage: python tools/treeqa/scripts/validate.py [--out validation.json] [repo ...]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tools" / "treeqa" / "src"))

from treeqa.project import Config, analyze_project  # noqa: E402


def against_astqa() -> dict:
    out = REPO / ".quality" / "ast.json"
    subprocess.run(["node", "tools/astqa/src/cli.ts", "analyze", "--out", str(out)], cwd=REPO, check=True, capture_output=True)
    ast = json.loads(out.read_text(encoding="utf-8"))
    ref = {(f["path"], fn["line"]): fn for f in ast["files"] for fn in f["functions"]}
    ours = {(fn["file"], fn["line"]): fn for fn in analyze_project(REPO, Config.load(REPO))["functions"]}
    common = sorted(set(ref) & set(ours))
    differ = [k for k in common if (ref[k]["cyclomatic"], ref[k]["cognitive"]) != (ours[k]["cyclomatic"], ours[k]["cognitive"])]
    return {"matched": len(common),
            "cyclomatic_equal": sum(ref[k]["cyclomatic"] == ours[k]["cyclomatic"] for k in common),
            "cognitive_equal": sum(ref[k]["cognitive"] == ours[k]["cognitive"] for k in common),
            "differences": [f"{f}:{line}" for f, line in differ[:20]]}


def against_lizard(repo: Path) -> dict:
    import lizard

    report = analyze_project(repo, Config.load(repo))
    ours = defaultdict(list)
    for fn in report["functions"]:
        ours[(fn["file"], fn["line"])].append(fn["cyclomatic"])
    stats: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for name in {fn["file"] for fn in report["functions"]}:
        for f in lizard.analyze_file(str(repo / name)).function_list:
            values = ours.get((name, f.start_line))
            if not values:
                continue
            s = stats[Path(name).suffix]
            s[0] += 1
            s[1] += int(f.cyclomatic_complexity in values)
            s[2] += int(min(abs(v - f.cyclomatic_complexity) for v in values) <= 1)
    return {"summary": report["summary"], "lizard": {ext: {"matched": a, "equal": b, "within_1": c} for ext, (a, b, c) in stats.items()}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("repos", nargs="*")
    args = ap.parse_args()
    result = {"astqa": against_astqa(), "repos": {Path(r).name: against_lizard(Path(r)) for r in args.repos}}
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    a = result["astqa"]
    print(f"this repository vs astqa (= ESLint complexity): matched {a['matched']} functions, "
          f"cyclomatic equal {a['cyclomatic_equal']}, cognitive equal {a['cognitive_equal']}")
    for name, r in result["repos"].items():
        s = r["summary"]
        print(f"{name}: {s['files']} files {s['languages']}, {s['functions']} functions, routes {s['routes']} "
              f"(public {s['public_routes']}), findings {s['by_severity']}, {s['seconds']} s")
        for ext, v in r["lizard"].items():
            print(f"  lizard {ext}: matched {v['matched']}, equal {v['equal']}, within ±1 {v['within_1']}")


if __name__ == "__main__":
    main()
