"""Test agent: whether a source module is referenced by the test suite, and the test-to-code ratio."""
from __future__ import annotations

import re
from pathlib import PurePosixPath

from ..languages import TS_TEST, language_of
from ..model import Blackboard, Finding
from .base import Agent

TS_IMPORT = re.compile(r"""(?:from\s+|require\(\s*|import\(\s*)['"](\.{1,2}/[^'"]+)['"]""")


def module_names(path: str) -> set[str]:
    """Names under which tests may refer to a module: 'pkg/sub/mod.py' -> {'mod', 'sub.mod', 'pkg.sub.mod'}."""
    parts = list(PurePosixPath(path).with_suffix("").parts)
    if parts and parts[0] == "src":
        parts = parts[1:]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return {".".join(parts[i:]) for i in range(len(parts))} if parts else set()


def resolve_ts_imports(test_path: str, text: str) -> set[str]:
    """Relative imports of a TypeScript test resolved to repository paths without extension."""
    base = PurePosixPath(test_path).parent
    out = set()
    for spec in TS_IMPORT.findall(text):
        parts: list[str] = []
        for part in (base / spec).parts:
            if part == "..":
                if parts:
                    parts.pop()
            elif part != ".":
                parts.append(part)
        target = "/".join(parts)
        out.add(target.rsplit(".", 1)[0] if PurePosixPath(target).suffix in (".js", ".ts", ".tsx", ".jsx") else target)
    return out


class TestAgent(Agent):
    __test__ = False
    name = "testing"

    def run(self, board: Blackboard) -> str:
        texts = []
        test_stems = set()
        test_sloc = 0
        ts_targets: set[str] = set()
        for path in board.test_files:
            text = (board.workdir / path).read_text(encoding="utf-8", errors="replace")
            test_sloc += sum(1 for line in text.splitlines() if line.strip() and not line.strip().startswith(("#", "//")))
            if language_of(path) == "typescript":
                ts_targets |= resolve_ts_imports(path, text)
                test_stems.add(TS_TEST.sub("", PurePosixPath(path).name))
                continue
            texts.append(text)
            stem = PurePosixPath(path).stem
            test_stems.add(stem.removeprefix("test_").removesuffix("_test"))
        corpus = "\n".join(texts)
        imported = set(re.findall(r"^\s*(?:from|import)\s+([\w.]+)", corpus, flags=re.M))
        imported |= {f"{a}.{b}" for a, b in re.findall(r"^\s*from\s+([\w.]+)\s+import\s+(\w+)", corpus, flags=re.M)}
        covered = 0
        for path, rec in board.files.items():
            if language_of(path) == "typescript":
                bare = path.rsplit(".", 1)[0]
                has_test = PurePosixPath(bare).name in test_stems or bare in ts_targets or bare.removesuffix("/index") in ts_targets
            else:
                has_test = PurePosixPath(path).stem in test_stems or bool(module_names(path) & imported)
            rec.metrics["has_test"] = float(has_test)
            rec.metrics["no_test"] = float(not has_test)
            covered += int(has_test)
            if not has_test and rec.metrics.get("functions", 0) > 0:
                rec.findings.append(Finding(self.name, "no-tests", "low", "модуль не згадується в жодному тесті"))
        source_sloc = board.repo_metrics.get("sloc", 0.0)
        board.repo_metrics["test_sloc"] = float(test_sloc)
        board.repo_metrics["test_ratio"] = test_sloc / source_sloc if source_sloc else 0.0
        board.repo_metrics["modules_with_tests"] = covered / len(board.files) if board.files else 0.0
        return f"{covered}/{len(board.files)} modules referenced by tests"
