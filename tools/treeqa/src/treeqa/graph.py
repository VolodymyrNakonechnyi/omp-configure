"""Module graph: imports resolved to project units (file, Go package directory, Java/C# namespace)."""
from __future__ import annotations

import posixpath
from collections import defaultdict
from dataclasses import dataclass

from tree_sitter import Node

from .metrics import text, walk
from .routes import unquote

JS_EXT = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts")


@dataclass
class UnitInfo:
    unit: str
    imports: list[str]


def _js_imports(root: Node) -> list[str]:
    found = []
    for node in walk(root):
        if node.type in ("import_statement", "export_statement"):
            if any(c.type == "type" or text(c) == "type" for c in node.children[:2]):
                continue
            source = node.child_by_field_name("source")
            if source is not None:
                found.append(unquote(text(source)))
    return found


def _py_imports(root: Node) -> list[str]:
    found = []
    for node in walk(root):
        if node.type == "import_statement":
            found += [text(n.child_by_field_name("name") or n) for n in node.named_children]
        elif node.type == "import_from_statement":
            module = node.child_by_field_name("module_name")
            base = text(module)
            names = [text(n.child_by_field_name("name") or n) for n in node.children_by_field_name("name")]
            found += [f"{base}.{n}" if not base.endswith(".") else base + n for n in names] + [base]
    return found


def _go_imports(root: Node) -> list[str]:
    return [unquote(text(n.child_by_field_name("path"))) for n in walk(root) if n.type == "import_spec"]


def _namespace(root: Node, kinds: tuple[str, ...]) -> str:
    for node in walk(root):
        if node.type in kinds:
            name = node.child_by_field_name("name") or next((c for c in node.named_children if c.type in ("scoped_identifier", "qualified_name", "identifier")), None)
            return text(name)
    return "<default>"


def unit_info(root: Node, lang: str, file: str) -> UnitInfo:
    if lang in ("typescript", "tsx", "javascript"):
        return UnitInfo(file, _js_imports(root))
    if lang == "python":
        return UnitInfo(file, _py_imports(root))
    if lang == "go":
        return UnitInfo(posixpath.dirname(file) or ".", _go_imports(root))
    if lang == "java":
        imports = [text(n.named_children[0]) for n in walk(root) if n.type == "import_declaration" and n.named_children]
        return UnitInfo(_namespace(root, ("package_declaration",)), [i.rsplit(".", 1)[0] for i in imports] + imports)
    if lang == "csharp":
        usings = [text(n.child_by_field_name("name") or n.named_children[-1]) for n in walk(root) if n.type == "using_directive" and n.named_children]
        return UnitInfo(_namespace(root, ("namespace_declaration", "file_scoped_namespace_declaration")), usings)
    return UnitInfo(file, [])


class Resolver:
    def __init__(self, files: list[str], aliases: dict[str, str] | None = None, go_module: str | None = None):
        self.files = set(files)
        self.aliases = aliases or {}
        self.go_module = go_module
        self.py_modules: dict[str, str] = {}
        for f in files:
            if f.endswith(".py"):
                mod = f[:-3].replace("/", ".").removesuffix(".__init__")
                parts = mod.split(".")
                for i in range(len(parts)):
                    self.py_modules.setdefault(".".join(parts[i:]), f)

    def js(self, source: str, importer: str) -> str | None:
        for prefix, target in self.aliases.items():
            if source == prefix or source.startswith(prefix.rstrip("*")):
                source = target.rstrip("*") + source[len(prefix.rstrip("*")):] if prefix.endswith("*") else target
                break
        else:
            if not source.startswith("."):
                return None
            source = posixpath.normpath(posixpath.join(posixpath.dirname(importer), source))
        stem = source[:-3] if source.endswith((".js", ".ts")) and source not in self.files else source
        for candidate in [source, *(stem + e for e in JS_EXT), *(stem + "/index" + e for e in JS_EXT)]:
            if candidate in self.files:
                return candidate
        return None

    def py(self, name: str, importer: str) -> str | None:
        if name.startswith("."):
            level = len(name) - len(name.lstrip("."))
            base = posixpath.dirname(importer)
            for _ in range(level - 1):
                base = posixpath.dirname(base)
            name = (base.replace("/", ".") + "." + name.lstrip(".")).strip(".")
        return self.py_modules.get(name)


def build_graph(infos: dict[str, tuple[str, UnitInfo]], resolver: Resolver) -> dict:
    units = {info.unit for _, info in infos.values()}
    edges: dict[str, set[str]] = defaultdict(set)
    for file, (lang, info) in infos.items():
        for imp in info.imports:
            target = None
            if lang in ("typescript", "tsx", "javascript"):
                target = resolver.js(imp, file)
            elif lang == "python":
                target = resolver.py(imp, file)
            elif lang == "go" and resolver.go_module and imp.startswith(resolver.go_module):
                target = imp[len(resolver.go_module):].strip("/") or "."
            elif lang in ("java", "csharp"):
                target = imp
            if target and target in units and target != info.unit:
                edges[info.unit].add(target)
    fan_in: dict[str, int] = defaultdict(int)
    for src, targets in edges.items():
        for t in targets:
            fan_in[t] += 1
    nodes = {}
    for unit in sorted(units):
        ce, ca = len(edges.get(unit, ())), fan_in.get(unit, 0)
        nodes[unit] = {"fan_in": ca, "fan_out": ce, "instability": round(ce / (ca + ce), 3) if ca + ce else 0.0}
    return {"nodes": nodes, "edges": sum(len(t) for t in edges.values()), "cycles": tarjan(units, edges)}


def tarjan(units: set[str], edges: dict[str, set[str]]) -> list[list[str]]:
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    cycles: list[list[str]] = []
    counter = 0
    for start in sorted(units):
        if start in index:
            continue
        work = [(start, iter(sorted(edges.get(start, ()))))]
        index[start] = low[start] = counter
        counter += 1
        stack.append(start)
        on_stack.add(start)
        while work:
            node, children = work[-1]
            child = next(children, None)
            if child is not None:
                if child not in index:
                    index[child] = low[child] = counter
                    counter += 1
                    stack.append(child)
                    on_stack.add(child)
                    work.append((child, iter(sorted(edges.get(child, ())))))
                elif child in on_stack:
                    low[node] = min(low[node], index[child])
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[node])
            if low[node] == index[node]:
                component = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    component.append(member)
                    if member == node:
                        break
                if len(component) > 1:
                    cycles.append(sorted(component))
    return cycles
