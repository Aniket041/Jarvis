# Concurrent order retry development check

Two callers submit the same order to one inventory while its reservation operation is in progress. Both callers must receive the original balance, and the stock must be charged exactly once. A concurrent retry with a different quantity must raise ValueError. Independent inventory instances must continue to accept orders while the first inventory is busy.

The check uses two threads and a controlled pause in the reservation operation. The second caller gets 250 ms to finish while the first reservation is paused. Each caller must finish within three seconds after release. The existing five-second sequential workload budget still applies to the corrected implementation. These are development checks for in-process threads.

The contention check uses four workers and 100 rounds per scenario. Each batch must finish within three seconds. Four concurrent retries of one key must agree on one receipt. Four distinct keys competing for two units must produce exactly two successful receipts, with balances 1 and 0. Replaying either success must return its original balance. Run under the existing 30-second deadline and 128 MiB address-space limit.
