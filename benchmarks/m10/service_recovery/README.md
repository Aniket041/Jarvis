# Reservation recovery exercise

Both services require a nonblank string key and a positive integer quantity. Invalid types, including booleans and floats equal to a saved quantity, must fail before reading a cached receipt or writing a pending order. Cancellation is inventory compensation. An existing order receipt records the original transaction, not current inventory status.

The order service submits one outstanding reservation to the inventory service over a subprocess JSON request/response interface. Each service owns a separate SQLite database. A commit to inventory may succeed while its acknowledgement is lost. The order service must retain the pending request, retry it after restart, and finish with exactly one debit and the same receipt. Conflicting retries must fail without changing stock. Cancellation after confirmation must compensate exactly once and retain unrelated reservations.

Acceptance budgets fixed before running: each subprocess must return within three seconds. The full scenario must fit the existing 30-second isolated runner deadline and 128 MiB per-process address-space cap. Use only disposable data. This is a development exercise for process interruption and compensating rollback; multi-file source rollback and independent qualification are separate checks.
