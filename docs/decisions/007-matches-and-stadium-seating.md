# 007: Matches and stadium seating (DRAFT)

Status: draft written by Claude. Rewrite it in your own words.

## Context

The new frontend needs several matches in several cities, and seats that know where they are in a stadium and how good the view is. The API had one flat show with seats A1 to J50.

## Decisions

1. **Additive schema.** Every new column is nullable or has a server default, so old inserts, old rows and old tests keep working. Old flat seats have NULL in the stadium columns, and a UNIQUE ignores NULLs, so they never collide.
2. **`level` is not `tier`.** `seats.tier` already means the price band (platinum, gold, silver) and the API and tests use it. Lower or upper is a new column `level` and is called `level` everywhere in the API. Alternative: rename `tier`; that would break the existing seat map.
3. **Layout.** 6 stands x lower/upper = 12 blocks, 5 rows (A to E), rows get longer going away from the ground, no aisle inside a block (the gaps between blocks are the aisles). Angled blocks 7+8+8+9+10 = 42 seats, straight blocks (North Pavilion, South Stand) 7+8+8+9+9 = 41. 8 x 42 + 4 x 41 = 500. Every match uses the same layout and one shared `layout_key`.
4. **View score** (frontend spec section 8): `stand view x 20 + row adjustment - 0.6 x seats from the row centre`, rounded half up, clamped 0 to 100. Row adjustments: lower [-6, -3, 0, 2, 2], upper [3, 2, 1, 0, -1]. Restricted view: lower tier of a straight stand, row A, within 2.5 seats of the row centre; those lose 35 more points. Done in integer tenths, because 0.6 x 2.5 is not exact in floating point and a half point must round up (JavaScript Math.round), not to even (Python round). The score is computed once by the seed and stored.
5. **Booking fee.** `BOOKING_FEE_BPS`, default 1000 (10%). Per seat: `(price x bps + 5000) // 10000`, integer paise, half up. Per seat, not per order, so n seats cost exactly n x (price + fee). Display only in this block; Block C charges it.
6. **Status** (first rule that fits): sale not open yet = `opens_at`; no seats left = `sold_out`; waiting room on = `queue`; 20% or fewer seats left = `filling_fast`; else `on_sale`. `seats_left` does not subtract holds, which live in Redis (as `seats_available` always did).
7. **Date filter** is a calendar day in India (Asia/Kolkata), because every venue is there and a UTC day would put a 1 AM IST match on the wrong date.
8. **Waiting room required** = `WAITING_ROOM_REQUIRED` or the show's `waiting_room_enabled`. The show flag is read only when the global setting is off.
9. **`waiting_count`** comes from Redis and is null when the show has no waiting room or Redis cannot be read; the page never shows a guessed number.

## Seed and dev data

The seed creates 3 venues and 6 matches (get-or-create by name, so a second run changes nothing). Prices come from the prototype table for Mumbai, 120% for Bengaluru and 90% for Chennai. The old flat "IPL final" show is not converted; reset the dev database once (see docs/progress.md).

## Consequences

- Tests changed: the two exact field-set assertions in `test_api_reads.py` became "old fields are a subset", and the seed tests were rewritten for `seed_matches`.
- Everything about a seat's view is computed at seed time; changing the formula means re-seeding.
- "Opens later" is `now + 6 hours` at the first seed run.
