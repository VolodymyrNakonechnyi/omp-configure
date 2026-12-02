"""Duplication agent: share of lines that belong to a block repeated elsewhere in the project."""
from __future__ import annotations

import hashlib
from collections import defaultdict

from ..languages import language_of
from ..model import Blackboard, Finding
from .base import Agent


SKIP = {
    "python": (("#",), {'"""', "'''", ")", "]", "}", "else:", "try:", "pass"}),
    "typescript": (("//", "*", "/*"), {")", "]", "}", "});", "})", "};", "{", "} else {", "*/"}),
}


def normalized_lines(text: str, language: str = "python") -> list[tuple[int, str]]:
    prefixes, trivial = SKIP[language]
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith(prefixes) or stripped in trivial:
            continue
        out.append((number, " ".join(stripped.split())))
    return out


class DuplicationAgent(Agent):
    name = "duplication"

    def run(self, board: Blackboard) -> str:
        cfg = self.config["duplication"]
        window = cfg["window"]
        seen: dict[str, list[tuple[str, int]]] = defaultdict(list)
        lines_by_file: dict[str, list[tuple[int, str]]] = {}
        for path in board.files:
            lines = normalized_lines((board.workdir / path).read_text(encoding="utf-8", errors="replace"), language_of(path) or "python")
            lines_by_file[path] = lines
            for i in range(len(lines) - window + 1):
                chunk = "\n".join(text for _, text in lines[i:i + window])
                if len(chunk) < cfg["min_chars"]:
                    continue
                seen[hashlib.sha1(chunk.encode()).hexdigest()].append((path, i))
        duplicated: dict[str, set[int]] = defaultdict(set)
        for places in seen.values():
            if len(places) < 2:
                continue
            for path, i in places:
                duplicated[path].update(range(i, i + window))
        total = 0
        for path, lines in lines_by_file.items():
            n = len(duplicated.get(path, ()))
            total += n
            board.set_metric(path, "dup_lines", n)
            board.set_metric(path, "dup_ratio", n / len(lines) if lines else 0.0)
            if lines and n / len(lines) > 0.25:
                board.add_finding(path, Finding(self.name, "duplication", "low", f"{n} рядків повторюються в інших місцях проєкту"))
        counted = sum(len(v) for v in lines_by_file.values())
        board.repo_metrics["dup_ratio"] = total / counted if counted else 0.0
        return f"{board.repo_metrics['dup_ratio']:.1%} duplicated lines"
