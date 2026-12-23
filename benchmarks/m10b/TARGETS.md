# SQLite pilot targets frozen 14 December 2026

These are internal development thresholds for a small local order ledger. They do not predict server capacity. Run three fresh temporary databases, WAL with FULL synchronization. Each run must pass separately.

* Seed 10 tenants with 100 orders each. Four concurrent connections each commit 250 single-payment transactions. Route 80% of writes to tenant 1 and distribute the rest among the other nine. Use a five-second lock timeout and no application retries.
* Require at least 100 committed transactions/second and nearest-rank p95 transaction latency at most 100 ms, including lock wait and commit. Measure from simultaneous worker release to last commit. No errors, duplicates, missing rows or incorrect amounts.
* After writers stop, take a SQLite backup. Restore into a new database and verify integrity, foreign keys, row counts, totals and a canonical payment SHA-256 against an independently generated manifest. Allow five seconds from opening the backup through verification. Allow zero lost transactions committed at snapshot time. Later writes are outside the snapshot guarantee.
* Future migration drill must keep write interruption below one second, preserve all acknowledged writes and recover within 30 seconds. This benchmark does not exercise migration or server failover.
