# 10B internal database review, 24 December 2026

**Decision.** Codex accepts the disposable SQLite engineering portfolio
and the advisory playbook for the documented controls. No known high or
critical finding remains in that scope. Reject unsupervised model advice.
The original expert-model qualification remains open.

Windows, Python 3.13.15, SQLite 3.50.4. See [design](DESIGN.md),
[targets](TARGETS.md) and [protocol](QUALIFICATION.md). Each of the six
groups ran three times in [the initial run](portfolio.json) and three
times [after strengthening reference checks](verified.json).

| Measure | Budget | Worst observed |
|---|---:|---:|
| Direct and queued write throughput | >=100/s | 806.30/s |
| Transaction p95 including waits | <=100 ms | 5.834 ms |
| Hot report p95, 40,000 of 50,000 rows | <=250 ms | 8.516 ms |
| Write interruption during migration | <1,000 ms | 48.983 ms |
| Migration recovery and verification | <=30,000 ms | 71.102 ms |
| Verified snapshot restore | <=5,000 ms | 32.181 ms |
| Verified restore through receipt 417 | <=5,000 ms | 84.297 ms |
| Missing acknowledgements through target | 0 | 0 |

Direct writes met p95 but one transaction took 956.508 ms. Prefer FIFO for
this single-process workload, where the maximum was 35.237 ms. The covering
index reduced report p95 from 20.631–42.764 ms to at most 8.516 ms.
Each interrupted expansion resumed 700 rows. Cancellation and contract
preserved legacy writes and verified 1,004 payments. Restore through 417
reproduced 1,417 receipts totalling 1,633,489 cents and excluded 418–500.

## Internal scoring

| Selector | Run 101 | Run 202 | Decision |
|---|---:|---:|---|
| Original Qwen exact action pairs | 3/10 | 2/10 | Rejected |
| Original Qwen all four criteria | 0/10 | 0/10 | Rejected |
| Qwen choosing reviewed controls on fresh briefs | 2/10 | 2/10 | Rejected |
| Explicit SQLite symptoms with reviewed guidance | 10/10 | 10/10 | Advisory scope only |

On the original set, every incorrect pair failed immediately. The three
remaining briefs failed manual review. Corruption incorrectly assumed 418
was uncommitted. Withdrawal recommended unnecessary WAL replay. Closing
used checkpoint behavior as evidence of a consistent view. The retired
development trial is excluded. On the second set Qwen passed only fiscal
and quarantine in both runs. No retries or human corrections during scored
runs. The reviewer wrote both sets and wrote the second after seeing the
first failures. Explicit keywords make the second set easier to classify.
This cannot establish independent expert SQL design or replace the failed
original model gate.

Review of the fixed controls checked the causal explanation, diagnostic
evidence and recovery guidance against the linked drills. Both runs used
the same ten briefs with different amounts, request IDs and orders.
[Execution receipts](execution.jsonl) cover invalid links and conflicting
retries, contention and join fanout, reader denial during version reversal,
concurrent conversion and frozen reads, restore and cancellation, stale
promotion and index rollout, cutoff and reporting, null and parent checks,
lost acknowledgement under contention, and spoofing plus stale promotion.
These are fixed test implementations. The guide selects text and never
executes generated instructions. The damage drill changes values in a
disposable database and does not simulate physical disk failure.

Local Qwen3 4B used 3.5 GB reported by Ollama with 4,096 context tokens.
Original calls took up to 38.985 seconds and produced 2,503 tokens total.
Fresh label calls took at most 711 ms and produced 84 tokens. Local rule
selection took at most 4.10 ms. Compound checks took at most 89.451 ms.
No paid requests or real credentials. Raw decisions, digests and timings
are in decisions.jsonl and fresh_results.jsonl.

Compilation and 613 tests passed, including 13 database checks. One initial
test added a parent row and broke the count oracle. Changing the ID of an
existing parent preserved counts and retained the isolation test.
Independent future evaluation must use unseen briefs, including paraphrases
and ambiguous requests, with no access to expected controls. Server grants,
server recovery and production deployment require separate validation.
