import json
import subprocess
from pathlib import Path

import pytest

from treeqa.languages import SPECS, parser
from treeqa.mcp import handle
from treeqa.metrics import functions, measure_function
from treeqa.project import Config, analyze_project, analyze_source, diff_project
from treeqa.routes import extract_routes

METRIC_CASES = {
    "typescript": ("class A { f(a = 1, b?) { if (a && b || c) { for (const x of y) { if (x) {} else if (z) {} else {} } }"
                   " const q = o?.p?.(); x ??= 1; switch(a){case 1: break; default:} return a ? 1 : 2; } }", "A.f", 13, 12, 2),
    "python": ("class K:\n  def f(self, a, b=1):\n    if a and b or c:\n      for x in y:\n        if x: pass\n"
               "        elif z: pass\n        else: pass\n    match a:\n      case 1: pass\n      case _: pass\n"
               "    return [i for i in a if i]\n", "K.f", 11, 11, 3),
    "go": ("package m\nfunc (s *Svc) F(a, b int) int {\n if a > 1 && b < 2 || c {\n  for i := 0; i < 3; i++ {\n"
           "   if x { } else if y { } else { }\n  }\n }\n switch a { case 1: ; case 2: ; default: }\n return 0\n}", "Svc.F", 9, 11, 2),
    "csharp": ("class C { int F(int a = 1, int b) { if (a > 1 && b < 2 || c) { foreach (var x in y) { if (x) {} else if (z) {} else {} } }"
               " var q = o?.P; switch(a){case 1: case 2: break; default: break;} return a > 0 ? 1 : 2; } }", "C.F", 12, 12, 2),
    "java": ("class C { int f(int a, int b) { if (a > 1 && b < 2 || c) { for (int x : y) { if (x) {} else if (z) {} else {} } }"
             " switch(a){case 1: break; default: break;} return a > 0 ? 1 : 2; } }", "C.f", 9, 12, 2),
}


@pytest.mark.parametrize("lang", sorted(METRIC_CASES))
def test_metrics_follow_eslint_and_campbell(lang):
    source, name, cyclomatic, cognitive, params = METRIC_CASES[lang]
    spec = SPECS[lang]
    [fn] = [measure_function(f, spec) for f in functions(parser(lang).parse(source.encode()).root_node, spec)]
    assert (fn.name, fn.cyclomatic, fn.cognitive, fn.params, fn.nesting) == (name, cyclomatic, cognitive, params, 3)


def test_keyword_function_is_not_a_function():
    spec = SPECS["typescript"]
    root = parser("typescript").parse(b"export function f(a) { return a ? 1 : 2 }").root_node
    assert [measure_function(f, spec).cyclomatic for f in functions(root, spec)] == [2]


def routes(lang, source, defaults=None):
    root = parser(lang).parse(source.encode()).root_node
    return {(r.method, r.path): r for r in extract_routes(root, lang, "x", defaults)}


def test_nest_routes_method_authenticate_overrides_class_public():
    found = routes("typescript", "@Controller('lots') @Public() export class C {\n"
                   " @Get() list() {}\n @Post(':id/approve') @Authenticate() @UseGuards(ModeratorGuard) approve() {} }")
    assert found[("GET", "/lots")].auth == "public"
    approve = found[("POST", "/lots/:id/approve")]
    assert (approve.auth, approve.guards, approve.handler) == ("role", ["ModeratorGuard"], "C.approve")


def test_aspnet_routes_with_controller_token_and_roles():
    found = routes("csharp", '[ApiController][Route("api/[controller]")][Authorize] public class LotsController {'
                   ' [HttpGet] public int List() => 0; [HttpPost("{id}/approve")][Authorize(Roles = "Admin,Moderator")]'
                   ' public int Approve(int id) => 0; [HttpGet("public")][AllowAnonymous] public int Open() => 0; }')
    assert found[("GET", "/api/lots")].auth == "authenticated"
    assert found[("POST", "/api/lots/{id}/approve")].roles == ["Admin", "Moderator"]
    assert found[("GET", "/api/lots/public")].auth == "public"


def test_aspnet_minimal_api_group():
    found = routes("csharp", 'class P { void M(WebApplication app) { var g = app.MapGroup("/api").RequireAuthorization();'
                   ' g.MapPost("/lots", () => 1); app.MapGet("/health", () => 1); } }')
    assert found[("POST", "/api/lots")].auth == "authenticated"
    assert found[("GET", "/health")].auth == "public"


def test_spring_routes_default_to_unknown_without_annotations():
    found = routes("java", '@RestController @RequestMapping("/api/lots") class C {'
                   ' @PostMapping("/{id}/approve") @PreAuthorize("hasRole(\'ADMIN\')") int a(){return 0;}'
                   ' @GetMapping int l(){return 0;} }')
    assert found[("POST", "/api/lots/{id}/approve")].roles == ["ADMIN"]
    assert found[("GET", "/api/lots")].auth == "unknown"


def test_fastapi_router_prefix_and_auth_dependencies():
    found = routes("python", 'router = APIRouter(prefix="/lots")\n'
                   '@router.post("/{id}/approve")\nasync def approve(id: str, user=Depends(get_current_user), db=Depends(get_db)): pass\n'
                   '@router.get("")\nasync def lots(db=Depends(get_db)): pass\n')
    approve = found[("POST", "/lots/{id}/approve")]
    assert (approve.auth, approve.guards) == ("authenticated", ["get_current_user"])
    assert found[("GET", "/lots")].auth == "public"


def test_go_group_middleware_applies_after_use():
    found = routes("go", 'package m\nfunc r(e *gin.Engine) {\n api := e.Group("/api")\n api.GET("/lots", list)\n'
                   ' api.Use(auth.Required())\n api.POST("/lots", create)\n}')
    assert found[("GET", "/api/lots")].auth == "public"
    assert found[("POST", "/api/lots")].auth == "authenticated"


SQL = {
    "app.py": ("cur.execute(f\"SELECT * FROM lots WHERE id = {lot_id}\")\n", 'cur.execute("SELECT * FROM lots WHERE id = %s", (lot_id,))\n'),
    "repo.go": ('package m\nfunc f(){ db.Query("SELECT * FROM lots WHERE id = " + id) }', 'package m\nfunc f(){ db.Query("SELECT * FROM lots WHERE id = $1", id) }'),
    "Repo.cs": ('class R { void F(){ db.Lots.FromSqlRaw($"SELECT * FROM lots WHERE id = {id}"); } }', 'class R { void F(){ db.Lots.FromSqlInterpolated($"SELECT * FROM lots WHERE id = {id}"); } }'),
    "Repo.java": ('class R { void f(){ st.executeQuery("SELECT * FROM lots WHERE id = " + id); } }', 'class R { void f(){ st.executeQuery("SELECT 1"); } }'),
    "db.ts": ("export const f = (v: string) => sql.raw(`'${v}'`);", "export const f = (v: string) => sql`${v}`;"),
}


@pytest.mark.parametrize("file", sorted(SQL))
def test_sql_rule_hits_string_building_and_ignores_parameters(file):
    bad, good = SQL[file]
    rules = lambda src: [f.rule for f in analyze_source(file, src.encode(), Config()).findings]
    assert "security/sql-string-building" in rules(bad)
    assert "security/sql-string-building" not in rules(good)


def test_rules_skip_test_files_and_regex_exec():
    secret = 'const password = "S3cr3tPassw0rd!";'
    assert any(f.rule == "security/hardcoded-secret" for f in analyze_source("src/a.ts", secret.encode(), Config()).findings)
    assert not analyze_source("src/a.spec.ts", secret.encode(), Config()).findings
    regex = "const g = KEY.exec(detail ?? '')?.groups;"
    assert not analyze_source("src/b.ts", regex.encode(), Config()).findings


def test_empty_catch_in_three_languages():
    for file, src in [("a.py", "try:\n  f()\nexcept E:\n  pass\n"), ("a.ts", "try { f() } catch (e) {}"),
                      ("A.java", "class A { void f(){ try { g(); } catch (Exception e) {} } }")]:
        assert [f.rule for f in analyze_source(file, src.encode(), Config()).findings] == ["reliability/empty-catch"]


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "t")
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("")
    (tmp_path / "pkg" / "a.py").write_text("from pkg import b\n")
    (tmp_path / "pkg" / "b.py").write_text("from pkg import a\n")
    (tmp_path / "pkg" / "api.py").write_text('router = APIRouter()\n@router.delete("/lots/{id}")\n'
                                             'def remove(id, user=Depends(get_current_user)): pass\n')
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "base")
    git(tmp_path, "checkout", "-qb", "change")
    return tmp_path


def test_graph_finds_python_cycle(repo):
    report = analyze_project(repo, Config())
    assert report["graph"]["cycles"] == [["pkg/a.py", "pkg/b.py"]]


def test_diff_flags_weakened_authentication(repo):
    (repo / "pkg" / "api.py").write_text('router = APIRouter()\n@router.delete("/lots/{id}")\ndef remove(id): pass\n')
    result = diff_project(repo, "main", Config())
    [item] = result["attention"]
    assert (item["route"], item["reason"], item["severity"]) == ("DELETE /lots/{id}", "authentication weakened", "high")
    assert any(f["rule"] == "api/mutation-without-auth" for f in result["new_findings"])


def test_mcp_lists_and_calls_tools(repo):
    init = handle(repo, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
    assert init["result"]["serverInfo"]["name"] == "treeqa"
    assert handle(repo, {"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    names = [t["name"] for t in handle(repo, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]]
    assert names == ["treeqa_analyze", "treeqa_routes", "treeqa_diff", "treeqa_query"]
    reply = handle(repo, {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                          "params": {"name": "treeqa_query", "arguments": {"language": "python", "query": "(function_definition name: (identifier) @n)"}}})
    assert json.loads(reply["result"]["content"][0]["text"])[0]["captures"] == {"n": "remove"}
