"""Source languages supported by the agents and helpers shared by them."""
from __future__ import annotations

import re
from pathlib import PurePosixPath

EXTENSIONS = {
    "python": (".py",),
    "typescript": (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs"),
}
TS_TEST = re.compile(r"\.(spec|test|e2e-spec)\.[cm]?[jt]sx?$")


def language_of(path: str) -> str | None:
    if path.endswith(".d.ts"):
        return None
    suffix = PurePosixPath(path).suffix
    for language, extensions in EXTENSIONS.items():
        if suffix in extensions:
            return language
    return None


def source_extensions(languages) -> tuple[str, ...]:
    return tuple(ext for language in languages for ext in EXTENSIONS[language])


def comment_lines(text: str, language: str) -> int:
    """Number of lines that are comments (whole-line # / // or inside /* */ blocks)."""
    if language == "python":
        return sum(1 for line in text.splitlines() if line.strip().startswith("#"))
    count, block = 0, False
    for line in text.splitlines():
        s = line.strip()
        if block:
            count += 1
            block = "*/" not in s
        elif s.startswith("//"):
            count += 1
        elif s.startswith("/*"):
            count += 1
            block = "*/" not in s
    return count


TOKEN = re.compile(r"[A-Za-z_$][\w$]*|\d+(?:\.\d+)?|`[^`]*`|'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"|===|!==|=>|\?\?|\?\.|&&|\|\||[-+*/%=<>!&|^~?:;,.(){}\[\]]")


def halstead_volume(text: str) -> float:
    """Halstead volume N · log2(n) over all lexical tokens (operators and operands together)."""
    import math

    tokens = TOKEN.findall(text)
    n = len(set(tokens))
    return len(tokens) * math.log2(n) if n > 1 else 0.0
