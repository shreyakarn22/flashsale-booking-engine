# Slice 4b raw EXPLAIN output (generated, do not edit)

Command: `Get-Content -Raw scripts\4b_explain_queries.sql | docker compose exec -T postgres psql -U flashsale -d flashsale_scratch -X -f -`
Database: flashsale_scratch (about 100k seats, 50k bookings, ANALYZEd). Each statement is run twice. FOR UPDATE runs inside BEGIN ... ROLLBACK.

```
Pager usage is off.
==== Q1 list_seat_availability - WITH indexes (real seats + bookings) - first run ====
                                                                    QUERY PLAN
---------------------------------------------------------------------------------------------------------------------------------------------------
 Merge Left Join  (cost=0.71..1087.80 rows=499 width=27) (actual time=0.090..0.310 rows=500 loops=1)
   Merge Cond: (seats.id = bookings.seat_id)
   Buffers: shared hit=20
   ->  Index Scan using uq_seats_show_id_id on seats  (cost=0.42..711.15 rows=499 width=34) (actual time=0.042..0.147 rows=500 loops=1)
         Index Cond: (show_id = 100)
         Buffers: shared hit=14
   ->  Index Scan using uq_bookings_show_id_seat_id on bookings  (cost=0.29..374.77 rows=249 width=32) (actual time=0.045..0.076 rows=250 loops=1)
         Index Cond: (show_id = 100)
         Buffers: shared hit=6
 Planning:
   Buffers: shared hit=274
 Planning Time: 0.850 ms
 Execution Time: 0.419 ms
(13 rows)

==== Q1 list_seat_availability - WITH indexes (real seats + bookings) - second run ====
                                                                    QUERY PLAN
---------------------------------------------------------------------------------------------------------------------------------------------------
 Merge Left Join  (cost=0.71..1087.80 rows=499 width=27) (actual time=0.037..0.299 rows=500 loops=1)
   Merge Cond: (seats.id = bookings.seat_id)
   Buffers: shared hit=17
   ->  Index Scan using uq_seats_show_id_id on seats  (cost=0.42..711.15 rows=499 width=34) (actual time=0.018..0.132 rows=500 loops=1)
         Index Cond: (show_id = 100)
         Buffers: shared hit=11
   ->  Index Scan using uq_bookings_show_id_seat_id on bookings  (cost=0.29..374.77 rows=249 width=32) (actual time=0.016..0.053 rows=250 loops=1)
         Index Cond: (show_id = 100)
         Buffers: shared hit=6
 Planning:
   Buffers: shared hit=6
 Planning Time: 0.226 ms
 Execution Time: 0.359 ms
(13 rows)

==== Q1 list_seat_availability - WITHOUT indexes (seats_noidx + bookings_noidx) - first run ====
                                                                QUERY PLAN
-------------------------------------------------------------------------------------------------------------------------------------------
 Sort  (cost=3438.37..3439.62 rows=499 width=27) (actual time=15.004..15.039 rows=500 loops=1)
   Sort Key: seats.id
   Sort Method: quicksort  Memory: 56kB
   Buffers: shared hit=1536
   ->  Hash Left Join  (cost=1204.12..3416.01 rows=499 width=27) (actual time=10.034..14.902 rows=500 loops=1)
         Hash Cond: (seats.id = bookings.seat_id)
         Buffers: shared hit=1536
         ->  Seq Scan on seats_noidx seats  (cost=0.00..2210.00 rows=499 width=34) (actual time=4.327..9.080 rows=500 loops=1)
               Filter: (show_id = 100)
               Rows Removed by Filter: 99500
               Buffers: shared hit=960
         ->  Hash  (cost=1201.00..1201.00 rows=250 width=32) (actual time=5.686..5.688 rows=250 loops=1)
               Buckets: 1024  Batches: 1  Memory Usage: 24kB
               Buffers: shared hit=576
               ->  Seq Scan on bookings_noidx bookings  (cost=0.00..1201.00 rows=250 width=32) (actual time=2.983..5.585 rows=250 loops=1)
                     Filter: (show_id = 100)
                     Rows Removed by Filter: 49750
                     Buffers: shared hit=576
 Planning:
   Buffers: shared hit=28
 Planning Time: 0.336 ms
 Execution Time: 15.092 ms
(22 rows)

==== Q1 list_seat_availability - WITHOUT indexes (seats_noidx + bookings_noidx) - second run ====
                                                                QUERY PLAN
-------------------------------------------------------------------------------------------------------------------------------------------
 Sort  (cost=3438.37..3439.62 rows=499 width=27) (actual time=12.596..12.642 rows=500 loops=1)
   Sort Key: seats.id
   Sort Method: quicksort  Memory: 56kB
   Buffers: shared hit=1536
   ->  Hash Left Join  (cost=1204.12..3416.01 rows=499 width=27) (actual time=8.792..12.465 rows=500 loops=1)
         Hash Cond: (seats.id = bookings.seat_id)
         Buffers: shared hit=1536
         ->  Seq Scan on seats_noidx seats  (cost=0.00..2210.00 rows=499 width=34) (actual time=4.278..7.836 rows=500 loops=1)
               Filter: (show_id = 100)
               Rows Removed by Filter: 99500
               Buffers: shared hit=960
         ->  Hash  (cost=1201.00..1201.00 rows=250 width=32) (actual time=4.498..4.499 rows=250 loops=1)
               Buckets: 1024  Batches: 1  Memory Usage: 24kB
               Buffers: shared hit=576
               ->  Seq Scan on bookings_noidx bookings  (cost=0.00..1201.00 rows=250 width=32) (actual time=2.141..4.450 rows=250 loops=1)
                     Filter: (show_id = 100)
                     Rows Removed by Filter: 49750
                     Buffers: shared hit=576
 Planning Time: 0.125 ms
 Execution Time: 12.686 ms
(20 rows)

==== Q2 lock_seats FOR UPDATE - WITH indexes (real seats) - first run ====
BEGIN
                                                       QUERY PLAN
------------------------------------------------------------------------------------------------------------------------
 LockRows  (cost=0.29..16.95 rows=1 width=14) (actual time=0.033..0.040 rows=3 loops=1)
   Buffers: shared hit=13
   ->  Index Scan using pk_seats on seats  (cost=0.29..16.94 rows=1 width=14) (actual time=0.018..0.023 rows=3 loops=1)
         Index Cond: (id = ANY ('{49501,49503,49505}'::bigint[]))
         Filter: (show_id = 100)
         Buffers: shared hit=10
 Planning:
   Buffers: shared hit=3
 Planning Time: 0.106 ms
 Execution Time: 0.055 ms
(10 rows)

ROLLBACK
==== Q2 lock_seats FOR UPDATE - WITH indexes (real seats) - second run ====
BEGIN
                                                       QUERY PLAN
------------------------------------------------------------------------------------------------------------------------
 LockRows  (cost=0.29..16.95 rows=1 width=14) (actual time=0.028..0.034 rows=3 loops=1)
   Buffers: shared hit=10
   ->  Index Scan using pk_seats on seats  (cost=0.29..16.94 rows=1 width=14) (actual time=0.019..0.023 rows=3 loops=1)
         Index Cond: (id = ANY ('{49501,49503,49505}'::bigint[]))
         Filter: (show_id = 100)
         Buffers: shared hit=7
 Planning Time: 0.151 ms
 Execution Time: 0.056 ms
(8 rows)

ROLLBACK
==== Q2 lock_seats FOR UPDATE - WITHOUT uq_seats_show_id_id (seats_pkonly: primary key only) - first run ====
BEGIN
                                                                  QUERY PLAN
----------------------------------------------------------------------------------------------------------------------------------------------
 LockRows  (cost=0.29..16.95 rows=1 width=14) (actual time=0.102..0.108 rows=3 loops=1)
   Buffers: shared hit=8 read=2
   ->  Index Scan using seats_pkonly_pkey on seats_pkonly seats  (cost=0.29..16.94 rows=1 width=14) (actual time=0.093..0.097 rows=3 loops=1)
         Index Cond: (id = ANY ('{49501,49503,49505}'::bigint[]))
         Filter: (show_id = 100)
         Buffers: shared hit=5 read=2
 Planning:
   Buffers: shared hit=22
 Planning Time: 0.161 ms
 Execution Time: 0.124 ms
(10 rows)

ROLLBACK
==== Q2 lock_seats FOR UPDATE - WITHOUT uq_seats_show_id_id (seats_pkonly: primary key only) - second run ====
BEGIN
                                                                  QUERY PLAN
----------------------------------------------------------------------------------------------------------------------------------------------
 LockRows  (cost=0.29..16.95 rows=1 width=14) (actual time=0.026..0.034 rows=3 loops=1)
   Buffers: shared hit=10
   ->  Index Scan using seats_pkonly_pkey on seats_pkonly seats  (cost=0.29..16.94 rows=1 width=14) (actual time=0.016..0.022 rows=3 loops=1)
         Index Cond: (id = ANY ('{49501,49503,49505}'::bigint[]))
         Filter: (show_id = 100)
         Buffers: shared hit=7
 Planning Time: 0.076 ms
 Execution Time: 0.052 ms
(8 rows)

ROLLBACK
==== Q2 lock_seats FOR UPDATE - WITHOUT any index (seats_noidx) - first run ====
BEGIN
                                                        QUERY PLAN
---------------------------------------------------------------------------------------------------------------------------
 LockRows  (cost=2585.01..2585.03 rows=1 width=14) (actual time=9.840..9.852 rows=3 loops=1)
   Buffers: shared hit=963
   ->  Sort  (cost=2585.01..2585.02 rows=1 width=14) (actual time=9.712..9.714 rows=3 loops=1)
         Sort Key: id
         Sort Method: quicksort  Memory: 25kB
         Buffers: shared hit=960
         ->  Seq Scan on seats_noidx seats  (cost=0.00..2585.00 rows=1 width=14) (actual time=4.020..9.675 rows=3 loops=1)
               Filter: ((show_id = 100) AND (id = ANY ('{49501,49503,49505}'::bigint[])))
               Rows Removed by Filter: 99997
               Buffers: shared hit=960
 Planning Time: 0.068 ms
 Execution Time: 9.977 ms
(12 rows)

ROLLBACK
==== Q2 lock_seats FOR UPDATE - WITHOUT any index (seats_noidx) - second run ====
BEGIN
                                                        QUERY PLAN
---------------------------------------------------------------------------------------------------------------------------
 LockRows  (cost=2585.01..2585.03 rows=1 width=14) (actual time=9.182..9.188 rows=3 loops=1)
   Buffers: shared hit=963
   ->  Sort  (cost=2585.01..2585.02 rows=1 width=14) (actual time=9.143..9.145 rows=3 loops=1)
         Sort Key: id
         Sort Method: quicksort  Memory: 25kB
         Buffers: shared hit=960
         ->  Seq Scan on seats_noidx seats  (cost=0.00..2585.00 rows=1 width=14) (actual time=5.030..9.134 rows=3 loops=1)
               Filter: ((show_id = 100) AND (id = ANY ('{49501,49503,49505}'::bigint[])))
               Rows Removed by Filter: 99997
               Buffers: shared hit=960
 Planning Time: 0.074 ms
 Execution Time: 9.211 ms
(12 rows)

ROLLBACK
==== Q3 find_booked_seat_ids - WITH indexes (real bookings) - first run ====
                                                                    QUERY PLAN
--------------------------------------------------------------------------------------------------------------------------------------------------
 Sort  (cost=16.92..16.93 rows=1 width=8) (actual time=0.096..0.097 rows=2 loops=1)
   Sort Key: seat_id
   Sort Method: quicksort  Memory: 25kB
   Buffers: shared hit=7
   ->  Index Only Scan using uq_bookings_show_id_seat_id on bookings  (cost=0.29..16.91 rows=1 width=8) (actual time=0.083..0.090 rows=2 loops=1)
         Index Cond: ((show_id = 100) AND (seat_id = ANY ('{49501,49502,49504}'::bigint[])))
         Heap Fetches: 2
         Buffers: shared hit=7
 Planning Time: 0.092 ms
 Execution Time: 0.115 ms
(10 rows)

==== Q3 find_booked_seat_ids - WITH indexes (real bookings) - second run ====
                                                                    QUERY PLAN
--------------------------------------------------------------------------------------------------------------------------------------------------
 Sort  (cost=16.92..16.93 rows=1 width=8) (actual time=0.028..0.030 rows=2 loops=1)
   Sort Key: seat_id
   Sort Method: quicksort  Memory: 25kB
   Buffers: shared hit=7
   ->  Index Only Scan using uq_bookings_show_id_seat_id on bookings  (cost=0.29..16.91 rows=1 width=8) (actual time=0.021..0.024 rows=2 loops=1)
         Index Cond: ((show_id = 100) AND (seat_id = ANY ('{49501,49502,49504}'::bigint[])))
         Heap Fetches: 2
         Buffers: shared hit=7
 Planning Time: 0.115 ms
 Execution Time: 0.068 ms
(10 rows)

==== Q3 find_booked_seat_ids - WITHOUT indexes (bookings_noidx) - first run ====
                                                        QUERY PLAN
--------------------------------------------------------------------------------------------------------------------------
 Sort  (cost=1388.51..1388.52 rows=1 width=8) (actual time=4.936..4.937 rows=2 loops=1)
   Sort Key: seat_id
   Sort Method: quicksort  Memory: 25kB
   Buffers: shared hit=576
   ->  Seq Scan on bookings_noidx bookings  (cost=0.00..1388.50 rows=1 width=8) (actual time=2.556..4.927 rows=2 loops=1)
         Filter: ((show_id = 100) AND (seat_id = ANY ('{49501,49502,49504}'::bigint[])))
         Rows Removed by Filter: 49998
         Buffers: shared hit=576
 Planning Time: 0.058 ms
 Execution Time: 4.956 ms
(10 rows)

==== Q3 find_booked_seat_ids - WITHOUT indexes (bookings_noidx) - second run ====
                                                        QUERY PLAN
--------------------------------------------------------------------------------------------------------------------------
 Sort  (cost=1388.51..1388.52 rows=1 width=8) (actual time=4.151..4.152 rows=2 loops=1)
   Sort Key: seat_id
   Sort Method: quicksort  Memory: 25kB
   Buffers: shared hit=576
   ->  Seq Scan on bookings_noidx bookings  (cost=0.00..1388.50 rows=1 width=8) (actual time=2.498..4.145 rows=2 loops=1)
         Filter: ((show_id = 100) AND (seat_id = ANY ('{49501,49502,49504}'::bigint[])))
         Rows Removed by Filter: 49998
         Buffers: shared hit=576
 Planning Time: 0.058 ms
 Execution Time: 4.169 ms
(10 rows)

```
