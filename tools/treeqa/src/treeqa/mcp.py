"""Minimal Model Context Protocol server over stdio (JSON-RPC 2.0, one message per line)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import __version__
from .cli import query, render_analyze, render_diff, render_routes
from .project import Config, analyze_project, diff_project

PATH = {"type": "string", "description": "project root; defaults to the server root"}
TOOLS = [
    {"name": "treeqa_analyze", "description": "Parse every source file into a syntax tree and report function complexity, module cycles, HTTP routes and rule findings (file, line, CWE, fix).",
     "inputSchema": {"type": "object", "properties": {"path": PATH, "top": {"type": "integer", "default": 25}}}},
    {"name": "treeqa_routes", "description": "HTTP route table: method, path, handler, auth (public/authenticated/role), guards and roles.",
     "inputSchema": {"type": "object", "properties": {"path": PATH}}},
    {"name": "treeqa_diff", "description": "Structural diff against a base branch: route access changes, attention list, new and fixed findings, complexity changes.",
     "inputSchema": {"type": "object", "properties": {"path": PATH, "base": {"type": "string"}}, "required": ["base"]}},
    {"name": "treeqa_query", "description": "Run a tree-sitter query (S-expression) over files of one language; returns file, line, enclosing function and captures.",
     "inputSchema": {"type": "object", "properties": {"path": PATH, "language": {"type": "string"}, "query": {"type": "string"},
                                                      "files": {"type": "string"}, "limit": {"type": "integer", "default": 50}},
                     "required": ["language", "query"]}},
]


def call(root: Path, name: str, args: dict, config_path: str | None = None) -> str:
    path = Path(args.get("path") or root).resolve()
    config = Config.load(path, config_path if path == root.resolve() else None)
    if name == "treeqa_analyze":
        return render_analyze(analyze_project(path, config), int(args.get("top", 25)))
    if name == "treeqa_routes":
        return render_routes(analyze_project(path, config)["routes"])
    if name == "treeqa_diff":
        return render_diff(diff_project(path, args["base"], config))
    if name == "treeqa_query":
        return json.dumps(query(path, args["language"], args["query"], args.get("files"), int(args.get("limit", 50))), indent=1, ensure_ascii=False)
    raise ValueError(f"unknown tool {name}")


def handle(root: Path, msg: dict, config_path: str | None = None) -> dict | None:
    method, rid = msg.get("method"), msg.get("id")
    if rid is None:
        return None
    if method == "initialize":
        result = {"protocolVersion": msg.get("params", {}).get("protocolVersion", "2025-06-18"),
                  "capabilities": {"tools": {}}, "serverInfo": {"name": "treeqa", "version": __version__}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = msg.get("params", {})
        try:
            result = {"content": [{"type": "text", "text": call(root, params.get("name", ""), params.get("arguments") or {}, config_path)}]}
        except Exception as exc:
            result = {"content": [{"type": "text", "text": f"error: {exc}"}], "isError": True}
    elif method == "ping":
        result = {}
    else:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def serve(root: Path, config_path: str | None = None) -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            reply = handle(root, json.loads(line), config_path)
        except json.JSONDecodeError as exc:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
        if reply is not None:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            sys.stdout.flush()
