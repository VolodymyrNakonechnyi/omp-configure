---
name: pencil-design
description: How the Lot-Platform team works with Pencil design files through the pencil MCP server – where the .pen files are, which frames they contain, visual tokens, and the rules for editing them. Load before any Pencil tool call.
---

# Pencil design files

The `pencil` MCP server is declared in `.omp/mcp.json`; it needs the Pencil editor running (VS Code extension). If its tools are not available, change the builders in `scripts/design/` (`build_designs.py`, `app_designs.py` for client and admin) and run `pnpm design:build` instead of editing `.pen` JSON by hand. `client.pen` and `admin.pen` must match the tokens in `apps/*/src/index.css`.

## Files

| File                           | Frames                                                                                                             | Owner                                         |
| ------------------------------ | ------------------------------------------------------------------------------------------------------------------ | --------------------------------------------- |
| `docs/design/screens.pen`      | Early concept (light theme): Sign in · Lot catalogue · Lot page · Seller lot editor · Moderation queue             | `ui-designer`                                 |
| `docs/design/client.pen`       | Implemented client (dark tokens): Catalog · Lot page · Bid panel states · Sign in · Catalog mobile · Design tokens | `ui-designer`                                 |
| `docs/design/admin.pen`        | Implemented admin console: Moderation · Categories · Sign in · No access                                           | `ui-designer`                                 |
| `docs/design/architecture.pen` | Modules and queues · Lot state machine                                                                             | `architect` (through `ui-designer` if needed) |
| `docs/design/quality-map.pen`  | Quality risk board: one tile per module, grade, top actions                                                        | `quality-lead` → `ui-designer`                |

## Tokens

- Font Inter; titles 28–32, body 14–16.
- Status colours: draft `#9E9E9E`, pending `#F9A825`, published `#2E7D32`, reserved `#1565C0`, sold `#6A1B9A`, rejected / blocked `#C62828`, expired / cancelled `#616161`.
- Risk colours: critical `#B3261E`, high `#E8710A`, medium `#C9A400`, low `#2E7D32`.
- Background `#FFFFFF`, cards `#F5F7FA`, stroke `#D0D7DE`, primary `#1F6FEB`.

## Rules

- Read the current frame before changing it; keep ids stable so diffs stay small.
- One frame per screen, named exactly as in the table above.
- Screen content must follow `lot-domain`: the bid form is enabled only for `published` lots, shows the minimum next bid, and is hidden for the seller.
- After editing, export a PNG of the changed frame to `docs/design/export/` so reviewers without Pencil can see it.
