# Slice 4b: EXPLAIN notes

Raw output (generated, never edited): [4b-explain-raw.md](4b-explain-raw.md). It has 14 `Execution Time` lines: 7 cases x 2 runs. Everything below is quoted from the second run of each case, so with and without are compared second run vs second run. Leading spaces are trimmed from the quoted lines; the text is unchanged.

Database: `flashsale_scratch`, about 100k seats and 50k bookings, ANALYZEd. "Without" means the scratch copies `seats_noidx` / `bookings_noidx` (no indexes at all) and `seats_pkonly` (primary key only). The real tables were never altered.

## Takeaway
- Q1 (all indexes vs none): Execution Time 0.359 ms vs 12.686 ms; first Buffers line `shared hit=17` vs `shared hit=1536`.
- Q2 (lock_seats): 0.056 ms with indexes, 0.052 ms with the primary key only, 9.211 ms with no index. The primary key alone gives the same plan as all indexes.
- Q3 (all indexes vs none): 0.068 ms vs 4.169 ms; `shared hit=7` vs `shared hit=576`.
- Every Seq Scan in the file is on a `*_noidx` scratch table. None is on a real table.
- Only one machine, one dataset, 2 runs per case. These are plan shapes and buffer counts, not a load test.

## Q1 list_seat_availability: all indexes vs none
No variant removes a single index here, so this shows "all indexes vs none" only. It does not show that any one index is needed.

With indexes (real `seats` + `bookings`):
```
Merge Left Join  (cost=0.71..1087.80 rows=499 width=27) (actual time=0.037..0.299 rows=500 loops=1)
Buffers: shared hit=17
-> Index Scan using uq_seats_show_id_id on seats  (cost=0.42..711.15 rows=499 width=34) (actual time=0.018..0.132 rows=500 loops=1)
-> Index Scan using uq_bookings_show_id_seat_id on bookings  (cost=0.29..374.77 rows=249 width=32) (actual time=0.016..0.053 rows=250 loops=1)
Execution Time: 0.359 ms
```
Without indexes (`seats_noidx` + `bookings_noidx`):
```
Sort  (cost=3438.37..3439.62 rows=499 width=27) (actual time=12.596..12.642 rows=500 loops=1)
Buffers: shared hit=1536
-> Seq Scan on seats_noidx seats  (cost=0.00..2210.00 rows=499 width=34) (actual time=4.278..7.836 rows=500 loops=1)
-> Seq Scan on bookings_noidx bookings  (cost=0.00..1201.00 rows=250 width=32) (actual time=2.141..4.450 rows=250 loops=1)
Execution Time: 12.686 ms
```

## Q2 lock_seats FOR UPDATE: three variants
With all indexes (real `seats`):
```
LockRows  (cost=0.29..16.95 rows=1 width=14) (actual time=0.028..0.034 rows=3 loops=1)
Buffers: shared hit=10
-> Index Scan using pk_seats on seats  (cost=0.29..16.94 rows=1 width=14) (actual time=0.019..0.023 rows=3 loops=1)
Execution Time: 0.056 ms
```
Primary key only (`seats_pkonly`, lacks `uq_seats_show_id_id`):
```
LockRows  (cost=0.29..16.95 rows=1 width=14) (actual time=0.026..0.034 rows=3 loops=1)
Buffers: shared hit=10
-> Index Scan using seats_pkonly_pkey on seats_pkonly seats  (cost=0.29..16.94 rows=1 width=14) (actual time=0.016..0.022 rows=3 loops=1)
Execution Time: 0.052 ms
```
No index (`seats_noidx`):
```
LockRows  (cost=2585.01..2585.03 rows=1 width=14) (actual time=9.182..9.188 rows=3 loops=1)
Buffers: shared hit=963
-> Seq Scan on seats_noidx seats  (cost=0.00..2585.00 rows=1 width=14) (actual time=5.030..9.134 rows=3 loops=1)
Execution Time: 9.211 ms
```
`uq_seats_show_id_id` does nothing for `lock_seats`: the plan with it and the plan without it both use the primary key. It is still required, though. It is the target of the composite foreign key `bookings (show_id, seat_id) -> seats (show_id, id)` (decision 003), so it is not a candidate for removal.

## Q3 find_booked_seat_ids: all indexes vs none
With indexes (real `bookings`):
```
Sort  (cost=16.92..16.93 rows=1 width=8) (actual time=0.028..0.030 rows=2 loops=1)
Buffers: shared hit=7
-> Index Only Scan using uq_bookings_show_id_seat_id on bookings  (cost=0.29..16.91 rows=1 width=8) (actual time=0.021..0.024 rows=2 loops=1)
Heap Fetches: 2
Execution Time: 0.068 ms
```
`Heap Fetches: 2` means the Index Only Scan still went to the table for both rows it returned. So it did not avoid the table here. I make no claim about why.

Without indexes (`bookings_noidx`):
```
Sort  (cost=1388.51..1388.52 rows=1 width=8) (actual time=4.151..4.152 rows=2 loops=1)
Buffers: shared hit=576
-> Seq Scan on bookings_noidx bookings  (cost=0.00..1388.50 rows=1 width=8) (actual time=2.498..4.145 rows=2 loops=1)
Execution Time: 4.169 ms
```

## What the Buffers lines really show
The quoted `Buffers:` line is the first one in each plan, which is the execution cost. The `Planning:` Buffers line is a different thing (planning cost) and is not used here. The rows were loaded just before the runs, so the first runs were not cold. Every execution Buffers line in the raw file is `shared hit` except one: Q2 `seats_pkonly`, first run, `Buffers: shared hit=8 read=2`. So the data was already in Postgres's cache, and the Buffers numbers measure how many pages each plan touched, not disk reads. The time gaps between with and without come from touching far fewer pages.

## Acceptance 4: is there a Seq Scan on a real table that an index would fix?
No. Nothing is added: no migration, model or test change.

Measured with EXPLAIN: Q1 `list_seat_availability`, Q2 `lock_seats`, Q3 `find_booked_seat_ids`. On the real tables all three use index scans (`uq_seats_show_id_id`, `uq_bookings_show_id_seat_id`, `pk_seats`). The Seq Scans exist only on the scratch copies without indexes.

Judged by reading the code, not EXPLAINed: `read_seat_versions` and `bump_seat_version` filter on `show_id` and `id` of `seats`; `insert_bookings` is an INSERT. I did not run EXPLAIN on these three, so this part is a reading of the code, not a measurement.

Not covered by either: the foreign key columns without indexes (progress.md open question 5). No query in `app/` filters on them today, so they stay deferred until one does.

## Test limitations found by break-it drills
- (a) Removing `FOR UPDATE` plus the 23505 mapping fails 5 tests every run, and the 100-user pessimistic test in 4 of 5 isolated runs. That test is timing-dependent: the connection pool starts cold, so the race is not forced. k6 is the real proof.
- (b) Removing the SAVEPOINT is caught only by `test_unique_constraint_is_the_final_guard`.
- (c) Shuffling seat order deadlocks the optimistic 30-user tests, but not on every seed or run.
