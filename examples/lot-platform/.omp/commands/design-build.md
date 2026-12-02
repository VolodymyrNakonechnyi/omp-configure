---
description: Rebuild all Pencil designs (.pen) and PNG exports and list the frames that changed
argument-hint: '[architecture|screens|client|admin|quality-map]'
---

Run `python3 scripts/design/build_designs.py` (with `--only $ARGUMENTS` if given). Then `git status --short docs/design` and list the changed `.pen` files and PNG frames. Open the changed PNGs and describe what is different in one line each.
