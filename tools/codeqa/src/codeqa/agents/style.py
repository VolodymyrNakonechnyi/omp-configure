"""Style agent: linter violations (ruff) per file and per 100 lines of code."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from ..languages import language_of
from ..model import Blackboard, Finding
from .base import Agent

SEVERE_PREFIXES = ("F", "B", "E9")
SEVERE_OXLINT = ("no-debugger", "no-dupe-keys", "no-unreachable", "no-unsafe-finally", "no-self-assign", "no-const-assign",
                 "no-func-assign", "no-import-assign", "no-cond-assign", "no-unsafe-optional-chaining", "use-isnan", "valid-typeof")


def ruff_binary() -> str:
    candidate = Path(sys.executable).with_name("ruff")
    return str(candidate) if candidate.exists() else (shutil.which("ruff") or "ruff")


class StyleAgent(Agent):
    name = "style"

    def run(self, board: Blackboard) -> str:
        cfg = self.config["style"]
        paths = list(board.files)
        counts = dict.fromkeys(paths, 0)
        severe = dict.fromkeys(paths, 0)
        python = [p for p in paths if language_of(p) == "python"]
        typescript = [p for p in paths if language_of(p) == "typescript"]
        if typescript:
            self._oxlint(board, typescript, counts, severe, cfg)
        for start in range(0, len(python), 400):
            batch = python[start:start + 400]
            cmd = [ruff_binary(), "check", "--isolated", "--no-cache", "--exit-zero", "--output-format", "json",
                   "--select", ",".join(cfg["select"]), "--ignore", ",".join(cfg["ignore"]), "--line-length", str(cfg["line_length"]), *batch]
            out = subprocess.run(cmd, cwd=board.workdir, capture_output=True, text=True, encoding="utf-8", errors="replace")
            for item in json.loads(out.stdout or "[]"):
                path = Path(item["filename"]).resolve().relative_to(board.workdir.resolve()).as_posix()
                if path not in counts:
                    continue
                code = item.get("code") or "?"
                counts[path] += 1
                is_severe = code.startswith(SEVERE_PREFIXES)
                severe[path] += int(is_severe)
                board.add_finding(path, Finding(self.name, code, "medium" if is_severe else "info", item.get("message", ""), (item.get("location") or {}).get("row")))
        total = 0
        for path in paths:
            sloc = max(board.files[path].metrics.get("sloc", 0.0), 1.0)
            board.set_metric(path, "style_violations", counts[path])
            board.set_metric(path, "style_severe", severe[path])
            board.set_metric(path, "style_density", 100.0 * counts[path] / sloc)
            total += counts[path]
        board.repo_metrics["style_violations"] = total
        return f"{total} violations"

    def _oxlint(self, board: Blackboard, paths: list[str], counts: dict, severe: dict, cfg) -> None:
        """TypeScript/JavaScript through oxlint with its default correctness rules."""
        for start in range(0, len(paths), 400):
            batch = paths[start:start + 400]
            out = subprocess.run([*cfg["oxlint"], "--format", "json", *batch], cwd=board.workdir, capture_output=True, text=True, encoding="utf-8", errors="replace")
            try:
                diagnostics = json.loads(out.stdout or "{}").get("diagnostics", [])
            except json.JSONDecodeError:
                diagnostics = []
            for item in diagnostics:
                path = Path(item.get("filename", "")).as_posix().removeprefix("./")
                if path not in counts:
                    continue
                code = item.get("code") or "?"
                rule = code.split("(")[-1].rstrip(")")
                is_severe = item.get("severity") == "error" or rule in SEVERE_OXLINT
                counts[path] += 1
                severe[path] += int(is_severe)
                labels = item.get("labels") or [{}]
                line = (labels[0].get("span") or {}).get("line")
                board.add_finding(path, Finding(self.name, code, "medium" if is_severe else "info", item.get("message", ""), line))
