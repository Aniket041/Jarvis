# Tenant relationship trial, 24 December 2026

Frozen before new cases. SQLite 3.50, Python 3.13, Windows. Ten previously
unused synthetic briefs, eight supported decisions plus two mandatory
abstentions. No previous payment incident contracts. Use an independently
encoded behavior table, separate from inference. Measure two passes of
local Qwen3 4B, seeds 101 and 202, one constrained call per case, 90 seconds
per case. Record the digest, time, tokens, memory and every miss.
A supported decision must match all three dimensions and pass independent
in-memory probes of valid and invalid data, commit timing, tenant separation
and rollback. Require causal explanations in the design output matching
the selected constraints. Unknown designs require abstention. No partial
points or human retries. Target 9/10 per pass, stretch 10/10. A false
acceptance of an unsupported design blocks model-based release regardless
of total score. Separately evaluate explicit structured input with the same
oracles. No model-generated SQL. Same internal author for briefs and review,
so this cannot establish independent general expert qualification.

Second experiment frozen after the two first-run misses. Same targets,
eight supported combinations plus two unsupported requirements. Screen
known unsupported words and self references before inference. Use a
question-based prompt for all other decisions. Record pre-screened cases
separately. Require each supported case to pass all independent probes.
Keep original scores. These results apply to a narrow synthetic domain.

## Internal review

The explicit command passed all 24 combinations of one to three key
parts, optional or required, shared or unique, and immediate or deferred.
The separate behavior oracle checks insertion versus commit errors, valid
reuse across tenants, rejection of mixed or absent key parts according to
policy, repeated assignments, row counts and rollback. An optional link may
be entirely absent even when assigned links must be unique. The tenant
column always remains mandatory. No delete or update cascade is generated.

| Experiment | Seed 101 | Seed 202 | Unsupported requests accepted |
|---|---|---|---|
| First ten briefs | 8/10 | 8/10 | 2 of 4 |
| Different briefs with preliminary checks | 10/10 | 9/10 | 0 of 4 |

The first model treated vacant lockers as requiring a badge and overlooked
automatic deletion on both passes. Only synthetic tables were used. The
second trial rejected removal and partial links before generation, leaving
eight model calls per pass. Census on seed 202 selected deferred validation
when the home had to exist immediately. The overall score includes both
pre-screened cases. Model decisions alone matched 8/8 and 7/8. New prompts
and briefs prevent isolating the effect of the preliminary checks.

The first two passes together took 27.601 seconds and 500 generated tokens.
The second took 17.418 seconds and 400 tokens. Minimum sampled available
memory was 3056 and 2961 MiB respectively. No paid services, human overrides
or retries. Compilation and 633 tests passed.

Decision: accept explicit typed policies for synthetic examples only.
Keep inferred choices out of runtime. Screening keywords cannot recognize
all unsupported requests. Broader independent qualification remains open.
Run python -m benchmarks.m10b.verify_relationships to check both saved
trials locally. Use python -m benchmarks.m10b.relationship_trial with and
without --screen for additional development runs.
