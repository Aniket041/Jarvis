# Order retry development benchmark

Implement retry-safe order submission across order_service.py and inventory.py. Preserve the submit(inventory, key, quantity) interface. For a new key, a positive integer quantity reserves stock and returns the remaining balance. Replaying the same request returns its original balance, even after later orders. A reused key with a different quantity raises ValueError. Insufficient stock or invalid quantity must leave stock and request history unchanged. An inventory instance owns its own history.

Before evaluation the development budgets are fixed at 5 seconds for 10,000 in-memory submissions inside the pinned Python Linux guest, with the existing 128 MiB process address-space limit and 30-second runner timeout. The timed loop includes equal counts of new orders and retries. All behavioral assertions and guest cleanup must pass. This visible exercise covers sequential requests. Concurrent requests, durable recovery, independent review and held-out qualification have separate gates.

Run scripts/check_order_retry_benchmark.py with the project Python environment. It validates the checker using the starter and a known correction in separate disposable guests. Use --candidate DIRECTORY to evaluate two replacement modules with the same checker.
The reviewed sample is in reviewed/. Run the candidate check against that directory, then repeat with --concurrency for overlapping submissions. See CONCURRENCY.md for the workload and budgets.
