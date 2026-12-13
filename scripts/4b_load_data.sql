-- Slice 4b: bulk-load ~100k seats and ~50k bookings with generate_series.
-- Run ONLY against flashsale_scratch (see scripts/explain_4b.ps1).
-- Assumes the schema is migrated and the tables are empty.

INSERT INTO venues (name) VALUES ('Scratch Stadium');

INSERT INTO shows (venue_id, name, starts_at)
SELECT (SELECT id FROM venues LIMIT 1), 'Show ' || g, now() + make_interval(days => g)
FROM generate_series(1, 200) AS g;

-- 500 seats per show, inserted show by show so ids run 1..500 for show 1, 501..1000 for show 2, ...
INSERT INTO seats (show_id, seat_no, tier, price_paise)
SELECT s.id,
       'S' || n,
       CASE WHEN n <= 100 THEN 'platinum' WHEN n <= 300 THEN 'gold' ELSE 'silver' END,
       CASE WHEN n <= 100 THEN 500000 WHEN n <= 300 THEN 250000 ELSE 100000 END
FROM shows s
CROSS JOIN generate_series(1, 500) AS n
ORDER BY s.id, n;

-- Book every seat whose id is even: half of 100k = ~50k bookings.
INSERT INTO bookings (show_id, seat_id, user_id)
SELECT show_id, id, 'user-' || (id % 1000)
FROM seats
WHERE id % 2 = 0;

-- Scratch-only copies WITHOUT the indexes (never touches the real tables).
-- *_noidx: no primary key, no unique constraints, no indexes at all.
-- seats_pkonly: only the primary key on id (lacks uq_seats_show_id_id), to isolate that index.
CREATE TABLE seats_noidx AS SELECT * FROM seats;
CREATE TABLE bookings_noidx AS SELECT * FROM bookings;
CREATE TABLE seats_pkonly AS SELECT * FROM seats;
ALTER TABLE seats_pkonly ADD PRIMARY KEY (id);

ANALYZE;

SELECT 'shows' AS tbl, count(*) FROM shows
UNION ALL SELECT 'seats', count(*) FROM seats
UNION ALL SELECT 'bookings', count(*) FROM bookings
UNION ALL SELECT 'seats_noidx', count(*) FROM seats_noidx
UNION ALL SELECT 'bookings_noidx', count(*) FROM bookings_noidx
UNION ALL SELECT 'seats_pkonly', count(*) FROM seats_pkonly;
