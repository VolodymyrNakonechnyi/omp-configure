---
name: lot-domain
description: Business rules of Lot-Platform auctions – lot statuses and allowed transitions, bidding rules, outbid notifications, roles. Load before reviewing, testing or designing anything that touches lots or bids.
---

# Lot domain

## Statuses and transitions

Implemented in `apps/api/src/lots/state/*.state.ts`, driven by `LotContext`. Any transition not listed throws `ConflictException`.

| From                     | Action   | To        | Who                        | Condition         |
| ------------------------ | -------- | --------- | -------------------------- | ----------------- |
| draft                    | submit   | pending   | seller, admin              | –                 |
| draft                    | cancel   | cancelled | seller, admin              | –                 |
| pending                  | approve  | published | admin (`AdminGuard`)       | –                 |
| pending                  | reject   | rejected  | admin                      | –                 |
| rejected                 | submit   | pending   | seller, admin              | after editing     |
| published                | placeBid | published | any user except the seller | see bidding rules |
| published                | reserve  | reserved  | system                     | –                 |
| published                | expire   | expired   | system                     | –                 |
| published                | block    | blocked   | admin                      | –                 |
| published                | cancel   | cancelled | seller, admin              | only without bids |
| blocked                  | unblock  | draft     | admin                      | –                 |
| reserved                 | sell     | sold      | system                     | –                 |
| sold, expired, cancelled | –        | –         | –                          | terminal          |

A lot created with `status != draft` is submitted right after insert (`LotsService.createLot`).

## Bidding rules (`LotsService.addBid`, `PublishedState.placeBid`)

1. Only a `published` lot accepts bids.
2. The seller cannot bid on own lot (`ForbiddenException`).
3. No bids after `endDate` (`ConflictException`); bidding before `startDate` must also be rejected.
4. First bid ≥ `startPrice`; next bids ≥ current leader + `minBidStep`.
5. Money is `numeric` in Postgres and a string in TypeScript; compare amounts as decimals.
6. The lot row is locked with `FOR UPDATE` for the whole check-and-insert; status and dates must be re-read inside that transaction.
7. When the leader changes to another user, the previous leader gets an outbid e-mail: `notifyOutbid` → `LotOutbidEvent` → `LotsQueueProducer` → queue `lots` → `LotsProcessor` (`notify-outbid` job) → `OutbidMail`.
8. A lot with bids cannot be cancelled or deleted.

## Roles

`ROLE.USER`, `ROLE.MODERATOR`, `ROLE.ADMIN` (`packages/shared/src/enums.ts`). Moderation endpoints (`approve`, `reject`, `block`, `unblock`) use `AdminGuard`; edit, submit, cancel and delete require seller-or-admin (`assertSellerOrAdmin`).

## Known open questions (verify before assuming)

- No scheduled job moves a `published` lot to `expired` or `reserved` when `endDate` passes; check `apps/api/src/lots/queue` before relying on it.
- `LotsController` is decorated with `@SkipThrottle()`, so bidding is not rate-limited.
- `AdminGuard` admits only `ROLE.ADMIN`; the `MODERATOR` role exists but cannot moderate lots.
- Rules 3 (start date), 5 (decimal compare) and 6 (status re-check inside the transaction) are the invariants most likely to be violated; test them first.
