---
name: project-conventions
description: Code conventions of this project – module layout, validation, error mapping, data access, tests and frontend data fetching. Load before writing or reviewing code.
---

# Project conventions

Fill this skill in for your project. Write rules an agent can check in a diff.

## Layout

Where modules, controllers, services, data access and shared contracts live.

## Validation and errors

Where request and response shapes are declared, how input is validated, how errors are mapped to responses.

## Data access and migrations

ORM, how migrations are generated, which paths are generated and must not be edited (also list them in `.omp/protected-paths.txt`).

## Tests

Test runner, where unit and e2e tests go, the command to run a single file. Test names quote OpenSpec scenario titles.

## Examples

`examples/lot-platform/.omp/skills/nestjs-conventions` and `react-query-conventions` in omp-configure.
