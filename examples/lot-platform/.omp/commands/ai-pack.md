---
description: Bundle the team's skills, agents, commands and rules into a tarball to install them on another machine or project
---

1. `pnpm ai:check`; stop if it fails.
2. `pnpm ai:pack`.
3. Print the archive path, its contents (`tar -tzf dist/ai/lot-platform-omp.tar.gz | head -50`) and how to install it: copy `.omp/{skills,agents,commands,rules}` into `~/.omp/agent/` for every project, or the whole `.omp/` into another repository.
