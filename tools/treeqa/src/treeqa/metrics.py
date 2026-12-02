"""Language-independent function and file metrics over a tree-sitter tree."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Iterator

from tree_sitter import Node

from .languages import LangSpec

NAME_HOLDERS = ("variable_declarator", "short_var_declaration", "assignment", "pair", "public_field_definition",
                "field_definition", "property_declaration", "keyed_element", "var_spec", "assignment_expression")


@dataclass
class FunctionMetrics:
    name: str
    line: int
    end_line: int
    lines: int
    params: int
    cyclomatic: int
    cognitive: int
    nesting: int

    def as_dict(self) -> dict:
        return asdict(self)


def text(node: Node | None) -> str:
    return "" if node is None or node.text is None else node.text.decode("utf-8", "replace")


def is_comment(node: Node) -> bool:
    return node.type.endswith("comment")


def walk(node: Node) -> Iterator[Node]:
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        stack.extend(reversed(current.children))


def operator(node: Node) -> str:
    op = node.child_by_field_name("operator")
    if op is not None:
        return text(op)
    for child in node.children:
        if not child.is_named:
            return child.type
    return ""


def _holder_name(node: Node) -> str | None:
    parent = node.parent
    while parent is not None and parent.type in ("parenthesized_expression", "as_expression", "expression_list",
                                                 "argument", "call_expression", "arguments", "argument_list"):
        if parent.type in ("arguments", "argument_list", "call_expression"):
            return None
        parent = parent.parent
    if parent is None or parent.type not in NAME_HOLDERS:
        return None
    for field in ("name", "left", "key"):
        target = parent.child_by_field_name(field)
        if target is not None:
            return text(target).split("\n")[0][:60]
    first = parent.named_children[0] if parent.named_children else None
    return text(first)[:60] if first is not None and first is not node else None


def _callback_name(node: Node) -> str | None:
    parent = node.parent
    if parent is not None and parent.type == "argument":
        parent = parent.parent
    if parent is None or parent.type not in ("arguments", "argument_list"):
        return None
    call = parent.parent
    if call is None:
        return None
    callee = call.child_by_field_name("function") or call.child_by_field_name("name") or (call.named_children[0] if call.named_children else None)
    label = text(callee).split("(")[0].split("\n")[0]
    return f"<{label[-40:]} callback>" if label else None


def function_name(node: Node, spec: LangSpec) -> str:
    name_node = node.child_by_field_name("name")
    name = text(name_node) if name_node is not None else (_holder_name(node) or _callback_name(node) or "<anonymous>")
    if node.type == "method_declaration" and spec.name == "go":
        receiver = node.child_by_field_name("receiver")
        types = [n for n in walk(receiver) if n.type == "type_identifier"] if receiver is not None else []
        if types:
            return f"{text(types[0])}.{name}"
    owner = node.parent
    while owner is not None:
        if owner.type in spec.classes:
            owner_name = owner.child_by_field_name("name")
            if owner_name is not None:
                return f"{text(owner_name)}.{name}"
        if owner.is_named and owner.type in spec.functions:
            break
        owner = owner.parent
    return name


def param_count(node: Node, spec: LangSpec) -> int:
    params = node.child_by_field_name(spec.params_field)
    if params is None:
        return 1 if node.child_by_field_name("parameter") is not None else 0
    count = 0
    for child in params.named_children:
        if is_comment(child):
            continue
        if child.type == "parameter_declaration":
            count += max(1, sum(1 for c in child.named_children if c.type == "identifier"))
        else:
            count += 1
    return count


def _inner(node: Node, spec: LangSpec) -> Iterator[Node]:
    stack = list(reversed(node.children))
    while stack:
        current = stack.pop()
        yield current
        if current.is_named and current.type in spec.functions:
            continue
        stack.extend(reversed(current.children))


def _is_default_case(node: Node) -> bool:
    pattern = next((c for c in node.named_children if "pattern" in c.type), None)
    return pattern is not None and text(pattern).strip() == "_"


def cyclomatic(fn: Node, spec: LangSpec) -> int:
    total = 1
    for node in _inner(fn, spec):
        kind = node.type
        if not node.is_named:
            if kind in spec.optional_tokens:
                total += 1
            elif kind == "case" and node.parent is not None and node.parent.type in spec.case_token_parents:
                total += 1
            elif kind == "=" and node.parent is not None and node.parent.type in spec.default_param_token_parents:
                total += 1
            continue
        if kind in spec.decisions or kind in spec.ternaries or kind in spec.default_params or kind in spec.optional_nodes:
            total += 1
        elif kind in spec.case_nodes:
            total += 0 if _is_default_case(node) else 1
        elif kind in spec.arm_nodes:
            total += 0 if any(c.type == "discard" for c in node.named_children[:1]) else 1
        elif kind in spec.logical and operator(node) in spec.logical_ops:
            total += 1
        elif kind in spec.assign_nodes and operator(node) in spec.assign_ops:
            total += 1
    return total


class _Cognitive:
    def __init__(self, spec: LangSpec):
        self.spec = spec
        self.score = 0
        self.depth = 0

    def _alternatives(self, node: Node) -> list[Node]:
        alts = list(node.children_by_field_name("alternative"))
        alts += [c for c in node.children if c.type in self.spec.else_nodes or c.type in self.spec.elif_nodes]
        unique: dict[int, Node] = {}
        for alt in alts:
            unique[alt.id] = alt
        return list(unique.values())

    def visit_children(self, node: Node, nesting: int) -> None:
        for child in node.children:
            self.visit(child, nesting)

    def visit_if(self, node: Node, nesting: int, flat: bool) -> None:
        self.score += 1 if flat else 1 + nesting
        self.depth = max(self.depth, nesting + 1)
        alts = {a.id for a in self._alternatives(node)}
        for child in node.children:
            if child.id in alts:
                self.visit_alternative(child, nesting)
            else:
                self.visit(child, nesting + 1)

    def visit_alternative(self, node: Node, nesting: int) -> None:
        spec = self.spec
        if node.type in spec.if_nodes:
            self.visit_if(node, nesting, True)
            return
        named = [c for c in node.named_children if not is_comment(c)]
        if node.type in spec.else_nodes and len(named) == 1 and named[0].type in spec.if_nodes:
            self.visit_if(named[0], nesting, True)
            return
        self.score += 1
        self.visit_children(node, nesting + 1)

    def visit(self, node: Node, nesting: int) -> None:
        spec = self.spec
        kind = node.type
        if node.is_named and kind in spec.functions:
            self.visit_children(node, nesting + 1)
        elif kind in spec.if_nodes:
            self.visit_if(node, nesting, False)
        elif kind in spec.nesting:
            self.score += 1 + nesting
            self.depth = max(self.depth, nesting + 1)
            self.visit_children(node, nesting + 1)
        else:
            if kind in spec.logical and operator(node) in spec.logical_ops:
                parent = node.parent
                if parent is None or parent.type not in spec.logical or operator(parent) != operator(node):
                    self.score += 1
            self.visit_children(node, nesting)


def cognitive(fn: Node, spec: LangSpec) -> tuple[int, int]:
    walker = _Cognitive(spec)
    walker.visit_children(fn, 0)
    return walker.score, walker.depth


def functions(root: Node, spec: LangSpec) -> Iterator[Node]:
    return (node for node in walk(root) if node.is_named and node.type in spec.functions)


def measure_function(fn: Node, spec: LangSpec) -> FunctionMetrics:
    cog, depth = cognitive(fn, spec)
    return FunctionMetrics(
        name=function_name(fn, spec),
        line=fn.start_point.row + 1,
        end_line=fn.end_point.row + 1,
        lines=fn.end_point.row - fn.start_point.row + 1,
        params=param_count(fn, spec),
        cyclomatic=cyclomatic(fn, spec),
        cognitive=cog,
        nesting=depth,
    )


def sloc(root: Node) -> int:
    rows: set[int] = set()
    for node in walk(root):
        if node.child_count == 0 and not is_comment(node) and node.type:
            rows.update(range(node.start_point.row, node.end_point.row + 1))
    return len(rows)
