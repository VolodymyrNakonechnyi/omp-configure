"""Per-language node vocabulary: the only place that knows tree-sitter grammar names."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import tree_sitter_language_pack as pack
from tree_sitter import Language, Parser


@dataclass(frozen=True)
class LangSpec:
    name: str
    grammar: str
    extensions: tuple[str, ...]
    functions: frozenset[str]
    decisions: frozenset[str]
    nesting: frozenset[str]
    switches: frozenset[str]
    ternaries: frozenset[str]
    case_nodes: frozenset[str] = frozenset()
    case_token_parents: frozenset[str] = frozenset()
    arm_nodes: frozenset[str] = frozenset()
    logical: frozenset[str] = frozenset()
    logical_ops: frozenset[str] = frozenset({"&&", "||", "??"})
    assign_ops: frozenset[str] = frozenset({"&&=", "||=", "??="})
    assign_nodes: frozenset[str] = frozenset()
    default_params: frozenset[str] = frozenset()
    default_param_token_parents: frozenset[str] = frozenset()
    optional_nodes: frozenset[str] = frozenset()
    optional_tokens: frozenset[str] = frozenset()
    elif_nodes: frozenset[str] = frozenset()
    else_nodes: frozenset[str] = frozenset()
    if_nodes: frozenset[str] = frozenset({"if_statement"})
    classes: frozenset[str] = frozenset()
    comments: frozenset[str] = frozenset({"comment"})
    params_field: str = "parameters"
    unit: str = "file"
    extra: dict = field(default_factory=dict, hash=False, compare=False)


def fs(*names: str) -> frozenset[str]:
    return frozenset(names)


JS_COMMON = dict(
    functions=fs("function_declaration", "function_expression", "arrow_function", "method_definition",
                 "generator_function_declaration", "generator_function", "function"),
    decisions=fs("if_statement", "for_statement", "for_in_statement", "while_statement", "do_statement", "catch_clause"),
    nesting=fs("if_statement", "for_statement", "for_in_statement", "while_statement", "do_statement", "catch_clause",
               "switch_statement", "ternary_expression"),
    switches=fs("switch_statement"),
    ternaries=fs("ternary_expression"),
    case_nodes=fs("switch_case"),
    logical=fs("binary_expression"),
    assign_nodes=fs("augmented_assignment_expression"),
    default_params=fs("assignment_pattern"),
    optional_tokens=fs("?."),
    else_nodes=fs("else_clause"),
    classes=fs("class_declaration", "class", "abstract_class_declaration", "interface_declaration"),
    params_field="parameters",
)

TS_EXTRA = dict(default_params=fs("assignment_pattern"), default_param_token_parents=fs("required_parameter", "optional_parameter"))

SPECS: dict[str, LangSpec] = {
    "typescript": LangSpec("typescript", "typescript", (".ts", ".mts", ".cts"), **{**JS_COMMON, **TS_EXTRA}),
    "tsx": LangSpec("tsx", "tsx", (".tsx",), **{**JS_COMMON, **TS_EXTRA}),
    "javascript": LangSpec("javascript", "javascript", (".js", ".mjs", ".cjs", ".jsx"), **JS_COMMON),
    "python": LangSpec(
        "python", "python", (".py",),
        functions=fs("function_definition", "lambda"),
        decisions=fs("if_statement", "elif_clause", "for_statement", "while_statement", "except_clause",
                     "for_in_clause", "if_clause"),
        nesting=fs("if_statement", "for_statement", "while_statement", "except_clause", "match_statement",
                   "conditional_expression"),
        switches=fs("match_statement"),
        ternaries=fs("conditional_expression"),
        case_nodes=fs("case_clause"),
        logical=fs("boolean_operator"),
        logical_ops=fs("and", "or"),
        assign_ops=fs(),
        default_params=fs("default_parameter", "typed_default_parameter"),
        elif_nodes=fs("elif_clause"),
        else_nodes=fs("else_clause"),
        classes=fs("class_definition"),
    ),
    "go": LangSpec(
        "go", "go", (".go",),
        functions=fs("function_declaration", "method_declaration", "func_literal"),
        decisions=fs("if_statement", "for_statement"),
        nesting=fs("if_statement", "for_statement", "expression_switch_statement", "type_switch_statement",
                   "select_statement"),
        switches=fs("expression_switch_statement", "type_switch_statement", "select_statement"),
        ternaries=fs(),
        case_nodes=fs("expression_case", "type_case", "communication_case"),
        logical=fs("binary_expression"),
        logical_ops=fs("&&", "||"),
        assign_ops=fs(),
        classes=fs("type_spec"),
        unit="dir",
    ),
    "csharp": LangSpec(
        "csharp", "csharp", (".cs",),
        functions=fs("method_declaration", "constructor_declaration", "local_function_statement", "lambda_expression",
                     "anonymous_method_expression", "operator_declaration"),
        decisions=fs("if_statement", "for_statement", "foreach_statement", "while_statement", "do_statement", "catch_clause"),
        nesting=fs("if_statement", "for_statement", "foreach_statement", "while_statement", "do_statement", "catch_clause",
                   "switch_statement", "switch_expression", "conditional_expression"),
        switches=fs("switch_statement", "switch_expression"),
        ternaries=fs("conditional_expression"),
        case_token_parents=fs("switch_section"),
        arm_nodes=fs("switch_expression_arm"),
        logical=fs("binary_expression"),
        assign_nodes=fs("assignment_expression"),
        assign_ops=fs("??="),
        default_param_token_parents=fs("parameter"),
        optional_nodes=fs("conditional_access_expression"),
        classes=fs("class_declaration", "struct_declaration", "record_declaration", "interface_declaration"),
        unit="namespace",
    ),
    "java": LangSpec(
        "java", "java", (".java",),
        functions=fs("method_declaration", "constructor_declaration", "lambda_expression"),
        decisions=fs("if_statement", "for_statement", "enhanced_for_statement", "while_statement", "do_statement",
                     "catch_clause"),
        nesting=fs("if_statement", "for_statement", "enhanced_for_statement", "while_statement", "do_statement",
                   "catch_clause", "switch_expression", "switch_statement", "ternary_expression"),
        switches=fs("switch_expression", "switch_statement"),
        ternaries=fs("ternary_expression"),
        case_token_parents=fs("switch_label"),
        logical=fs("binary_expression"),
        logical_ops=fs("&&", "||"),
        assign_ops=fs(),
        classes=fs("class_declaration", "interface_declaration", "enum_declaration", "record_declaration"),
        params_field="parameters",
        unit="namespace",
    ),
}

BY_EXTENSION = {ext: spec for spec in SPECS.values() for ext in spec.extensions}


def spec_for(path: str | Path) -> LangSpec | None:
    name = str(path)
    if name.endswith(".d.ts"):
        return None
    return BY_EXTENSION.get(Path(name).suffix.lower())


@lru_cache(maxsize=None)
def language(name: str) -> Language:
    return pack.get_language(SPECS[name].grammar)


@lru_cache(maxsize=None)
def parser(name: str) -> Parser:
    return pack.get_parser(SPECS[name].grammar)
