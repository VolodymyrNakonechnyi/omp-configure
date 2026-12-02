"""Security agent: potential vulnerabilities found by bandit, weighted by severity and confidence."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from ..languages import language_of
from ..model import Blackboard, Finding
from .base import Agent

SEVERITY = {"LOW": "low", "MEDIUM": "medium", "HIGH": "high"}

TS_RULES = [
    ("TS001", "HIGH", "HIGH", r"\beval\s*\(|\bnew\s+Function\s*\(", "виконання довільного коду (eval / new Function), CWE-95"),
    ("TS002", "HIGH", "MEDIUM", r"\b(exec|execSync|spawn)\s*\([^)]*(`[^`]*\$\{|\+\s*\w)", "запуск команди оболонки з підставленими даними, CWE-78"),
    ("TS003", "MEDIUM", "MEDIUM", r"dangerouslySetInnerHTML|\.innerHTML\s*=|\.outerHTML\s*=", "вставлення HTML без екранування (XSS), CWE-79"),
    ("TS004", "HIGH", "HIGH", r"rejectUnauthorized\s*:\s*false|NODE_TLS_REJECT_UNAUTHORIZED", "вимкнена перевірка TLS-сертифіката, CWE-295"),
    ("TS005", "MEDIUM", "MEDIUM", r"(?i)\b(password|passwd|secret|api[_-]?key|access[_-]?key|private[_-]?key|token)\w*\s*[:=]\s*['\"][^'\"\s]{8,}['\"]", "жорстко закодований секрет, CWE-798"),
    ("TS006", "LOW", "MEDIUM", r"\bMath\.random\s*\(", "некриптографічний генератор випадкових чисел, CWE-338"),
    ("TS007", "MEDIUM", "MEDIUM", r"\bsql\.raw\s*\(|\.(query|execute|unsafe)\s*\(\s*`[^`]*\$\{", "SQL-запит, зібраний з рядків (ін’єкція), CWE-89"),
    ("TS008", "LOW", "MEDIUM", r"origin\s*:\s*(['\"]\*['\"]|true)\b", "CORS дозволяє будь-яке джерело, CWE-942"),
    ("TS009", "HIGH", "HIGH", r"ignoreExpiration\s*:\s*true|algorithms\s*:\s*\[\s*['\"]none['\"]", "небезпечна перевірка JWT, CWE-347"),
    ("TS010", "MEDIUM", "HIGH", r"createHash\s*\(\s*['\"](md5|sha1)['\"]", "слабкий алгоритм хешування, CWE-328"),
]
COMPILED = [(code, sev, conf, re.compile(pattern), text) for code, sev, conf, pattern, text in TS_RULES]


def scan_typescript(text: str) -> list[tuple[str, str, str, str, int]]:
    """Pattern rules for TypeScript/JavaScript; whole-line comments are skipped."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith(("//", "*", "/*")):
            continue
        for code, sev, conf, pattern, message in COMPILED:
            if pattern.search(line):
                found.append((code, sev, conf, message, number))
    return found


def bandit_binary() -> str:
    candidate = Path(sys.executable).with_name("bandit")
    return str(candidate) if candidate.exists() else (shutil.which("bandit") or "bandit")


class SecurityAgent(Agent):
    name = "security"

    def run(self, board: Blackboard) -> str:
        cfg = self.config["security"]
        paths = list(board.files)
        score = dict.fromkeys(paths, 0.0)
        high = dict.fromkeys(paths, 0)
        issues = 0
        for path in paths:
            if language_of(path) != "typescript":
                continue
            for code, sev, conf, message, line in scan_typescript((board.workdir / path).read_text(encoding="utf-8", errors="replace")):
                score[path] += cfg["severity_weights"][sev] * cfg["confidence_weights"][conf]
                high[path] += int(sev == "HIGH")
                issues += 1
                board.add_finding(path, Finding(self.name, code, SEVERITY[sev], message, line))
        python = [p for p in paths if language_of(p) == "python"]
        for start in range(0, len(python), 300):
            batch = python[start:start + 300]
            out = subprocess.run([bandit_binary(), "-q", "-f", "json", *batch], cwd=board.workdir, capture_output=True, text=True, encoding="utf-8", errors="replace")
            try:
                results = json.loads(out.stdout or "{}").get("results", [])
            except json.JSONDecodeError:
                results = []
            for item in results:
                path = Path(item["filename"]).as_posix().removeprefix("./")
                if path not in score:
                    continue
                sev, conf = item.get("issue_severity", "LOW"), item.get("issue_confidence", "LOW")
                score[path] += cfg["severity_weights"].get(sev, 1) * cfg["confidence_weights"].get(conf, 0.5)
                high[path] += int(sev == "HIGH")
                issues += 1
                board.add_finding(path, Finding(self.name, item.get("test_id", "B?"), SEVERITY.get(sev, "low"), item.get("issue_text", ""), item.get("line_number")))
        for path in paths:
            board.set_metric(path, "security_score", score[path])
            board.set_metric(path, "security_high", high[path])
        board.repo_metrics["security_issues"] = issues
        board.repo_metrics["security_high"] = sum(high.values())
        return f"{issues} potential issues"
