"""HTTP route model shared by framework adapters: NestJS, ASP.NET Core, Spring, FastAPI/Flask, Go routers."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from tree_sitter import Node

from .metrics import text, walk

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
AUTH_NAME = re.compile(r"auth|jwt|login|session|token|guard|protect|require|secur|role|admin|permission|polic|moderat|current_?user|bearer|oauth|api_?key", re.I)
ROLE_NAME = re.compile(r"role|admin|permission|polic|moderat|scope|claim", re.I)
PUBLIC_MARKERS = {"Public", "AllowAnonymous", "PermitAll", "SkipAuth", "IsPublic"}


@dataclass
class Route:
    framework: str
    file: str
    line: int
    method: str
    path: str
    handler: str
    auth: str = "unknown"
    guards: list[str] = field(default_factory=list)
    roles: list[str] = field(default_factory=list)
    markers: list[str] = field(default_factory=list)
    entry: str = ""

    @property
    def key(self) -> str:
        return f"{self.method} {self.path}"

    @property
    def mutating(self) -> bool:
        return self.method in MUTATING

    def as_dict(self) -> dict:
        data = asdict(self)
        data.pop("entry")
        return {**data, "key": self.key}


def unquote(value: str) -> str:
    value = value.strip()
    for prefix in ("@", "$", "r", "f", "b"):
        if len(value) > 2 and value[0] == prefix and value[1] in "\"'`":
            value = value[1:]
    if len(value) >= 2 and value[0] in "\"'`" and value[-1] == value[0]:
        return value[1:-1]
    return value


def join(*parts: str) -> str:
    path = "/".join(p.strip("/") for p in parts if p and p.strip("/"))
    return "/" + path if path else "/"


def strings(node: Node | None) -> list[str]:
    if node is None:
        return []
    kinds = ("string", "string_literal", "interpreted_string_literal", "raw_string_literal", "verbatim_string_literal",
             "template_string")
    return [unquote(text(n)) for n in walk(node) if n.type in kinds and (n.parent is None or n.parent.type not in kinds)]


def first_string(node: Node | None) -> str | None:
    found = strings(node)
    return found[0] if found else None


def identifiers(node: Node | None) -> list[str]:
    if node is None:
        return []
    return [text(n) for n in walk(node) if n.type in ("identifier", "type_identifier", "field_identifier", "property_identifier")]


def resolve_auth(route: Route, default: str) -> Route:
    names = route.guards + route.markers
    if any(m in PUBLIC_MARKERS for m in route.markers):
        route.auth = "public"
    elif route.roles or any(ROLE_NAME.search(g) for g in route.guards):
        route.auth = "role"
    elif any(AUTH_NAME.search(n) for n in names if n not in PUBLIC_MARKERS):
        route.auth = "authenticated"
    else:
        route.auth = default
    return route


def _call_parts(node: Node) -> tuple[str, Node | None]:
    call = next((c for c in node.named_children if c.type in ("call_expression", "call")), None)
    if call is None:
        target = node.named_children[0] if node.named_children else node
        return text(target).split(".")[-1], None
    fn = call.child_by_field_name("function")
    return text(fn).split(".")[-1], call.child_by_field_name("arguments")


def ts_decorators(node: Node) -> list[tuple[str, Node | None]]:
    found: list[Node] = [c for c in node.children if c.type == "decorator"]
    if node.type == "class_declaration" and node.parent is not None and node.parent.type == "export_statement":
        found = [c for c in node.parent.children if c.type == "decorator"] + found
    sibling = node.prev_sibling
    while sibling is not None and sibling.type in ("decorator", "comment"):
        if sibling.type == "decorator":
            found.insert(0, sibling)
        sibling = sibling.prev_sibling
    return [_call_parts(d) for d in found]


def java_annotations(node: Node) -> list[tuple[str, Node | None]]:
    mods = next((c for c in node.children if c.type == "modifiers"), None)
    if mods is None:
        return []
    return [(text(a.child_by_field_name("name")).split(".")[-1], a.child_by_field_name("arguments"))
            for a in mods.named_children if a.type in ("annotation", "marker_annotation")]


def cs_attributes(node: Node) -> list[tuple[str, Node | None]]:
    result = []
    for lst in (c for c in node.children if c.type == "attribute_list"):
        for attr in (a for a in lst.named_children if a.type == "attribute"):
            name = text(attr.child_by_field_name("name")).split(".")[-1]
            args = next((c for c in attr.named_children if c.type == "attribute_argument_list"), None)
            result.append((name.removesuffix("Attribute"), args))
    return result


def py_decorators(node: Node) -> list[tuple[str, Node | None, str]]:
    parent = node.parent
    if parent is None or parent.type != "decorated_definition":
        return []
    result = []
    for dec in (c for c in parent.children if c.type == "decorator"):
        target = dec.named_children[0] if dec.named_children else dec
        if target.type == "call":
            fn = target.child_by_field_name("function")
            full = text(fn)
            result.append((full.split(".")[-1], target.child_by_field_name("arguments"), full))
        else:
            result.append((text(target).split(".")[-1], None, text(target)))
    return result


def keyword_value(args: Node | None, name: str) -> Node | None:
    if args is None:
        return None
    for child in args.named_children:
        if child.type in ("keyword_argument", "element_value_pair", "attribute_argument"):
            key = child.child_by_field_name("name") or child.child_by_field_name("key") or (child.named_children[0] if child.named_children else None)
            if text(key).strip() == name or text(key).strip().rstrip("=").strip() == name:
                return child.child_by_field_name("value") or (child.named_children[-1] if child.named_children else None)
    return None


NEST_HTTP = {"Get": "GET", "Post": "POST", "Put": "PUT", "Patch": "PATCH", "Delete": "DELETE", "All": "ALL", "Options": "OPTIONS", "Head": "HEAD"}


def nest_routes(root: Node, file: str, default: str) -> list[Route]:
    routes = []
    for cls in (n for n in walk(root) if n.type in ("class_declaration", "abstract_class_declaration")):
        decos = ts_decorators(cls)
        ctrl = next((args for name, args in decos if name == "Controller"), None)
        if ctrl is None and not any(name == "Controller" for name, _ in decos):
            continue
        prefix = first_string(ctrl) or ""
        cls_guards = [g for name, args in decos if name == "UseGuards" for g in identifiers(args)]
        cls_markers = [name for name, _ in decos]
        cls_roles = [r for name, args in decos if name == "Roles" for r in strings(args) + identifiers(args)]
        body = cls.child_by_field_name("body")
        for method in (m for m in (body.named_children if body else []) if m.type == "method_definition"):
            mdecos = ts_decorators(method)
            http = next(((NEST_HTTP[name], args) for name, args in mdecos if name in NEST_HTTP), None)
            if http is None:
                continue
            markers = [name for name, _ in mdecos]
            guards = cls_guards + [g for name, args in mdecos if name == "UseGuards" for g in identifiers(args)]
            roles = cls_roles + [r for name, args in mdecos if name == "Roles" for r in strings(args) + identifiers(args)]
            method_markers = cls_markers + markers
            if "Authenticate" in markers:
                method_markers = [m for m in method_markers if m != "Public"]
            route = Route("nestjs", file, method.start_point.row + 1, http[0], join(prefix, first_string(http[1]) or ""),
                          f"{text(cls.child_by_field_name('name'))}.{text(method.child_by_field_name('name'))}",
                          guards=guards, roles=roles, markers=sorted(set(method_markers)))
            routes.append(resolve_auth(route, default))
    return routes


ASP_HTTP = {"HttpGet": "GET", "HttpPost": "POST", "HttpPut": "PUT", "HttpPatch": "PATCH", "HttpDelete": "DELETE"}
MINIMAL = {"MapGet": "GET", "MapPost": "POST", "MapPut": "PUT", "MapPatch": "PATCH", "MapDelete": "DELETE"}


def _authorize(attrs: list[tuple[str, Node | None]]) -> tuple[list[str], list[str], list[str]]:
    guards, roles, markers = [], [], []
    for name, args in attrs:
        if name == "Authorize":
            guards.append("Authorize")
            roles += [r.strip() for s in strings(args) for r in s.split(",") if r.strip()]
        markers.append(name)
    return guards, roles, markers


def aspnet_routes(root: Node, file: str, default: str) -> list[Route]:
    routes = []
    for cls in (n for n in walk(root) if n.type == "class_declaration"):
        name = text(cls.child_by_field_name("name"))
        attrs = cs_attributes(cls)
        if not (name.endswith("Controller") or any(a in ("ApiController", "Route") for a, _ in attrs)):
            continue
        prefix = next((first_string(args) or "" for a, args in attrs if a == "Route"), "")
        prefix = prefix.replace("[controller]", name.removesuffix("Controller").lower())
        cg, cr, cm = _authorize(attrs)
        body = cls.child_by_field_name("body")
        for method in (m for m in (body.named_children if body else []) if m.type == "method_declaration"):
            mattrs = cs_attributes(method)
            http = next(((ASP_HTTP[a], args) for a, args in mattrs if a in ASP_HTTP), None)
            if http is None:
                continue
            mg, mr, mm = _authorize(mattrs)
            template = first_string(http[1]) or next((first_string(args) or "" for a, args in mattrs if a == "Route"), "")
            path = template if template.startswith("/") or template.startswith("~/") else join(prefix, template)
            mname = text(method.child_by_field_name("name"))
            markers = sorted(set(cm + mm))
            route = Route("aspnet", file, method.start_point.row + 1, http[0], path.lstrip("~").replace("[action]", mname.lower()),
                          f"{name}.{mname}", guards=cg + mg, roles=cr + mr, markers=markers)
            routes.append(resolve_auth(route, default))
    groups: dict[str, tuple[str, list[str], list[str]]] = {}
    for call in sorted((n for n in walk(root) if n.type == "invocation_expression"), key=lambda n: n.start_byte):
        fn = call.child_by_field_name("function")
        if fn is None or fn.type != "member_access_expression":
            continue
        member = text(fn.child_by_field_name("name"))
        target = fn.child_by_field_name("expression")
        base = groups.get(text(target), ("", [], []))
        args = call.child_by_field_name("arguments")
        chain_guards, chain_markers = list(base[1]), list(base[2])
        outer = call.parent
        while outer is not None and outer.type in ("member_access_expression", "invocation_expression"):
            if outer.type == "member_access_expression":
                chained = text(outer.child_by_field_name("name"))
                if chained == "RequireAuthorization":
                    chain_guards.append("RequireAuthorization")
                elif chained == "AllowAnonymous":
                    chain_markers.append("AllowAnonymous")
            outer = outer.parent
        if member == "MapGroup":
            holder = outer
            while holder is not None and holder.type == "equals_value_clause":
                holder = holder.parent
            if holder is not None and holder.type == "variable_declarator":
                var_name = text(holder.child_by_field_name("name") or holder.named_children[0])
                groups[var_name] = (join(base[0], first_string(args) or ""), chain_guards, chain_markers)
        elif member in MINIMAL:
            path = join(base[0], first_string(args) or "")
            route = Route("aspnet-minimal", file, call.start_point.row + 1, MINIMAL[member], path, "<lambda>",
                          guards=chain_guards, markers=sorted(set(chain_markers)))
            routes.append(resolve_auth(route, default))
    return routes


SPRING_HTTP = {"GetMapping": "GET", "PostMapping": "POST", "PutMapping": "PUT", "PatchMapping": "PATCH", "DeleteMapping": "DELETE"}


def _spring_security(annotations: list[tuple[str, Node | None]]) -> tuple[list[str], list[str], list[str]]:
    guards, roles, markers = [], [], []
    for name, args in annotations:
        markers.append(name)
        if name in ("PreAuthorize", "Secured", "RolesAllowed", "PostAuthorize"):
            guards.append(name)
            for s in strings(args):
                roles += re.findall(r"has(?:Any)?Role\(([^)]*)\)", s) or [s]
    return guards, [r.strip("'\" ") for r in roles], markers


def spring_routes(root: Node, file: str, default: str) -> list[Route]:
    routes = []
    for cls in (n for n in walk(root) if n.type == "class_declaration"):
        anns = java_annotations(cls)
        names = {a for a, _ in anns}
        if not names & {"RestController", "Controller", "RequestMapping"}:
            continue
        mapping = next((args for a, args in anns if a == "RequestMapping"), None)
        prefix = first_string(keyword_value(mapping, "value") or keyword_value(mapping, "path") or mapping) or ""
        cg, cr, cm = _spring_security(anns)
        body = cls.child_by_field_name("body")
        for method in (m for m in (body.named_children if body else []) if m.type == "method_declaration"):
            manns = java_annotations(method)
            http = None
            for a, args in manns:
                if a in SPRING_HTTP:
                    http = (SPRING_HTTP[a], args)
                elif a == "RequestMapping":
                    verb = re.search(r"RequestMethod\.(\w+)", text(args))
                    http = (verb.group(1) if verb else "ALL", args)
            if http is None:
                continue
            sub = first_string(keyword_value(http[1], "value") or keyword_value(http[1], "path") or http[1]) or ""
            mg, mr, mm = _spring_security(manns)
            route = Route("spring", file, method.start_point.row + 1, http[0], join(prefix, sub),
                          f"{text(cls.child_by_field_name('name'))}.{text(method.child_by_field_name('name'))}",
                          guards=cg + mg, roles=cr + mr, markers=sorted(set(cm + mm)))
            routes.append(resolve_auth(route, default))
    return routes


PY_HTTP = {"get": "GET", "post": "POST", "put": "PUT", "patch": "PATCH", "delete": "DELETE"}
PY_AUTH_DECORATORS = re.compile(r"login_required|jwt_required|auth|roles?_required|permission|token_required", re.I)


def _depends(node: Node | None) -> list[str]:
    if node is None:
        return []
    names = []
    for call in (n for n in walk(node) if n.type == "call"):
        fn = text(call.child_by_field_name("function")).split(".")[-1]
        if fn in ("Depends", "Security"):
            names += identifiers(call.child_by_field_name("arguments"))[:1]
    return names


def python_routes(root: Node, file: str, default: str) -> list[Route]:
    prefixes: dict[str, tuple[str, list[str]]] = {}
    for assign in (n for n in walk(root) if n.type == "assignment"):
        right = assign.child_by_field_name("right")
        if right is None or right.type != "call":
            continue
        ctor = text(right.child_by_field_name("function")).split(".")[-1]
        if ctor in ("APIRouter", "FastAPI", "Blueprint", "Flask"):
            args = right.child_by_field_name("arguments")
            prefix = first_string(keyword_value(args, "prefix") or keyword_value(args, "url_prefix")) or ""
            prefixes[text(assign.child_by_field_name("left"))] = (prefix, _depends(keyword_value(args, "dependencies")))
    routes = []
    for fn in (n for n in walk(root) if n.type == "function_definition"):
        decos = py_decorators(fn)
        for name, args, full in decos:
            owner = full.rsplit(".", 1)[0] if "." in full else ""
            if name not in PY_HTTP and name not in ("route", "api_route"):
                continue
            methods = [PY_HTTP.get(name, "GET")]
            if name in ("route", "api_route"):
                methods = [m.upper() for m in strings(keyword_value(args, "methods"))] or ["GET"]
            prefix, router_deps = prefixes.get(owner, ("", []))
            deps = router_deps + _depends(keyword_value(args, "dependencies")) + _depends(fn.child_by_field_name("parameters"))
            markers = [n for n, _, _ in decos if n != name]
            guards = [d for d in deps if AUTH_NAME.search(d)] + [m for m in markers if PY_AUTH_DECORATORS.search(m)]
            roles = [s for n, a, _ in decos if "role" in n.lower() for s in strings(a)]
            framework = "flask" if name == "route" else "fastapi"
            for method in methods:
                route = Route(framework, file, fn.start_point.row + 1, method, join(prefix, first_string(args) or ""),
                              text(fn.child_by_field_name("name")), guards=guards, roles=roles, markers=markers)
                route.entry = f"{file}::{owner}"
                routes.append(resolve_auth(route, default))
    return routes


def python_includes(root: Node, file: str) -> list[dict]:
    aliases: dict[str, str] = {}
    for node in walk(root):
        if node.type != "import_from_statement":
            continue
        base = text(node.child_by_field_name("module_name"))
        for item in node.children_by_field_name("name"):
            if item.type == "aliased_import":
                name, alias = text(item.child_by_field_name("name")), text(item.child_by_field_name("alias"))
            else:
                name = alias = text(item)
            aliases[alias] = f"{base}.{name}"
    found = []
    for call in (n for n in walk(root) if n.type == "call"):
        fn = call.child_by_field_name("function")
        if fn is None or fn.type != "attribute" or text(fn.child_by_field_name("attribute")) != "include_router":
            continue
        args = call.child_by_field_name("arguments")
        positional = [a for a in (args.named_children if args else []) if a.type not in ("keyword_argument", "comment")]
        if not positional:
            continue
        target = text(positional[0])
        module, _, var = target.rpartition(".")
        prefix_node = keyword_value(args, "prefix")
        prefix = first_string(prefix_node) if prefix_node is not None and prefix_node.type == "string" else ""
        found.append({"file": file, "owner": text(fn.child_by_field_name("object")), "module": aliases.get(module, module),
                      "var": var or target, "prefix": prefix or "",
                      "guards": [d for d in _depends(keyword_value(args, "dependencies")) if AUTH_NAME.search(d)]})
    return found


def _module_matches(module: str, file: str) -> bool:
    stem = file[:-3].removesuffix("/__init__")
    dotted = stem.replace("/", ".")
    return dotted == module or dotted.endswith("." + module) or stem.rsplit("/", 1)[-1] == module


def link_python_routes(routes: list[Route], includes: list[dict], default: str) -> list[Route]:
    def chain(file: str, var: str, depth: int = 0) -> tuple[str, list[str]] | None:
        if depth > 6:
            return None
        for inc in includes:
            if inc["var"] == var and _module_matches(inc["module"], file):
                outer = chain(inc["file"], inc["owner"], depth + 1) or ("", [])
                return join(outer[0], inc["prefix"]), outer[1] + inc["guards"]
        return None

    linked = []
    for route in routes:
        if route.framework == "fastapi" and "::" in route.entry:
            file, var = route.entry.split("::", 1)
            found = chain(file, var)
            if found is not None:
                route = Route(route.framework, route.file, route.line, route.method, join(found[0], route.path), route.handler,
                              guards=found[1] + route.guards, roles=route.roles, markers=route.markers)
                route = resolve_auth(route, default)
        linked.append(route)
    return linked


GO_HTTP = {"GET", "POST", "PUT", "PATCH", "DELETE", "Get", "Post", "Put", "Patch", "Delete"}


def _mw(node: Node) -> str:
    if node.type == "func_literal":
        return "<func>"
    return re.sub(r"\s+", " ", text(node))[:48]


def _go_enclosing(node: Node) -> tuple[str, list[str]]:
    current = node.parent
    while current is not None and current.type not in ("function_declaration", "method_declaration", "func_literal"):
        current = current.parent
    if current is None:
        return "", []
    params = current.child_by_field_name("parameters")
    names = [text(i) for p in (params.named_children if params else []) if p.type == "parameter_declaration"
             for i in p.named_children if i.type == "identifier"]
    return text(current.child_by_field_name("name")), names


def _go_group_arg(arg: Node, groups: dict[str, tuple[str, list[str]]]) -> tuple[str, list[str]] | None:
    if arg.type == "identifier" and text(arg) in groups:
        return groups[text(arg)]
    if arg.type == "call_expression":
        fn = arg.child_by_field_name("function")
        inner = arg.child_by_field_name("arguments")
        if fn is not None and fn.type == "selector_expression" and text(fn.child_by_field_name("field")) == "Group" and inner is not None:
            parts = [a for a in inner.named_children if a.type != "comment"]
            base_prefix, base_mw = groups.get(text(fn.child_by_field_name("operand")), ("", []))
            if parts:
                return join(base_prefix, unquote(text(parts[0]))), base_mw + [_mw(a) for a in parts[1:]]
    return None


def go_registrations(root: Node) -> list[tuple[str, int, str, list[str]]]:
    groups: dict[str, tuple[str, list[str]]] = {}
    found = []
    for call in sorted((n for n in walk(root) if n.type == "call_expression"), key=lambda n: n.start_byte):
        fn = call.child_by_field_name("function")
        arg_list = call.child_by_field_name("arguments")
        if fn is None or arg_list is None:
            continue
        args = [a for a in arg_list.named_children if a.type != "comment"]
        if fn.type == "selector_expression":
            field_name = text(fn.child_by_field_name("field"))
            receiver = text(fn.child_by_field_name("operand"))
            if field_name == "Group" and args:
                holder = call.parent
                while holder is not None and holder.type == "expression_list":
                    holder = holder.parent
                if holder is not None and holder.type in ("short_var_declaration", "assignment_statement", "var_spec"):
                    left = holder.child_by_field_name("left") or holder.child_by_field_name("name")
                    base_prefix, base_mw = groups.get(receiver, ("", []))
                    groups[text(left).split(",")[0].strip()] = (join(base_prefix, unquote(text(args[0]))),
                                                                base_mw + [_mw(a) for a in args[1:]])
                continue
            if field_name == "Use":
                base_prefix, base_mw = groups.get(receiver, ("", []))
                groups[receiver] = (base_prefix, base_mw + [_mw(a) for a in args])
                continue
            callee = field_name
        elif fn.type == "identifier":
            callee = text(fn)
        else:
            continue
        for index, arg in enumerate(args):
            group = _go_group_arg(arg, groups)
            if group is not None:
                found.append((callee, index, group[0], group[1]))
    return found


def link_go_routes(routes: list[Route], registrations: list[tuple[str, int, str, list[str]]], default: str) -> list[Route]:
    linked: list[Route] = []
    for route in routes:
        if not route.entry:
            linked.append(route)
            continue
        name, index = route.entry.rsplit("#", 1)
        sites = [r for r in registrations if r[0] == name and r[1] == int(index)]
        if not sites:
            linked.append(route)
            continue
        for _, _, prefix, middlewares in sites:
            copy = Route(route.framework, route.file, route.line, route.method, join(prefix, route.path), route.handler,
                         guards=middlewares + route.guards, markers=list(route.markers))
            linked.append(resolve_auth(copy, default))
    unique: dict[tuple, Route] = {}
    for route in linked:
        unique.setdefault((route.key, route.handler, tuple(route.guards)), route)
    return list(unique.values())


def go_routes(root: Node, file: str, default: str) -> list[Route]:
    groups: dict[str, tuple[str, list[str]]] = {}
    routes = []
    for call in sorted((n for n in walk(root) if n.type == "call_expression"), key=lambda n: n.start_byte):
        fn = call.child_by_field_name("function")
        arg_list = call.child_by_field_name("arguments")
        if fn is None or fn.type != "selector_expression" or arg_list is None:
            continue
        field_name = text(fn.child_by_field_name("field"))
        receiver = text(fn.child_by_field_name("operand"))
        args = [a for a in arg_list.named_children if a.type != "comment"]
        base_prefix, base_mw = groups.get(receiver, ("", []))
        if field_name == "Group" and args:
            holder = call.parent
            while holder is not None and holder.type == "expression_list":
                holder = holder.parent
            if holder is not None and holder.type in ("short_var_declaration", "assignment_statement", "var_spec"):
                left = holder.child_by_field_name("left") or holder.child_by_field_name("name")
                groups[text(left).split(",")[0].strip()] = (join(base_prefix, unquote(text(args[0]))),
                                                            base_mw + [_mw(a) for a in args[1:]])
        elif field_name == "Use":
            groups[receiver] = (base_prefix, base_mw + [_mw(a) for a in args])
        elif field_name in GO_HTTP and args and args[0].type in ("interpreted_string_literal", "raw_string_literal"):
            handlers = [_mw(a) for a in args[1:]]
            route = Route("go", file, call.start_point.row + 1, field_name.upper(), join(base_prefix, unquote(text(args[0]))),
                          handlers[-1] if handlers else "<handler>", guards=base_mw + handlers[:-1])
            fn_name, params = _go_enclosing(call)
            if receiver not in groups and receiver in params:
                route.entry = f"{fn_name}#{params.index(receiver)}"
            routes.append(resolve_auth(route, default))
    return routes


ADAPTERS = {
    "typescript": [nest_routes], "tsx": [nest_routes], "javascript": [nest_routes],
    "csharp": [aspnet_routes], "java": [spring_routes], "python": [python_routes], "go": [go_routes],
}


FRAMEWORK_DEFAULT = {"spring": "unknown"}


def extract_routes(root: Node, language: str, file: str, defaults: dict[str, str] | None = None) -> list[Route]:
    defaults = defaults or {}
    found: list[Route] = []
    for adapter in ADAPTERS.get(language, []):
        framework = adapter.__name__.removesuffix("_routes")
        found += adapter(root, file, defaults.get(framework, defaults.get("*", FRAMEWORK_DEFAULT.get(framework, "public"))))
    return found
