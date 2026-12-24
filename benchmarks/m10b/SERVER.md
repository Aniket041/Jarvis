# PostgreSQL acceptance protocol, 24 December 2026

Scope: a single temporary PostgreSQL 17 cluster inside an offline WSL
container. No host bind mount or TCP listener. Synthetic data only.
PostgreSQL owns the data directory. No application role owns tables.
Use independent sessions for two tenants and a read-only role. Require
exact tenant visibility and no cross-tenant inserts, updates, deletes,
parent links, reader writes, privilege escalation or schema changes.
Require scoped duplicate rejection, repeatable-read visibility, stale
writer rejection, lock timeout and transaction cancellation without a
partial commit. Restore a custom-format snapshot into an empty database
in the same cluster within five seconds, including row and policy checks.
Compare all 1,000 rows to an independently generated manifest, zero loss
through the snapshot and no later rows. Test all gates on three new clusters.
This adds server permissions and recovery evidence to the SQLite workload.
No production capacity, HA or physical disaster recovery claims.

## Codex review, 24 December 2026

All three temporary PostgreSQL 17.12 clusters passed. Restores including
policy probes and manifest verification took approximately 361, 490 and
531 ms respectively. Timing uses guest uptime plus host manifest checking.
All 1,000 entries and three accounts matched exactly and the later insert
was absent. SQLSTATE checks covered restricted access, duplicate and orphan
rows, lock timeout, cancellation and a stale repeatable-read update.
Authorization checks ran before and after restore. Roles persisted in the
same cluster. This does not demonstrate rebuilding roles on a new host.

The official postgres:17-alpine image was downloaded once into the WSL
cache and pinned by digest in server.py. Run python -m benchmarks.m10b.server
from the project root with the image cached. The runner disables pulls,
networking and host mounts. Ephemeral test credentials stay inside the
container. Raw server diagnostics are withheld. No matching test containers
remained after the run. No Windows PostgreSQL service was installed.
