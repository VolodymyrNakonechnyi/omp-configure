---
name: project-domain
description: Domain model and invariants of this project – entities, states and allowed transitions, money and time rules, who may do what. Load before writing, testing or reviewing business logic.
---

# Project domain

Fill this skill in for your project. Agents load it before touching business logic, so every line should be a checkable invariant.

## Entities

| Entity | Where | Notes |
| ------ | ----- | ----- |
|        |       |       |

## States and transitions

List every state, the allowed transitions and who may trigger each one. Say where transitions are implemented (one place) and how forbidden ones fail.

## Invariants

- money: type in the database and in code, how it is compared;
- ownership: who may change an entity, and that the acting user comes from the session, never from the request body;
- concurrency: which operations lock or compare-and-set.

## Example

`examples/lot-platform/.omp/skills/lot-domain/SKILL.md` in omp-configure.
