# SQLite relationship verification, 24 December 2026

Freeze the selector and validation rules before new prompts. Two independent
descriptions per contract and two seeds (101 and 202). Keep existing ordered
fresh_key.json unchanged. Check its match to the descriptions before inference.
Only the descriptions go to local Qwen3 4B. Optional structured child/parent
links are provided explicitly to the verifier, never inferred from the key.
Use the original 90-second pair budget, one generation per description and
at most one fixed template repair per link. Count abstentions and timeouts
as failures. No feedback from scoring. Report raw and guarded results.

Require both actions in order, reviewed rationale, evidence and recovery,
and the associated compound execution manifest. Target 9/10 each run,
stretch 10/10, all mandatory integrity and authorization tests required.
The two prompts for each case are new, the underlying ten contracts are
reused. This is an internal regression evaluation, not independent proof of
general DBA expertise. No external data, credentials or paid service.

Second protocol, frozen before the next briefs. Retain both runs on
guarded_cases.json. Use new descriptions in migration_cases.json and
the same keys, seeds, budgets and rules. In addition to optional parent
links, accept the number of still-null currencies in the 500-row synthetic
fixture. This is privileged structured evidence, unavailable to the raw
model. Before recommending contract, verify the old named insert, explicit
NULL rejection, totals, references and transactional rollback. If gaps
remain, require early contraction to fail and resumable filling to converge.
Score both raw and corrected outputs. Do not pool the two experiments.

## Codex review and retained results

| Experiment | Raw 101 / 202 | Verified 101 / 202 | Mean seconds per pair |
|---|---|---|---|
| Relationship metadata | 9 / 9 | 9 / 9 | 3.018 |
| Relationship and migration state, new wording | 9 / 9 | 10 / 10 | 2.456 |

Each score is out of ten. The first closing case originally returned
expand and scope. The verifier corrected scope to references, leaving
expand incorrect. In the second set the model chose contract correctly
and again chose access scope instead of a composite foreign key. Both
seeds corrected the latter using the explicit fleet relationship.
The migration rehearsal confirmed the correct stage for both rollout
cases. Its ability to override incorrect staging was exercised separately
in tests. Wording also changed, so the score difference cannot be
attributed to migration verification alone.

Both experiments generated 846 tokens each. Minimum sampled free RAM
was 2554 and 2651 MiB respectively. Ollama reported 3.2 GB loaded.
No human overrides, remote requests, paid APIs or automatic SQL from
models. The first experiment informed the second implementation.
Compilation and 627 tests passed, including 27 database tests.
All 40 fixed compound manifest replays matched. The reviewed controls
supply explanation, verification and recovery steps. The harness runs
the prewritten contract independently, not code produced by the model.
Accept these controls as synthetic SQLite checks. General DBA work and
server authorization are outside this result.

Run python -m benchmarks.m10b.verify_guarded to replay both sets without
inference. Use python -m benchmarks.m10b.guarded and repeat with
--migration to generate new local receipts on stdout. Replays are
development evidence. Only the relationship template check is available
in text and desktop sessions. No project database is read or modified.
