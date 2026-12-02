"""Project analysis and structural diff against a git ref."""
from __future__ import annotations

import re
import statistics
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .graph import Resolver, build_graph, unit_info
from .languages import parser, spec_for
from .metrics import functions, measure_function, sloc
from .routes import extract_routes, go_registrations, link_go_routes, link_python_routes, python_includes
from .rules import SEVERITY, TEST_FILE, Finding, Thresholds, complexity_findings, load_rules, route_findings, run_rules

SKIP = re.compile(r"(^|/)(node_modules|dist|build|out|bin|obj|target|vendor|\.git|\.venv|venv|__pycache__|migrations|drizzle|generated)/|\.d\.ts$|\.min\.js$")


@dataclass
class Config:
    include: str | None = None
    exclude: str | None = None
    rules: list[str] = field(default_factory=list)
    builtin_rules: bool = True
    route_defaults: dict[str, str] = field(default_factory=dict)
    aliases: dict[str, str] = field(default_factory=dict)
    thresholds: Thresholds = field(default_factory=Thresholds)
    max_bytes: int = 400_000

    @classmethod
    def load(cls, root: Path, path: str | None = None) -> "Config":
        file = Path(path) if path else root / "treeqa.yml"
        if not file.exists():
            return cls()
        raw = yaml.safe_load(file.read_text(encoding="utf-8")) or {}
        return cls(include=raw.get("include"), exclude=raw.get("exclude"),
                   rules=[str((file.parent / r).resolve()) for r in raw.get("rules", [])],
                   builtin_rules=raw.get("builtin_rules", True),
                   route_defaults=raw.get("routes", {}).get("default_auth", {}) if isinstance(raw.get("routes", {}).get("default_auth"), dict)
                   else ({"*": raw["routes"]["default_auth"]} if raw.get("routes", {}).get("default_auth") else {}),
                   aliases=raw.get("aliases", {}), thresholds=Thresholds(**raw.get("thresholds", {})))


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout


def git_root(path: Path) -> Path | None:
    try:
        return Path(git(path, "rev-parse", "--show-toplevel").strip())
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def list_files(root: Path, config: Config, ref: str | None = None) -> list[str]:
    if ref:
        names = git(root, "ls-tree", "-r", "--name-only", ref).splitlines()
    elif git_root(root):
        names = git(root, "ls-files", "--cached", "--others", "--exclude-standard").splitlines()
    else:
        names = [str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()]
    keep = []
    for name in names:
        if spec_for(name) is None or SKIP.search(name):
            continue
        if config.include and not re.search(config.include, name):
            continue
        if config.exclude and re.search(config.exclude, name):
            continue
        keep.append(name)
    return sorted(keep)


def read(root: Path, name: str, ref: str | None = None) -> bytes | None:
    try:
        if ref:
            return subprocess.run(["git", "show", f"{ref}:{name}"], cwd=root, capture_output=True, check=True).stdout
        return (root / name).read_bytes()
    except (subprocess.CalledProcessError, OSError):
        return None


@dataclass
class FileResult:
    file: str
    language: str
    sloc: int
    functions: list
    findings: list[Finding]
    routes: list
    unit: object
    registrations: list = field(default_factory=list)


def analyze_source(file: str, source: bytes, config: Config, rules=None) -> FileResult | None:
    spec = spec_for(file)
    if spec is None or len(source) > config.max_bytes:
        return None
    tree = parser(spec.name).parse(source)
    root = tree.root_node
    lines = source.decode("utf-8", "replace").splitlines()
    metrics = [measure_function(fn, spec) for fn in functions(root, spec)]
    rules = rules if rules is not None else load_rules(config.rules, config.builtin_rules)
    is_test = bool(TEST_FILE.search(file))
    routes = [] if is_test else extract_routes(root, spec.name, file, config.route_defaults)
    findings = run_rules(root, spec.name, file, rules, lines) + route_findings(routes)
    findings += complexity_findings(file, metrics, config.thresholds)
    registrations: list = []
    if not is_test and spec.name == "go":
        registrations = go_registrations(root)
    elif not is_test and spec.name == "python":
        registrations = python_includes(root, file)
    return FileResult(file, spec.name, sloc(root), metrics, findings, routes, unit_info(root, spec.name, file), registrations)


def _go_module(root: Path, ref: str | None) -> str | None:
    data = read(root, "go.mod", ref)
    match = re.search(rb"^module\s+(\S+)", data or b"", re.M)
    return match.group(1).decode() if match else None


def analyze_project(root: Path, config: Config | None = None, ref: str | None = None) -> dict:
    started = time.perf_counter()
    root = root.resolve()
    config = config or Config.load(root)
    rules = load_rules(config.rules, config.builtin_rules)
    results: list[FileResult] = []
    for name in list_files(root, config, ref):
        source = read(root, name, ref)
        if source is not None:
            result = analyze_source(name, source, config, rules)
            if result is not None:
                results.append(result)
    graph = build_graph({r.file: (r.language, r.unit) for r in results},
                        Resolver([r.file for r in results], config.aliases, _go_module(root, ref)))
    fns = [m for r in results if not TEST_FILE.search(r.file) for m in r.functions]
    cyc = sorted(m.cyclomatic for m in fns)
    go_regs = [reg for r in results if r.language == "go" for reg in r.registrations]
    py_regs = [reg for r in results if r.language == "python" for reg in r.registrations]
    for r in results:
        if r.language == "go" and go_regs:
            r.routes = link_go_routes(r.routes, go_regs, config.route_defaults.get("go", config.route_defaults.get("*", "public")))
        elif r.language == "python" and py_regs:
            r.routes = link_python_routes(r.routes, py_regs, config.route_defaults.get("fastapi", config.route_defaults.get("*", "public")))
        if (r.language == "go" and go_regs) or (r.language == "python" and py_regs):
            r.findings = [f for f in r.findings if not f.rule.startswith("api/")] + route_findings(r.routes)
    findings = sorted((f for r in results for f in r.findings), key=lambda f: (-SEVERITY.get(f.severity, 0), f.file, f.line))
    routes = [rt for r in results for rt in r.routes]
    languages: dict[str, int] = {}
    for r in results:
        languages[r.language] = languages.get(r.language, 0) + 1
    by_rule: dict[str, int] = {}
    by_sev: dict[str, int] = {}
    for f in findings:
        by_rule[f.rule] = by_rule.get(f.rule, 0) + 1
        by_sev[f.severity] = by_sev.get(f.severity, 0) + 1
    return {
        "root": str(root), "ref": ref,
        "summary": {
            "files": len(results), "languages": languages, "sloc": sum(r.sloc for r in results),
            "functions": len(fns), "mean_cyclomatic": round(statistics.fmean(cyc), 2) if cyc else 0,
            "p90_cyclomatic": cyc[int(0.9 * (len(cyc) - 1))] if cyc else 0,
            "routes": len(routes), "public_routes": sum(1 for r in routes if r.auth == "public"),
            "cycles": len(graph["cycles"]), "by_severity": by_sev, "by_rule": by_rule,
            "seconds": round(time.perf_counter() - started, 2),
        },
        "findings": [f.as_dict() for f in findings],
        "routes": [r.as_dict() for r in routes],
        "functions": [{"file": r.file, **m.as_dict()} for r in results for m in r.functions],
        "graph": graph,
    }


def changed_files(root: Path, base: str, config: Config | None = None) -> tuple[str, list[str]]:
    merge_base = git(root, "merge-base", base, "HEAD").strip()
    committed = git(root, "diff", "--name-only", merge_base).splitlines()
    untracked = git(root, "ls-files", "--others", "--exclude-standard").splitlines()
    config = config or Config()
    keep = {f for f in committed + untracked if spec_for(f) and not SKIP.search(f)
            and (not config.include or re.search(config.include, f)) and not (config.exclude and re.search(config.exclude, f))}
    return merge_base, sorted(keep)


def _route_view(route: dict) -> dict:
    return {k: route[k] for k in ("auth", "guards", "roles", "markers")}


def diff_project(root: Path, base: str, config: Config | None = None) -> dict:
    root = root.resolve()
    config = config or Config.load(root)
    rules = load_rules(config.rules, config.builtin_rules)
    merge_base, files = changed_files(root, base, config)
    before: dict[str, FileResult] = {}
    after: dict[str, FileResult] = {}
    for name in files:
        for side, ref in ((before, merge_base), (after, None)):
            source = read(root, name, ref)
            if source is not None:
                result = analyze_source(name, source, config, rules)
                if result is not None:
                    side[name] = result
    old_f = {f.key: f for r in before.values() for f in r.findings}
    new_f = {f.key: f for r in after.values() for f in r.findings}
    old_r = {rt.key: rt.as_dict() for r in before.values() for rt in r.routes}
    new_r = {rt.key: rt.as_dict() for r in after.values() for rt in r.routes}
    route_changes = []
    for key in sorted(set(old_r) | set(new_r)):
        a, b = old_r.get(key), new_r.get(key)
        if a is None:
            route_changes.append({"route": key, "change": "added", "after": _route_view(b), "file": b["file"], "line": b["line"]})
        elif b is None:
            route_changes.append({"route": key, "change": "removed", "before": _route_view(a), "file": a["file"], "line": a["line"]})
        elif _route_view(a) != _route_view(b):
            route_changes.append({"route": key, "change": "changed", "before": _route_view(a), "after": _route_view(b), "file": b["file"], "line": b["line"]})
    rank = {"public": 0, "unknown": 1, "authenticated": 2, "role": 3}
    attention = []
    for change in route_changes:
        after_view = change.get("after")
        mutating = change["route"].split(" ")[0] in ("POST", "PUT", "PATCH", "DELETE")
        if after_view is None or not mutating:
            continue
        before_view = change.get("before")
        weaker = before_view is not None and rank.get(after_view["auth"], 1) < rank.get(before_view["auth"], 1)
        widened = before_view is not None and (before_view["guards"] != after_view["guards"] or before_view["roles"] != after_view["roles"])
        open_new = before_view is None and after_view["auth"] == "public"
        if weaker or widened or open_new:
            reason = "authentication weakened" if weaker else "access rules changed" if widened else "new public mutating route"
            attention.append({**change, "reason": reason, "severity": "high" if weaker or open_new else "medium"})
    func_changes = []
    for name in files:
        if TEST_FILE.search(name):
            continue
        a = {m.name: m for m in (before[name].functions if name in before else [])}
        b = {m.name: m for m in (after[name].functions if name in after else [])}
        for fn in sorted(set(a) | set(b)):
            x, y = a.get(fn), b.get(fn)
            if y is not None and (x is None or (x.cyclomatic, x.cognitive) != (y.cyclomatic, y.cognitive)):
                if x is None and y.cyclomatic == 1 and fn.startswith("<"):
                    continue
                func_changes.append({"file": name, "function": fn, "line": y.line,
                                     "before": None if x is None else {"cyclomatic": x.cyclomatic, "cognitive": x.cognitive},
                                     "after": {"cyclomatic": y.cyclomatic, "cognitive": y.cognitive}})
    return {
        "base": base, "merge_base": merge_base, "files": files,
        "new_findings": [new_f[k].as_dict() for k in new_f if k not in old_f],
        "fixed_findings": [old_f[k].as_dict() for k in old_f if k not in new_f],
        "routes": route_changes, "attention": attention, "functions": func_changes,
    }
