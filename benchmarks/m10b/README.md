# Disposable order ledger

Run python -m unittest discover -s tests -p test_database_pilot.py from the project root.
Tests use in-memory SQLite for schema checks and temporary databases for contention and recovery. Enable and verify foreign keys on each connection before starting transactions.

The relational design enforces customer and order references in the same tenant. Line numbers belong to one order. Each line snapshots a positive integer unit price in cents and quantity. Assume one currency for this pilot. Payments have a positive amount and a unique request key per tenant. Duplicate inserts fail. The record_payment helper returns the original order and amount on identical replay and rejects changed details. Call within BEGIN IMMEDIATE and acknowledge only after commit.

The two synthetic tenants reuse customer, order, line and payment IDs. Tenant 1 owes 1000 cents after two payments. Tenant 2 owes 300 cents and has an empty order. The report sums lines separately from payments to avoid multiplying rows. Composite keys and an order payment index support those lookups.

The query assumes a trusted tenant parameter. Foreign keys do not authorize reads or restrict arbitrary SQL. This pilot permits credits and has no production payment handling. Temporary file tests cover a second writer blocked until commit, replay and abrupt child exit between transactions. See [frozen targets](TARGETS.md) and [load and snapshot restore results](RESULTS.md). Server permissions and power loss remain unverified. See the [migration and recovery review](REVIEW.md).

## Local checks

Run from the repository root.

- python -m benchmarks.m10b.acceptance runs six groups of three disposable checks.
- python -m benchmarks.m10b.contracts runs both synthetic compound trials.
- python -m benchmarks.m10b.review checks saved results without inference.
- python -m benchmarks.m10b.playbook prints reviewed guidance for two recognized symptoms. Try "writer starvation and duplicate payment". The guide matches keywords and may miss negation or context. Never enter secrets.
- python -m benchmarks.m10b.evaluate and python -m benchmarks.m10b.triage replay the retired model trials with local Ollama. Replays cannot count as new qualification.
