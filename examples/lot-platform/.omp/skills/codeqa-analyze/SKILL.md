---
name: codeqa-analyze
description: Measure code quality of Lot-Platform with the codeqa multi-agent analyzer (complexity, style, security, tests, duplication, change history, risk per file, quality grade A–E). Use at the start of every quality run, before deciding what to fix, and to compare the branch with main.
---

# codeqa: measuring the repository

codeqa runs its own analysis agents (repository, complexity via lizard, style via oxlint, security rules TS001–TS010, tests, duplication, git history) and a decision agent that ranks files by risk and proposes actions.

## Run

In oh-my-pi call the `codeqa_analyze` tool (`.omp/tools/codeqa`): it runs the script below and returns the grade, the riskiest files, security findings and untested modules. Use the script directly for a snapshot of `main`:

```bash
scripts/quality/analyze.sh            # working tree → .quality/report.{json,md,html}
scripts/quality/analyze.sh .quality/main --at "$(git log -1 --format=%cI main)"   # state of main for comparison
```

The script uses `codeqa` from `PATH`, or `CODEQA_HOME` (a checkout of codeqa with its `.venv`). If neither exists, stop and tell the user how to install it; do not guess the results.

## Read the result

`.quality/report.json`:

- `repo_metrics.grade`, `repo_metrics.quality_index` (0–100) and the components `q_maintainability`, `q_simplicity`, `q_tests`, `q_style`, `q_security`, `q_duplication`;
- `files[]` sorted by `risk` (0–1) with `risk_level` (`critical`, `high`, `medium`, `low`), `actions` (`security`, `refactor`, `tests`, `review`, `dedupe`, `lint`), `metrics` (`sloc`, `cc_max`, `mi`, `commits`, `authors`, `prior_bugfixes`, `has_test`, `dup_ratio`, `security_score`) and `findings` with file:line;
- `recommendations[]` grouped by action, highest priority first.

`.quality/report.md` is the same in a form ready for a PR comment.

## How to use it

- Treat risk as a ranking, not as proof of a bug: it says where to look first.
- An action is justified by its metrics and findings; quote them when you delegate or report.
- For a branch, compare the touched files with `.quality/main`: a file whose risk level rose deserves review.
- Budget measured in lines rather than files: add `--budget lines`.
