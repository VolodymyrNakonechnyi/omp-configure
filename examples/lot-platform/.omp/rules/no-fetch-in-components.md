---
description: fetch() inside a React component of the client or admin app – add a hook in src/queries.ts that uses request()
condition:
  - '\bfetch\('
scope:
  - 'tool:edit(apps/client/src/**/*.tsx)'
  - 'tool:write(apps/client/src/**/*.tsx)'
  - 'tool:edit(apps/admin/src/**/*.tsx)'
  - 'tool:write(apps/admin/src/**/*.tsx)'
---

Components do not talk HTTP. Add a hook to `src/queries.ts`:

```ts
export function useWatchlist() {
  return useQuery({
    queryKey: keys.watchlist,
    queryFn: () => request('/me/watchlist', lotSummariesSchema),
  });
}
```

`request()` sends the session cookie, parses the response with the shared Zod schema and throws `ApiError` with the status.
