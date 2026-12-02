"""Thin wrappers over the git command line."""
from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

SEP = "\x1f"
START = "\x1e"


class GitError(RuntimeError):
    pass


def git(cwd: Path | str, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise GitError(f"git {' '.join(args)}: {result.stderr.strip()}")
    return result.stdout


def repo_slug(url: str) -> str:
    """'https://github.com/psf/requests(.git)' -> 'psf__requests'."""
    match = re.search(r"github\.com[/:]([^/]+)/([^/.]+)", url)
    if match:
        return f"{match.group(1)}__{match.group(2)}"
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", url.rstrip("/").split("/")[-1])


def clone(url: str, target: Path) -> Path:
    """Blobless clone: full commit and tree history, file contents fetched on checkout."""
    if (target / ".git").exists():
        git(target, "fetch", "--quiet", "origin")
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    git(target.parent, "clone", "--quiet", "--filter=blob:none", "--no-checkout", url, target.name)
    return target


def default_ref(repo: Path) -> str:
    try:
        return git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD").strip()
    except GitError:
        return "HEAD"


def commit_before(repo: Path, date: str, ref: str) -> str:
    sha = git(repo, "rev-list", "-1", "--first-parent", f"--before={date}", ref).strip()
    if not sha:
        raise GitError(f"no commit before {date}")
    return sha


def resolve(repo: Path, ref: str) -> str:
    """Commit of a branch, tag or sha; in a cache clone branches of the source live under origin/."""
    git(repo, "fetch", "--quiet", "origin")
    for candidate in (ref, f"origin/{ref}"):
        try:
            return git(repo, "rev-parse", "--verify", f"{candidate}^{{commit}}").strip()
        except GitError:
            continue
    raise ValueError(f"unknown ref {ref}")


def checkout(repo: Path, sha: str) -> None:
    git(repo, "checkout", "--quiet", "--force", "--detach", sha)


def commit_date(repo: Path, sha: str) -> str:
    return git(repo, "show", "-s", "--format=%cI", sha).strip()


@dataclass
class Commit:
    sha: str
    author: str
    timestamp: int
    subject: str
    files: list[str]


def log(repo: Path, ref: str, since: str | None = None, until: str | None = None) -> list[Commit]:
    """Non-merge commits with the files they touched (tree diffs only, no blobs needed)."""
    args = ["log", "--no-merges", "--no-renames", "--name-only", f"--format={START}%H{SEP}%an{SEP}%at{SEP}%s"]
    if since:
        args.append(f"--since={since}")
    if until:
        args.append(f"--until={until}")
    args.append(ref)
    commits = []
    for chunk in git(repo, *args).split(START)[1:]:
        header, _, body = chunk.partition("\n")
        sha, author, ts, subject = (header.split(SEP) + ["", "", "0", ""])[:4]
        files = [line.strip() for line in body.splitlines() if line.strip()]
        commits.append(Commit(sha, author, int(ts or 0), subject, files))
    return commits
