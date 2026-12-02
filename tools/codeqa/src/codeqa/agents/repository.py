"""Repository agent: obtains the code (GitHub URL or local path) and lists source and test files."""
from __future__ import annotations

from pathlib import Path, PurePosixPath

from .. import gitutil
from ..languages import TS_TEST, language_of
from ..model import Blackboard
from .base import Agent


def is_test_file(path: str) -> bool:
    parts = PurePosixPath(path).parts
    name = parts[-1]
    return (
        any(p in ("tests", "test", "testing") for p in parts[:-1])
        or any(p == "__tests__" for p in parts[:-1])
        or name.startswith("test_")
        or name.endswith("_test.py")
        or name == "conftest.py"
        or bool(TS_TEST.search(name))
    )


class RepositoryAgent(Agent):
    name = "repository"

    def __init__(self, config, at: str | None = None, ref: str | None = None):
        super().__init__(config)
        self.at = at
        self.ref = ref

    def run(self, board: Blackboard) -> str:
        cfg = self.config["repository"]
        source = board.source
        remote = source.startswith(("http://", "https://", "git@"))
        local = Path(source).resolve() if not remote else None
        if remote or ((self.at or self.ref) and (local / ".git").exists()):
            slug = gitutil.repo_slug(source) if remote else f"local__{local.name}"
            repo = gitutil.clone(source if remote else str(local), Path(cfg["cache_dir"]) / slug)
        else:
            repo = local
        board.workdir = repo
        if (repo / ".git").exists():
            ref = gitutil.default_ref(repo) if repo != local else gitutil.git(repo, "rev-parse", "HEAD").strip()
            if self.ref:
                sha = gitutil.resolve(repo, self.ref)
            elif self.at:
                sha = gitutil.commit_before(repo, self.at, ref)
            else:
                sha = gitutil.git(repo, "rev-parse", ref).strip()
            if repo != local:
                gitutil.checkout(repo, sha)
            board.ref = ref
            board.snapshot = sha
            board.snapshot_date = gitutil.commit_date(repo, sha)
            listing = ["ls-files"] if repo != local else ["ls-files", "--cached", "--others", "--exclude-standard"]
            tracked = sorted(set(gitutil.git(repo, *listing).splitlines()))
        else:
            tracked = [str(p.relative_to(repo)).replace("\\", "/") for p in repo.rglob("*") if p.is_file()]
        exclude = set(cfg["exclude_dirs"])
        languages = set(cfg["languages"])
        sources, tests, skipped = [], [], 0
        for path in tracked:
            if language_of(path) not in languages or any(part in exclude for part in PurePosixPath(path).parts[:-1]):
                continue
            if not (repo / path).is_file():
                continue
            if (repo / path).stat().st_size > cfg["max_file_bytes"]:
                skipped += 1
                continue
            (tests if is_test_file(path) else sources).append(path)
        for path in sources:
            board.record(path)
        board.test_files = tests
        board.repo_metrics["source_files"] = len(sources)
        board.repo_metrics["test_files"] = len(tests)
        board.repo_metrics["skipped_large_files"] = skipped
        return f"{len(sources)} source files, {len(tests)} test files at {board.snapshot or 'working tree'}"
