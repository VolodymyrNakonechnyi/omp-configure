---
description: Money fields compared or added as JavaScript numbers in the API – compare decimals in SQL or with integer cents
condition:
  - 'Number\([^)]*\b(amount|startPrice|minBidStep|currentPrice|soldPrice|price)\b'
  - 'parseFloat\([^)]*\b(amount|startPrice|minBidStep|currentPrice|soldPrice|price)\b'
scope:
  - 'tool:edit(apps/api/**/*.ts)'
  - 'tool:write(apps/api/**/*.ts)'
---

Money is `numeric(12,2)` in Postgres and a string in TypeScript. `Number('22000.10') + Number('0.20')` loses precision and two bidders can tie on a float.

Compare in the database (`sql\`${bids.amount} >= ${lots.startPrice}\``) or convert to integer cents first:

```ts
const cents = (value: string) => BigInt(value.replace('.', ''));
if (cents(amount) < cents(minimum)) throw new ConflictException('bid_too_low');
```
