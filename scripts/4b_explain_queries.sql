\set ON_ERROR_STOP on
\pset pager off
\echo ==== Q1 list_seat_availability - WITH indexes (real seats + bookings) - first run ====
EXPLAIN (ANALYZE, BUFFERS) SELECT seats.id, seats.seat_no, seats.tier, seats.price_paise, bookings.id IS NOT NULL AS booked FROM seats AS seats LEFT OUTER JOIN bookings AS bookings ON bookings.show_id = seats.show_id AND bookings.seat_id = seats.id WHERE seats.show_id = 100 ORDER BY seats.id;
\echo ==== Q1 list_seat_availability - WITH indexes (real seats + bookings) - second run ====
EXPLAIN (ANALYZE, BUFFERS) SELECT seats.id, seats.seat_no, seats.tier, seats.price_paise, bookings.id IS NOT NULL AS booked FROM seats AS seats LEFT OUTER JOIN bookings AS bookings ON bookings.show_id = seats.show_id AND bookings.seat_id = seats.id WHERE seats.show_id = 100 ORDER BY seats.id;
\echo ==== Q1 list_seat_availability - WITHOUT indexes (seats_noidx + bookings_noidx) - first run ====
EXPLAIN (ANALYZE, BUFFERS) SELECT seats.id, seats.seat_no, seats.tier, seats.price_paise, bookings.id IS NOT NULL AS booked FROM seats_noidx AS seats LEFT OUTER JOIN bookings_noidx AS bookings ON bookings.show_id = seats.show_id AND bookings.seat_id = seats.id WHERE seats.show_id = 100 ORDER BY seats.id;
\echo ==== Q1 list_seat_availability - WITHOUT indexes (seats_noidx + bookings_noidx) - second run ====
EXPLAIN (ANALYZE, BUFFERS) SELECT seats.id, seats.seat_no, seats.tier, seats.price_paise, bookings.id IS NOT NULL AS booked FROM seats_noidx AS seats LEFT OUTER JOIN bookings_noidx AS bookings ON bookings.show_id = seats.show_id AND bookings.seat_id = seats.id WHERE seats.show_id = 100 ORDER BY seats.id;
\echo ==== Q2 lock_seats FOR UPDATE - WITH indexes (real seats) - first run ====
BEGIN;
EXPLAIN (ANALYZE, BUFFERS) SELECT seats.id FROM seats AS seats WHERE seats.show_id = 100 AND seats.id = ANY ('{49501,49503,49505}'::bigint[]) ORDER BY seats.id FOR UPDATE;
ROLLBACK;
\echo ==== Q2 lock_seats FOR UPDATE - WITH indexes (real seats) - second run ====
BEGIN;
EXPLAIN (ANALYZE, BUFFERS) SELECT seats.id FROM seats AS seats WHERE seats.show_id = 100 AND seats.id = ANY ('{49501,49503,49505}'::bigint[]) ORDER BY seats.id FOR UPDATE;
ROLLBACK;
\echo ==== Q2 lock_seats FOR UPDATE - WITHOUT uq_seats_show_id_id (seats_pkonly: primary key only) - first run ====
BEGIN;
EXPLAIN (ANALYZE, BUFFERS) SELECT seats.id FROM seats_pkonly AS seats WHERE seats.show_id = 100 AND seats.id = ANY ('{49501,49503,49505}'::bigint[]) ORDER BY seats.id FOR UPDATE;
ROLLBACK;
\echo ==== Q2 lock_seats FOR UPDATE - WITHOUT uq_seats_show_id_id (seats_pkonly: primary key only) - second run ====
BEGIN;
EXPLAIN (ANALYZE, BUFFERS) SELECT seats.id FROM seats_pkonly AS seats WHERE seats.show_id = 100 AND seats.id = ANY ('{49501,49503,49505}'::bigint[]) ORDER BY seats.id FOR UPDATE;
ROLLBACK;
\echo ==== Q2 lock_seats FOR UPDATE - WITHOUT any index (seats_noidx) - first run ====
BEGIN;
EXPLAIN (ANALYZE, BUFFERS) SELECT seats.id FROM seats_noidx AS seats WHERE seats.show_id = 100 AND seats.id = ANY ('{49501,49503,49505}'::bigint[]) ORDER BY seats.id FOR UPDATE;
ROLLBACK;
\echo ==== Q2 lock_seats FOR UPDATE - WITHOUT any index (seats_noidx) - second run ====
BEGIN;
EXPLAIN (ANALYZE, BUFFERS) SELECT seats.id FROM seats_noidx AS seats WHERE seats.show_id = 100 AND seats.id = ANY ('{49501,49503,49505}'::bigint[]) ORDER BY seats.id FOR UPDATE;
ROLLBACK;
\echo ==== Q3 find_booked_seat_ids - WITH indexes (real bookings) - first run ====
EXPLAIN (ANALYZE, BUFFERS) SELECT bookings.seat_id FROM bookings AS bookings WHERE bookings.show_id = 100 AND bookings.seat_id = ANY ('{49501,49502,49504}'::bigint[]) ORDER BY bookings.seat_id;
\echo ==== Q3 find_booked_seat_ids - WITH indexes (real bookings) - second run ====
EXPLAIN (ANALYZE, BUFFERS) SELECT bookings.seat_id FROM bookings AS bookings WHERE bookings.show_id = 100 AND bookings.seat_id = ANY ('{49501,49502,49504}'::bigint[]) ORDER BY bookings.seat_id;
\echo ==== Q3 find_booked_seat_ids - WITHOUT indexes (bookings_noidx) - first run ====
EXPLAIN (ANALYZE, BUFFERS) SELECT bookings.seat_id FROM bookings_noidx AS bookings WHERE bookings.show_id = 100 AND bookings.seat_id = ANY ('{49501,49502,49504}'::bigint[]) ORDER BY bookings.seat_id;
\echo ==== Q3 find_booked_seat_ids - WITHOUT indexes (bookings_noidx) - second run ====
EXPLAIN (ANALYZE, BUFFERS) SELECT bookings.seat_id FROM bookings_noidx AS bookings WHERE bookings.show_id = 100 AND bookings.seat_id = ANY ('{49501,49502,49504}'::bigint[]) ORDER BY bookings.seat_id;
