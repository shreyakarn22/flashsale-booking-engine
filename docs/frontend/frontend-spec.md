# Frontend spec (final design, v2.1)

## v2.1 changes (match what Block C0 built)

- Lower/upper is called **level** everywhere in the API. **tier** is the price band and is not shown in the UI.
- Blocks have **5 rows (A-E)** of different lengths from the API (7-10 seats) and **no middle aisle**. The seat layout and the best-view search use the row lengths from data (centre index `(n-1)/2`), not 8 rows x 16.
- The all-in price is `price_paise + fee_paise` from the API. The frontend never computes the fee itself.
- The waiting-room admit rate comes from `GET /shows/{id}/queue/stats` (`admit_per_second`), never a fixed 50. ETA = `ceil(position / admit_per_second)`.
- `view_score` and `restricted_view` come from the API. The "best view" star marks the top 15% of non-restricted scores in a block.
- Show status values are `queue | on_sale | filling_fast | opens_at | sold_out`; `waiting_count` is null unless the waiting room is on.
- The seat map response shape is `{ holds_known, seats[] }`.

Source of truth for the frontend of the flash-sale booking engine. The visual reference is the four prototype files in `docs/frontend/design/` (`Matches.dc.html`, `Match.dc.html`, `Queue.dc.html`, `Booking.dc.html`). They use a canvas runtime that is not in the repo, so they cannot be opened in a browser: read their inline styles, copy and `<script>` logic as the reference for layout, wording, geometry and behaviour.

Prototype data (fixtures, prices, stand names, fee) is sample data. The real app reads everything from the API.

## 1. Goal

A dark, modern, fully interactive ticketing frontend for a high-demand IPL-style sale that shows off the engine: honest waiting room, live seat map, atomic holds with a countdown, conflict recovery, idempotent payment retry, QR ticket. Every interaction maps to a real backend feature.

## 2. Stack

- Next.js (App Router) + TypeScript strict + Tailwind, in `frontend/`.
- Fonts via `next/font`: Space Grotesk (500/600/700) for headings and numbers, Inter (400–700) for text.
- TanStack Query for server state. Types generated with `openapi-typescript` from `docs/frontend/openapi.json` (checked in, regenerated after every backend block).
- Vitest + React Testing Library for units; Playwright for end-to-end (D3).
- `qrcode` (or similar, pre-approve in D3) for the ticket QR.
- Dev proxy: Next.js rewrites `/api/:path*` → `${BACKEND_URL}` (default `http://127.0.0.1:8000`). No backend CORS change.
- Money is integer paise everywhere; format with `Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 })`.

## 3. Identity and idempotency

- Per-browser `user_id` = `u-` + 8 random chars, stored in localStorage.
- Every write sends `Idempotency-Key: crypto.randomUUID()`. A retry of the same action reuses the same key (keep it in sessionStorage per action until it succeeds or is abandoned). The payment retry after a failure MUST reuse the payment's key.

## 4. Design tokens (dark, Material-style)

| Token | Hex | Use |
|---|---|---|
| bg | `#0F1115` | page |
| surface-1 | `#171A21` | cards |
| surface-2 | `#1E222B` | inner panels, chips |
| surface-3 | `#262B36` | sticky bars, popovers |
| header | `#13161C` | top bar |
| border | `#262B36` / strong `#2E3440` | |
| text | `#ECEEF2` | never pure white |
| text-muted | `#A3A9B6` | ≥4.5:1 on bg |
| text-faint | `#7D8494` | labels only, ≥12px |
| accent | `#A99BFF` (text on it `#0F1115`) | primary buttons, your seats, focus ring |
| accent-soft | `#2A2440` / text `#C9C0FF` | selected chips, badges |
| success | `#5BD49A` (bg `#17302A`) | live, confirmed, best view |
| warning | `#F2C46B` (bg `#3A2F1A`) | held by others, timer < 2:00, filling fast |
| danger | `#FF8A80` (bg `#3A1F22`) | timer < 1:00, errors, restricted view |
| grass | `#1C4632` / stripe `#205239` / line `#3A7A58` | ground |
| pitch | `#CDB98F` | pitch strip |

Price-band colours (stadium blocks, price chips): `#5B8DEF`, `#4FB3A9`, `#C78BE0`, `#E8906F`, `#E8C27A`, assigned by ascending price. Sold-out block `#2A2F3A`.

Radii: card 18–20, inner panel 14, button 12–14, chip 999, seat `7 7 4 4`. Touch targets ≥ 44 px. Focus ring: 2 px accent, 2 px offset. Motion: 150–350 ms ease; respect `prefers-reduced-motion` (disable pulses, pop, slide).

## 5. Screens and routes

| Route | Screen | Prototype file |
|---|---|---|
| `/` | Matches | `Matches.dc.html` |
| `/matches/[id]` | Match page | `Match.dc.html` |
| `/matches/[id]/queue` | Waiting room | `Queue.dc.html` |
| `/matches/[id]/book` | Stadium → block → hold | `Booking.dc.html` (steps stadium, stand) |
| `/matches/[id]/pay` | Payment | `Booking.dc.html` (step pay) |
| `/bookings/[id]` | Ticket / confirmation | `Booking.dc.html` (step done) |

Shared header: wordmark `flash` + accent `sale`; on booking routes a 4-step stepper (Queue → Seats → Pay → Ticket; done steps show ✓).

### 5.1 Matches (`/`)
- Title "Upcoming matches", line "All prices include booking fees. Up to 6 tickets per person."
- City chips (All cities + cities from data) and a date strip (Any + next days with matches); both filter, with a live count ("4 matches"). Empty state copy: "No matches for this city and date. Try another date."
- Match card: status badge, date/time, two team badges (team short code on team colour), title, venue, city, "All-in from ₹X", action.
- Status → badge + action: `queue` "Queue live · N waiting" + Join queue; `filling_fast` + Book tickets; `on_sale` + Book tickets; `opens_at` "Opens 6:00 PM today" + Notify me toggle (client-only in v1); `sold_out` + disabled "Sold out".

### 5.2 Match page (`/matches/[id]`)
- Hero: team badges, title, venue · date · time, demand pill when the waiting room is on.
- Left card "Stands and prices": price chips (All + each price, with price-band dot) filter the stadium; the Stadium map (§6) in preview mode (hover/focus shows block info, no click-through); info strip; note "Best views are straight behind the bowler's arm…".
- Right: waiting-room card (fans in line, admit-rate explanation, "Your place is fixed…", primary Join queue or Book tickets, "N of 500 seats left"); "Before you book" rules card (limit 6, 5-minute hold, fee included, non-refundable, QR in My bookings).

### 5.3 Waiting room (`/matches/[id]/queue`)
- Join on load (POST queue join, idempotent), then poll position every 1 s (SSE later).
- Waiting state: "You're in line" pulse, "Keep this page open", position (big), estimated wait = ceil(position / admit_per_second) seconds, with `admit_per_second` from `GET /shows/{id}/queue/stats` formatted "N s" / "M min S s", progress bar from the starting position, seats left now, people behind you, copy about the 10-minute selection window and being told here (not at checkout) if seats run out.
- Turn state: "It's your turn", window countdown, seats left, Choose seats → `/book`.
- Sold-out state (new in real app): "All seats are taken", link back to matches.

### 5.4 Booking: stadium step
- Left: "Pick a block" + Stadium map (§6) in interactive mode; info strip below the map; legend of price bands + Sold out.
- Right top card: "How many sitting together?" chips 1–6 (default 2) with helper "Used for Best view and to dim blocks without that many seats side by side. You can still pick any 1–6 seats."; "Budget per ticket (all-in)" chips; primary "Find the best view for N"; helper about the view score.
- Right list: blocks with seats left, sorted by view score: price-band swatch, name, badge (N left / filling fast / No N together), ★ score, price. Clicking opens the block.
- Block dimmed (opacity .28) when sold out, outside the budget, or without N free side-by-side seats.

### 5.5 Booking: block (stand) step
- Header: back, block name, "₹X all-in · N seats left · straight behind the bowler's arm | angled view", button "Best view for N here".
- Legend: Free · Held · Sold · Yours · ★ Best view · Restricted view; switch "Highlight best views" (default on).
- Seat layout (§7): curved rows around the ground; hover/focus line "Row F · Seat 7 · View 94/100 · ★ Best view in this block".
- Right: mini-map with the current block highlighted, "View N/100", Change block.
- Right selection card (before hold): "Your seats", empty helper, removable chips with price, "N seats · up to 6", total, button "Hold N seats for 5 min" (enabled with ≥1 seat; spinner "Holding seats…").
- Right **Held for you** card (after hold; also on the pay step): label + big timer (accent; amber < 2:00, red < 1:00), 6 px progress bar, chips with price (× releases that seat), block name, "N of 6 seats" + total, Pay ₹X (stand step only), Release seats.

### 5.6 Payment (`/matches/[id]/pay`)
- Failure banner (role=alert) when the last attempt failed: "Payment didn't go through. You haven't been charged. Your seats are still held for M:SS. Retrying uses the same payment reference, so you can't be charged twice."
- Card: back to seats, "Pay for your tickets", payment method radios (UPI, Card, Net banking; mock), breakdown (N × ticket, Booking fee, Total), Pay ₹X / Processing… / Retry ₹X.
- Dev-only checkbox "Demo: make this payment fail" (hidden in production builds) drives the mock gateway's failure mode.
- Right: Held for you card (no Pay button).
- Hold expiry on any booking screen: return to the block step, clear selection, toast "Your 5-minute hold ended, so the seats went back on sale."

### 5.7 Ticket (`/bookings/[id]`)
- Success pop, "You're going!", "Booking confirmed. Show this QR code at the gate."
- Ticket card: teams, title, date, block, seats, paid, booking ID; QR panel (light background) encoding the booking ID; Add to calendar (.ics download), Back to matches.

## 6. Stadium map component

One SVG component used on the match page (preview) and booking (interactive), plus a mini variant. Geometry from a per-venue layout config in `frontend/src/venues/<layout_key>.ts` (keyed by `block_code`, e.g. `N.L`; stand angles, level radii); prices, seats left and view scores come from the API.

- viewBox `0 0 720 520`, centre (360, 260). Shell ellipse rx 350 ry 254; concourse ring; 4 floodlights at −140°, −40°, 40°, 140°.
- Blocks: 6 stands centred at −90°, −30°, 30°, 90°, 150°, 210° (half-width 27°, so aisle gaps), each with lower level (inner 205×148 → outer 258×186) and upper level (266×192 → 330×238): an elliptical ring segment path plus 3 thin row arcs; upper level shows the stand name, lower level of straight stands shows "LOWER".
- Ground: grass ellipse 195×140 with vertical mowing stripes (clipPath), boundary rope 183×130, dashed 30-yard circle 104×76, pitch 16×68 with creases, sight screens at both ends.
- Interactive mode: each block is a focusable link/button; hover/focus updates the info strip (name, angle, view score, seats left, price); click opens the block. Selected/hovered block gets a 2.5 px `#ECEEF2` stroke.
- Accessibility: every block has an aria-label "North Pavilion · Lower, ₹7,645, view 96 out of 100, 42 left". The list beside the map is the keyboard-friendly equivalent.

## 7. Seat layout component

- Container 640 × 392 (scroll horizontally on narrow screens). Ground drawn as a circle centre (320, −560) r 600 with boundary line; straight stands also show the pitch end and sight screen; label "GROUND" or "PITCH STRAIGHT AHEAD".
- Rows A-E (r = 0 nearest the ground) at radius R = 640 + 36·r; row r has n seats from the API (7-10), with no aisle; seat k at angle φ = (k − (n−1)/2)·34/R; position (320 + R·sin φ, R·cos φ − 560); each seat rotated by −φ so it faces the ground. Row label at the left end of each row.
- Seat: 26×24, radius `7 7 4 4`, a seat-back bar under it (`::after`, currentColor). Number inside free seats; ✓ inside yours.
- States (shape AND colour, readable in greyscale):
  - Free: transparent, 1.5 px `#8A92A3` outline, grey number.
  - Best view (free, top 15 % of non-restricted scores in that block, when the switch is on): green outline `#5BD49A`, tint `rgba(91,212,154,.16)`, ★.
  - Restricted view: dashed `#FF8A80` outline. Selectable, never suggested.
  - Held by others: amber diagonal stripes, `not-allowed` cursor.
  - Sold: solid `#2A2F3A`.
  - Yours: solid accent with ✓; glow ring once held.
  - Just changed (live): 3 px amber ring for one update.
- Selection: tap toggles; max 6 per booking (toast "You can hold up to 6 seats per booking."). Tapping a taken seat suggests the nearest free seat in the same row with a toast action "Take F8".
- A seat you selected (not yet held) taken by someone else: remove it, toast "Someone just took F7. F8 next to it is free." with action "Take F8".

## 8. Best view

- Each seat has `view_score` 0–100 and `restricted_view` from the API (computed by the backend; the frontend only reads them).
- "Best view for N" (stadium): among blocks in the budget, find N adjacent free non-restricted seats in one row (rows have no aisle) with the highest average score; open that block with those seats selected (not held) and toast "Best view for 2: North Pavilion · Lower, E7–8 · view 96/100".
- "Best view for N here": the same within the current block. If none: toast with advice.
- Computed client-side from the seat map in v1.

## 9. Live updates and truthfulness

- Seat map polled every 3 s in D1/D2 (status text "Updating every 3 s"); SSE in D3 ("Live").
- When `holds_known` is false, show a warning strip "Seat holds temporarily unavailable" and never claim held seats are free.
- Never show a number that isn't from the API or computed from it.

## 10. API mapping

| Screen need | Endpoint | When live |
|---|---|---|
| Matches list, filters, status, price range | `GET /shows` (+ city, date) | C0 |
| Match detail, blocks summary | `GET /shows/{id}` | C0 |
| Seat map with block/row/seat/view/state | `GET /shows/{id}/seats` | C0 |
| Queue join, position, stats | `POST /shows/{id}/queue`, `GET .../queue/{user_id}`, `GET .../queue/stats` | B (+ stats in C0) |
| Hold, release | `POST /holds`, `DELETE /holds/{token}` | B |
| Pay, payment result | mock gateway + webhook (Block C); client polls payment/booking status | C |
| Ticket | `GET /bookings/{id}` | 5 / C |

Each API group has live and mock implementations behind one interface; `NEXT_PUBLIC_LIVE_GROUPS` (comma list) picks live ones. Mocks follow the same rules as the backend (limit 6, 5-minute TTL, all-or-nothing hold, 409 with taken seat ids).

## 11. Error and edge states (all required)

409 seat taken on hold (show which seats, suggest neighbours); 410 hold expired; 429 rate limited ("Too many tries. Try again in N s" from Retry-After); 503 holds unavailable; queue not admitted (redirect to queue); sold out while waiting; network offline banner; payment failed (banner + retry with same key); payment pending (keep polling, never double-charge); empty filters.

## 12. Build blocks

- **D1** Scaffold, tokens, fonts, header/stepper, API layer (live + mock) with generated types, `user_id` and idempotency helpers, Matches screen and Match page (stadium preview) on live data, `.env.example`. Unit tests: price formatting, filters, status → badge mapping, stadium geometry (path for a known block).
- **D2** Waiting room (live Block B queue), booking stadium step, block step with curved seat layout, selection rules, best view, live hold/release with the Held for you card and expiry, conflict toasts. Unit tests: best-view search, top-15 % cut, seat state mapping, selection limit, timer colours.
- **D3** Payment + failure/retry path (Block C), ticket page with real QR and .ics, SSE live updates, Playwright happy path + conflict + payment-failure + expiry.
- **D4** Mobile layouts (seat layout scroll/zoom, bottom sheet for the held card), keyboard navigation in the seat layout (arrow keys), reduced motion, accessibility pass (axe), loading skeletons, polish.

## 13. Definition of done (per block)

`npm run lint`, `npx tsc --noEmit`, `npm test`, `npm run build` all pass; screens match the prototype; no invented numbers; three break-it drills on core logic reported; notes in `docs/frontend/progress.md`.
