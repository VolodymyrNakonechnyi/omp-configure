---
description: Design a new screen or state for the client or admin app in Pencil, matching the implemented tokens
argument-hint: <client|admin> <screen description>
---

Screen: $ARGUMENTS

1. Load `pencil-design`. Read the tokens frame (`client.pen` → "Design tokens") and the closest existing frame.
2. If the Pencil editor is running, draw the frame through the `pencil` MCP server in `docs/design/<app>.pen`. Otherwise add a builder function to `scripts/design/app_designs.py` that uses the same helpers (`_input`, `_button`, `_chip`, `_card`, `_admin_shell`) and rebuild with `/design-build <app>`.
3. Show the exported PNG and list the API data each element needs (routes, schema fields from `@app/contracts`).
