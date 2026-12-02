"""Complexity agent: size, cyclomatic complexity, maintainability index, nesting and long functions."""
from __future__ import annotations

import ast
import re

from radon.complexity import cc_visit
from radon.metrics import mi_visit
from radon.raw import analyze

from ..languages import comment_lines, halstead_volume, language_of
from ..model import Blackboard, Finding
from .base import Agent

BLOCK_COMMENT = re.compile(r"/\*[\s\S]*?\*/|//[^\n]*")


def max_nesting(tree: ast.AST) -> int:
    """Deepest nesting of control-flow blocks inside any function or module body."""
    blocks = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith, ast.Try, ast.Match)

    def depth(node: ast.AST, level: int) -> int:
        best = level
        for child in ast.iter_child_nodes(node):
            best = max(best, depth(child, level + 1 if isinstance(child, blocks) else level))
        return best

    return depth(tree, 0)


class ComplexityAgent(Agent):
    name = "complexity"

    def run(self, board: Blackboard) -> str:
        cfg = self.config["complexity"]
        parsed = 0
        for path, rec in board.files.items():
            text = (board.workdir / path).read_text(encoding="utf-8", errors="replace")
            if language_of(path) == "typescript":
                parsed += self._typescript(path, text, rec, cfg)
                continue
            try:
                raw = analyze(text)
                blocks = cc_visit(text)
                mi = mi_visit(text, multi=True)
                tree = ast.parse(text)
            except (SyntaxError, ValueError, RecursionError):
                rec.metrics.update({"sloc": float(len(text.splitlines())), "parse_error": 1.0})
                rec.findings.append(Finding(self.name, "parse-error", "medium", "файл не вдалося розібрати"))
                continue
            parsed += 1
            functions = [b for b in blocks if b.letter in ("F", "M")]
            ccs = [b.complexity for b in functions] or [0]
            long_functions = [b for b in functions if b.endline - b.lineno + 1 > cfg["long_function_lines"]]
            many_params = 0
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    args = node.args
                    n = len(args.posonlyargs) + len(args.args) + len(args.kwonlyargs) - (1 if args.args and args.args[0].arg in ("self", "cls") else 0)
                    if n > cfg["max_params"]:
                        many_params += 1
                        rec.findings.append(Finding(self.name, "many-params", "low", f"{node.name}: {n} параметрів", node.lineno))
            rec.metrics.update(
                {
                    "sloc": float(raw.sloc),
                    "comments": float(raw.comments + raw.multi),
                    "functions": float(len(functions)),
                    "cc_max": float(max(ccs)),
                    "cc_mean": float(sum(ccs) / len(ccs)),
                    "cc_total": float(sum(b.complexity for b in blocks if b.letter in ("F", "M"))),
                    "complex_functions": float(sum(1 for c in ccs if c > cfg["function_cc_threshold"])),
                    "mi": float(mi),
                    "nesting": float(max_nesting(tree)),
                    "long_functions": float(len(long_functions)),
                    "many_params": float(many_params),
                }
            )
            for b in functions:
                if b.complexity > cfg["function_cc_threshold"]:
                    severity = "high" if b.complexity > 2 * cfg["function_cc_threshold"] else "medium"
                    rec.findings.append(Finding(self.name, "high-complexity", severity, f"{b.name}: цикломатична складність {b.complexity}", b.lineno))
            for b in long_functions:
                rec.findings.append(Finding(self.name, "long-function", "low", f"{b.name}: {b.endline - b.lineno + 1} рядків", b.lineno))
        sloc = sum(r.metrics.get("sloc", 0) for r in board.files.values())
        board.repo_metrics["sloc"] = sloc
        weighted_mi = sum(r.metrics.get("mi", 0) * r.metrics.get("sloc", 0) for r in board.files.values())
        board.repo_metrics["mi_weighted"] = weighted_mi / sloc if sloc else 0.0
        return f"{parsed} files parsed, {int(sloc)} SLOC"

    def _typescript(self, path: str, text: str, rec, cfg) -> int:
        """TypeScript and JavaScript through lizard; MI by the same formula as radon, with Halstead volume over tokens."""
        import lizard
        from radon.metrics import mi_compute

        result = lizard.FileAnalyzer(lizard.get_extensions(["nd"])).analyze_source_code(path, text)
        functions = result.function_list
        ccs = [f.cyclomatic_complexity for f in functions] or [0]
        sloc = float(result.nloc)
        comments = comment_lines(text, "typescript")
        total_cc = sum(f.cyclomatic_complexity for f in functions)
        volume = halstead_volume(BLOCK_COMMENT.sub(" ", text))
        lines = max(sloc + comments, 1.0)
        mi = mi_compute(volume, total_cc, max(sloc, 1.0), 100.0 * comments / lines) if sloc and volume else 100.0
        long_functions = [f for f in functions if f.end_line - f.start_line + 1 > cfg["long_function_lines"]]
        many = [f for f in functions if f.parameter_count > cfg["max_params"]]
        rec.metrics.update(
            {
                "sloc": sloc,
                "comments": float(comments),
                "functions": float(len(functions)),
                "cc_max": float(max(ccs)),
                "cc_mean": float(sum(ccs) / len(ccs)),
                "cc_total": float(total_cc),
                "complex_functions": float(sum(1 for c in ccs if c > cfg["function_cc_threshold"])),
                "mi": float(max(0.0, min(100.0, mi))),
                "nesting": float(max([getattr(f, "max_nesting_depth", 0) for f in functions] or [0])),
                "long_functions": float(len(long_functions)),
                "many_params": float(len(many)),
            }
        )
        for f in functions:
            if f.cyclomatic_complexity > cfg["function_cc_threshold"]:
                severity = "high" if f.cyclomatic_complexity > 2 * cfg["function_cc_threshold"] else "medium"
                rec.findings.append(Finding(self.name, "high-complexity", severity, f"{f.name}: цикломатична складність {f.cyclomatic_complexity}", f.start_line))
        for f in long_functions:
            rec.findings.append(Finding(self.name, "long-function", "low", f"{f.name}: {f.end_line - f.start_line + 1} рядків", f.start_line))
        for f in many:
            rec.findings.append(Finding(self.name, "many-params", "low", f"{f.name}: {f.parameter_count} параметрів", f.start_line))
        return 1
