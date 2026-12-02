---
name: react-query-conventions
description: Conventions of the Lot-Platform web apps (apps/client, apps/admin) – TanStack Query keys and invalidation, the request() helper with Zod parsing, routing, auth gating, forms validated with @app/contracts schemas, styling tokens. Load before writing or reviewing React code in apps/client or apps/admin.
---

# React + TanStack Query conventions

## Data access

- All HTTP goes through `request(path, schema, init)` in `src/api.ts`: `credentials: 'include'`, JSON body, `ApiError(status, message)` on non-2xx, response parsed with a Zod schema from `@app/contracts`. Never call `fetch` in components.
- Every query and mutation lives in `src/queries.ts` as a hook (`useCatalog`, `useLot`, `usePlaceBid`, `useLots`, `useLotAction` …). Components import hooks, not `useQuery`.
- Query keys come from the key factory (`keys` in client, `adminKeys` in admin). Hierarchical keys (`['lots', 'catalog', categoryId]`) let one `invalidateQueries({ queryKey: keys.allCatalog })` refresh every filter.
- After a mutation: use the returned entity with `setQueryData` when the API returns it (bids return `LotDetails`), and invalidate the lists that show it.
- Live data polls: catalog every 30 s, lot page every 10 s (`refetchInterval`). Default `staleTime` 15 s.
- `useMe()` returns `null` for 401 in the client (anonymous is a normal state); the admin treats 401 as "show sign-in".

## Forms

- Validate with the same schema the API uses (`loginSchema`, `placeBidSchema`, `createCategorySchema`) via `safeParse`; map issue messages (`invalid_money`, `invalid_slug`) to human text in a `MESSAGES` record.
- Show server errors (`mutation.error.message`) next to the form, `role="alert"`.
- Money is a string from the API; format with `Intl.NumberFormat('uk-UA', { currency: 'UAH' })`; convert to number only for display or a client-side minimum hint – the server decides.

## Routing and layout

- client: `src/router.ts` (`usePath`, `navigate`, `linkTo`) and `src/Routes.tsx`; lot URLs are `/lots/<uuid>`.
- admin: one screen with sections; no router.
- Only one `<main>` per page – `Layout` owns it; pages render `<section>`.

## Styling

Tokens are CSS variables in `src/index.css` (`--bg`, `--text`, `--text-h`, `--border`, `--accent*`); app styles in `Client.css` / `Admin.css` with prefixes `shop-`, `lot-`, `admin-`. The Pencil frames in `docs/design/client.pen` and `admin.pen` use the same tokens (frame "Design tokens").

## Checks

`pnpm --filter ./apps/client typecheck lint build`, same for `./apps/admin`. oxlint rules that bite: `react(only-export-components)` (keep components out of `main.tsx`), `react(purity)` (no `Date.now()` in render – use helpers from `format.ts`).
