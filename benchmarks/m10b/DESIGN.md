# Database review scope and decisions

This is a Windows SQLite staging portfolio. The workload is one local
service, ten storefronts, four concurrent writers, a 1,000-payment burst
and a 50,000-payment reporting window. There is no production data path.

## Transaction and reporting design

Store customers once per tenant. Composite foreign keys keep each order,
line and receipt inside its parent tenant. Use integer cents and a single
USD denomination. Capture the unit price at sale because later catalog
changes must leave historical orders intact. A negative balance is credit.
The scoped payment request key identifies a retry. Compare both order and
amount before returning the original result. Reject conflicting reuse.

A relational store enforces these references at commit. A document per
order would duplicate customer data and complicate cross-order request
uniqueness. The external commit journal in the recovery drill supplies
replay without making the service depend on a full event projection.
Calculate balances from separate child sums to avoid multiplication.
Use a covering index for recurring reports. It stores cents twice and
costs writes. The write benchmark uses the base schema, so its capacity
cannot be attributed to the extra index. A warehouse or materialized
rollup would add refresh delay and reconciliation for little benefit
against the measured local reporting budget.

Use a short WAL snapshot for multi-query statements. Readers observe the
committed state at their first read. Avoid a stale lock upgrade by starting
writes with BEGIN IMMEDIATE. On BUSY_SNAPSHOT roll back, reread and recompute.
The single writer serializes conflicting updates. There is no multi-row
lock cycle to resolve here. Never wait on another application lock inside
a transaction. FIFO reduces starvation among threads in one process only.
Bound waits and propagate cancellation. Re-evaluate a server database if
writers span machines, writer queues exceed budget or automatic failover
becomes required. Partitioning one local file cannot remove writer contention.
No replication, always-on service or server failover was tested.

## Access and lifecycle

Only trusted host code constructs Ledger with an authenticated tenant and
role. Requests supply neither. Readers receive scoped reports, cashiers
may also post, and deployment and recovery use separate trusted connections.
Never expose Python objects, arbitrary SQL, file handles or the database file
to clients. File access bypasses this boundary. A server deployment would
need its own role and row-policy tests before use.

The staging harness needs no passwords or keys. It deletes temporary data on
normal exit and retains synthetic metrics and responses. For real deployment,
require restricted service storage, volume and backup encryption with
separately access-controlled, versioned keys in an OS-managed vault. Rotate
keys with restore verification before retiring old versions. Record actor,
tenant, request ID, result, commit sequence and migration version in a
restricted append-only audit log. Exclude secrets and row payloads from
diagnostics. Proposed retention is 30 days for encrypted snapshots and
journals, 90 days for audit metadata, subject to owner review and holds.
Expire journal segments only after verifying a newer recovery base. These
are deployment requirements, not implemented encryption or audit services.

## Release and recovery

Snapshot before change. Update positional writers to named columns first.
Expand, fill missing rows in committed batches and restart from nulls after
failure. Contract only after all rows pass. Rebuild under the writer lock,
preserve the optional totals index and publish version 2 atomically.
Cancellation restores the expanded schema. After commit retain the USD
default for older writers and repair forward. The index-only drill reverses
version 1 to 0 independently. The contract is specific to this fixture.

For point-in-time recovery, use a new empty target and a verified snapshot.
Check contiguous external receipts through the chosen sequence against a
separately generated expected state. Verify again on reopen. Discard a
failed candidate and retain the original. The exercise models an available
journal and checks a precise commit boundary. It does not implement durable
journal shipping or prove recovery of unsaved writes after hardware loss.
