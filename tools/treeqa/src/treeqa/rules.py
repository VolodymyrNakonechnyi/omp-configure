"""Rules: tree-sitter queries from YAML with capture filters, plus route and complexity rules."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml
from tree_sitter import Node, Query, QueryCursor

from .languages import SPECS, LangSpec, language
from .metrics import FunctionMetrics, function_name, is_comment, text
from .routes import PUBLIC_MARKERS, Route

BUILTIN = Path(__file__).with_name("rules")
SEVERITY = {"high": 3, "medium": 2, "low": 1}
TEST_FILE = re.compile(r"(^|/)(tests?|__tests__|spec)/|[._-](test|spec)\.[a-z]+$|_test\.go$|Tests?\.(cs|java)$|(^|/)test_[^/]+\.py$")
AUTH_ROUTE = re.compile(r"login|logout|regist|sign|token|refresh|password|reset|verif|confirm|webhook|callback|health|oauth|magic|otp|mfa|session", re.I)


@dataclass
class Finding:
    rule: str
    severity: str
    file: str
    line: int
    message: str
    scope: str = ""
    cwe: str = ""
    fix: str = ""
    snippet: str = ""

    @property
    def key(self) -> str:
        return f"{self.file}|{self.rule}|{self.scope}|{re.sub(r'[0-9]+', '#', self.message)}"

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class QueryRule:
    id: str
    severity: str
    message: str
    queries: dict[str, str]
    cwe: str = ""
    fix: str = ""
    files: str | None = None
    where: dict = field(default_factory=dict)
    tests: bool = False
    source: str = "builtin"


def load_rules(extra: list[str | Path] | None = None, builtin: bool = True) -> list[QueryRule]:
    paths: list[Path] = sorted(BUILTIN.glob("*.yml")) if builtin else []
    for item in extra or []:
        p = Path(item)
        paths += sorted(p.glob("*.yml")) + sorted(p.glob("*.yaml")) if p.is_dir() else [p]
    rules = []
    for path in paths:
        for raw in yaml.safe_load(path.read_text(encoding="utf-8")) or []:
            rules.append(QueryRule(
                id=raw["id"], severity=raw.get("severity", "medium"), message=raw.get("message", raw["id"]),
                queries=raw.get("queries", {}), cwe=raw.get("cwe", ""), fix=raw.get("fix", ""),
                files=raw.get("files"), where=raw.get("where", {}) or {}, tests=bool(raw.get("tests", False)),
                source="builtin" if path.parent == BUILTIN else str(path)))
    return rules


@lru_cache(maxsize=None)
def compile_query(lang: str, source: str) -> Query:
    return Query(language(lang), source)


def _matches_filters(captures: dict[str, list[Node]], where: dict) -> bool:
    for cap, pattern in (where.get("text") or {}).items():
        nodes = captures.get(cap)
        if nodes and not all(re.search(pattern, text(n)) for n in nodes):
            return False
    for cap, pattern in (where.get("not_text") or {}).items():
        if any(re.search(pattern, text(n)) for n in captures.get(cap, [])):
            return False
    for cap in where.get("empty") or []:
        for node in captures.get(cap, []):
            if any(not is_comment(c) and c.type != "pass_statement" for c in node.named_children):
                return False
    return True


def enclosing_function(node: Node, spec: LangSpec) -> str:
    current = node.parent
    while current is not None:
        if current.is_named and current.type in spec.functions:
            return function_name(current, spec)
        current = current.parent
    return "<module>"


def _format(message: str, captures: dict[str, list[Node]]) -> str:
    def sub(m: re.Match) -> str:
        nodes = captures.get(m.group(1))
        return text(nodes[0]).split("\n")[0][:60] if nodes else m.group(0)
    return re.sub(r"\{(\w+)\}", sub, message)


def snippet(node: Node, lines: list[str]) -> str:
    row = node.start_point.row
    return lines[row].strip()[:160] if row < len(lines) else ""


def run_query(root: Node, lang: str, source: str) -> list[tuple[int, dict[str, list[Node]]]]:
    return QueryCursor(compile_query(lang, source)).matches(root)


def run_rules(root: Node, lang: str, file: str, rules: list[QueryRule], lines: list[str]) -> list[Finding]:
    spec = SPECS[lang]
    found: dict[tuple, Finding] = {}
    is_test = bool(TEST_FILE.search(file))
    for rule in rules:
        if is_test and not rule.tests:
            continue
        source = rule.queries.get(lang)
        if not source or (rule.files and not re.search(rule.files, file)):
            continue
        for _, captures in run_query(root, lang, source):
            if not _matches_filters(captures, rule.where):
                continue
            report = (captures.get("report") or [max((n for ns in captures.values() for n in ns), key=lambda n: n.end_byte - n.start_byte)])[0]
            finding = Finding(rule.id, rule.severity, file, report.start_point.row + 1, _format(rule.message, captures),
                              enclosing_function(report, spec), rule.cwe, rule.fix, snippet(report, lines))
            found.setdefault((rule.id, finding.line, finding.message), finding)
    return list(found.values())


def route_findings(routes: list[Route]) -> list[Finding]:
    found = []
    for r in routes:
        has_access_control = bool(r.guards or r.roles)
        if has_access_control and any(m in PUBLIC_MARKERS for m in r.markers):
            found.append(Finding("api/guarded-route-is-public", "high", r.file, r.line,
                                 f"{r.key} ({r.handler}) has {', '.join(r.guards + r.roles)} but is marked public",
                                 r.handler, "CWE-306", "remove the public marker or the guard; decide who may call it"))
        elif r.mutating and r.auth == "public" and not AUTH_ROUTE.search(r.path + r.handler):
            found.append(Finding("api/mutation-without-auth", "medium", r.file, r.line,
                                 f"{r.key} ({r.handler}) changes state without authentication",
                                 r.handler, "CWE-306", "require an authenticated user or document why it is public"))
    return found


@dataclass
class Thresholds:
    cyclomatic: int = 10
    cognitive: int = 15
    lines: int = 60
    params: int = 5


def complexity_findings(file: str, metrics: list[FunctionMetrics], limits: Thresholds) -> list[Finding]:
    if TEST_FILE.search(file):
        return []
    found = []
    for m in metrics:
        over = []
        if m.cyclomatic > limits.cyclomatic:
            over.append(f"V(G) {m.cyclomatic} > {limits.cyclomatic}")
        if m.cognitive > limits.cognitive:
            over.append(f"cognitive {m.cognitive} > {limits.cognitive}")
        if m.lines > limits.lines:
            over.append(f"{m.lines} lines > {limits.lines}")
        if m.params > limits.params:
            over.append(f"{m.params} params > {limits.params}")
        if over:
            found.append(Finding("complexity/function", "low", file, m.line, f"{m.name}: {', '.join(over)}", m.name,
                                 fix="split the function or flatten its branches"))
    return found
