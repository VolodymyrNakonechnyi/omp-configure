# lot-platform example

The configuration used on lot-platform, an online auction (NestJS 12 + Drizzle + BullMQ API, React client and admin, OpenSpec). It is the template plus what only this project needs:

- skills `lot-domain` (lot lifecycle, bidding, money), `nestjs-conventions`, `react-query-conventions`, `pencil-design`, `ui-verification`;
- agents `ui-designer` and `frontend-engineer` (Pencil MCP, chrome-devtools);
- stream rules in `.omp/rules` (money as decimal, status through the State pattern, no hand validation in controllers, no fetch in components, no inline query keys, no skipped throttling);
- `/dev-*` and `/design-*` commands;
- `AGENTS.md`, `treeqa.yml`, `codeqa.yaml`.

Here the agents reference `lot-domain` and `nestjs-conventions` directly instead of the `project-*` stubs. Install with `install.sh <dir> --example lot-platform`.
