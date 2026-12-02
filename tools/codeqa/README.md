# codeqa

Repository-level quality analysis for the agent team. Specialist agents (complexity, style, security, tests, duplication, change history) measure a repository; a decision agent combines their metrics into a risk score per file with actions (`refactor`, `tests`, `security`, `review`) and a grade A–E.

```bash
pip install -e tools/codeqa
codeqa analyze . --out .quality --top 20     # or: pnpm quality
pytest tools/codeqa/tests
```

Languages: Python (radon, ruff, bandit), TypeScript and JavaScript (tree-sitter), complexity for others through lizard.
