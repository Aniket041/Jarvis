# SQLite pilot review, 14 December 2026

Run `python -m benchmarks.m10b.benchmark` from the project root. Each run creates and removes its own temporary databases. [Targets](TARGETS.md) were recorded before the first measurement.

| Run | Commits/s | p95 ms | Maximum ms | Restore and verify ms | Decision |
| --- | ---: | ---: | ---: | ---: | --- |
| 1 | 793.48 | 1.637 | 985.839 | 37.775 | Pass |
| 2 | 803.39 | 1.668 | 975.859 | 38.598 | Pass |
| 3 | 746.28 | 2.186 | 989.184 | 31.297 | Pass |

All three source databases and restored copies matched the generated manifest of 1,000 payments totaling 500,500 cents. SHA-256 of the canonical payment rows was `28f3fa65ae02b6e397371c0bbabcf54c9aa6baecb554e95e42ab1f2872a5e48a`. Integrity and foreign-key checks passed.

The maximum write took nearly a second in each run. The aggregate p95 hides occasional long waits with four writers. Measure per-writer latency and lock wait separately before choosing a queueing strategy. The snapshot was taken after writes stopped. Live migrations, continuous recovery and server authorization still need separate evidence.

## Follow-up on 14 December

The initial instrumented run showed 1,728.952 ms inside BEGIN IMMEDIATE for a writer whose longest transaction took 1,731.406 ms. The metric includes SQLite call overhead. To compare the final implementation, run the original command and then add `--queued` for a per-process FIFO. All six final runs met the original load and snapshot targets. Queue time counts toward transaction latency.

| Mode | Commits/s by run | p95 ms | Maximum ms | Longest lock acquisition ms |
| --- | --- | --- | --- | --- |
| Direct | 848.36, 832.84, 1199.89 | 3.622, 1.782, 1.227 | 658.311, 990.749, 660.160 | 657.146, 989.597, 658.915 |
| Queued | 777.14, 861.66, 819.91 | 7.015, 6.590, 6.538 | 10.933, 11.863, 10.244 | 0.720, 0.398, 0.505 |

The queue reduced extreme delays and raised p95. It only coordinates cooperating threads. Keep it optional for the pilot. The sequential runs do not control for host load.

Run `python -m benchmarks.m10b.migration` for the covering-index drill. A competing writer must observe SQLITE_BUSY during each transaction. It then waits for the lock and commits. Write time includes that first attempt through commit. Recovery runs from the rollback or commit decision through reopening and verifying the manifest, foreign keys, indexes and schema version.

| Case | Write ms | Verified ms | Payments |
| --- | ---: | ---: | ---: |
| Exception before upgrade commit | 8.087 | 36.309 | 1001 |
| Commit index and version | 18.079 | 46.291 | 1002 |
| Reverse committed change | 20.131 | 46.535 | 1003 |

All three met the 1-second write and 30-second recovery targets with zero missing acknowledged payments. This tests transactional DDL and exception recovery in a disposable SQLite database. Online column backfill, process failure during migration and server failover remain separate exercises.

## Interrupted column backfill, 14 December 2026

Run python -m benchmarks.m10b.backfill. The synthetic ledger assumes USD for every payment. An additive nullable column, an insert trigger for existing named-column clients and a partial index on missing values allow resumable updates. Clients using positional inserts without column names need an update before expansion. The nullable column remains in place for this pilot.

With 1,000 initial payments and a legacy write, a child committed three 100-row batches and exited abruptly during the fourth. On reopening, exactly 700 rows remained unfinished. Another legacy payment committed 19.705 ms after the child timestamp immediately before exit. All 1,002 payments matched the independent manifest after resume. A repeated pass touched zero rows. Integrity, references and USD values were verified in 39.207 ms total. The separate index upgrade and rollback drill passed again. This measures process failure on temporary SQLite, with no power loss or server failover simulation.
