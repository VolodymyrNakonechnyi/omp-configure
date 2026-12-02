---
description: Measure the branch with codeqa and summarise grade, riskiest files and recommended actions
argument-hint: '[path or --at YYYY-MM-DD]'
---

Load the `codeqa-analyze` skill, then run `scripts/quality/analyze.sh $ARGUMENTS`.

Report: grade and quality index, the 10 riskiest files with risk level and actions, modules without tests, and every security finding with file:line. Rebuild the risk board with `python3 scripts/design/build_designs.py --only quality-map` and mention `docs/design/export/quality-map__quality-risk-board.png`.
