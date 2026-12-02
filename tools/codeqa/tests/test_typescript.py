from __future__ import annotations

import shutil
import subprocess

import pytest

from codeqa.agents.security import scan_typescript
from codeqa.agents.testing import resolve_ts_imports
from codeqa.coordinator import Coordinator
from codeqa.languages import halstead_volume, language_of

SERVICE = """import { Injectable } from '@nestjs/common';

@Injectable()
export class LotsService {
  place(bid: number, lot: { state: string; price: number; step: number }, user?: string): string {
    if (!user) {
      return 'anonymous';
    } else if (lot.state === 'draft') {
      return 'draft';
    } else if (lot.state === 'closed' || lot.state === 'cancelled') {
      return 'closed';
    }
    for (const rule of [1, 2, 3]) {
      if (bid < lot.price + lot.step * rule) {
        if (rule > 2 && bid > 0) {
          return 'low';
        }
      }
    }
    return bid > 1000 ? 'big' : bid > 100 ? 'medium' : 'ok';
  }

  evaluate(expr: string) {
    return eval(expr);
  }
}
"""

SPEC = """import { LotsService } from './lots.service';

describe('LotsService', () => {
  it('rejects anonymous', () => {
    expect(new LotsService().place(1, { state: 'open', price: 1, step: 1 })).toBe('anonymous');
  });
});
"""

UTIL = """export function slugify(text: string): string {
  return text.toLowerCase().trim().replace(/\\s+/g, '-');
}
"""


@pytest.fixture(scope="module")
def ts_repo(tmp_path_factory):
    repo = tmp_path_factory.mktemp("ts")
    (repo / "src" / "lots").mkdir(parents=True)
    (repo / "node_modules" / "x").mkdir(parents=True)
    (repo / "src" / "lots" / "lots.service.ts").write_text(SERVICE, encoding="utf-8")
    (repo / "src" / "lots" / "lots.service.spec.ts").write_text(SPEC, encoding="utf-8")
    (repo / "src" / "slug.ts").write_text(UTIL, encoding="utf-8")
    (repo / "src" / "types.d.ts").write_text("export type X = 1;\n", encoding="utf-8")
    (repo / "node_modules" / "x" / "index.js").write_text("module.exports = 1\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.name=dev", "-c", "user.email=d@x", "commit", "-q", "-m", "feat: lots"], cwd=repo, check=True)
    return repo


@pytest.fixture(scope="module")
def ts_board(ts_repo):
    from codeqa.config import load_config

    cfg = load_config()
    cfg["repository"]["cache_dir"] = str(ts_repo.parent / "cache")
    if shutil.which("npx") is None:
        cfg["style"]["oxlint"] = ["false"]
    return Coordinator(cfg).run(str(ts_repo))


def test_language_of():
    assert language_of("a.ts") == "typescript" and language_of("b.tsx") == "typescript"
    assert language_of("c.py") == "python"
    assert language_of("d.d.ts") is None and language_of("e.css") is None


def test_ts_files_selected(ts_board):
    assert set(ts_board.files) == {"src/lots/lots.service.ts", "src/slug.ts"}
    assert ts_board.test_files == ["src/lots/lots.service.spec.ts"]


def test_ts_complexity(ts_board):
    m = ts_board.files["src/lots/lots.service.ts"].metrics
    assert m["cc_max"] > 10
    assert m["complex_functions"] == 1
    assert m["nesting"] >= 2
    assert 0 < m["mi"] < 100
    assert ts_board.files["src/slug.ts"].metrics["cc_max"] == 1


def test_ts_security(ts_board):
    rules = {f.rule for f in ts_board.files["src/lots/lots.service.ts"].findings if f.agent == "security"}
    assert "TS001" in rules
    assert ts_board.files["src/slug.ts"].metrics["security_score"] == 0


def test_ts_tests_mapping(ts_board):
    assert ts_board.files["src/lots/lots.service.ts"].metrics["has_test"] == 1
    assert ts_board.files["src/slug.ts"].metrics["has_test"] == 0


def test_ts_decision(ts_board):
    top = max(ts_board.files.values(), key=lambda r: r.risk)
    assert top.path == "src/lots/lots.service.ts"
    assert "security" in top.actions


def test_scan_typescript_rules():
    found = {code for code, *_ in scan_typescript("x = eval(a)\n// eval(b)\nhttps.request({ rejectUnauthorized: false })\ncreateHash('md5')\n")}
    assert found == {"TS001", "TS004", "TS010"}


def test_resolve_ts_imports():
    assert resolve_ts_imports("src/lots/lots.spec.ts", "import { A } from '../common/a';\nimport b from './b.js';\nimport x from 'lib';") == {"src/common/a", "src/lots/b"}


def test_halstead_volume_grows_with_code():
    assert halstead_volume("a = b + c") < halstead_volume("a = b + c; d = e * f - g / h")
