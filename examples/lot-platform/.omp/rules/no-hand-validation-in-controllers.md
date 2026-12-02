---
description: Manual parsing or validation inside a NestJS controller – declare a Zod schema in @app/contracts and pass it to the decorator
condition:
  - '\.(safeParse|parse)\('
  - 'throw new BadRequestException'
scope:
  - 'tool:edit(apps/api/**/*.controller.ts)'
  - 'tool:write(apps/api/**/*.controller.ts)'
---

Controllers validate through decorators: `@Body({ schema: createLotSchema })`, `@Query({ schema: lotListQuerySchema })`, `@Param({ schema: lotIdParamSchema })`, and serialize with `@ZodSerializerDto(Dto)`. Put the schema in `packages/shared/src/schemas/**` so the client and admin validate forms with the same rules.
