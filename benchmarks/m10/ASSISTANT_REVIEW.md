# Milestone 10A portfolio review, 13 December 2026

**Reviewer** Codex, the project coding assistant, acting at the owner's request. I contributed to the implementation and tests. This is an internal review with no independent attestation.

**Decision** I approve the architecture, maintainability and supporting evidence for the bounded development portfolio after the recovery fix below. This completes the revised 10-point review item. Expert qualification remains open at **65/100**. The user replaced the reviewer requirement only. The separate test requirements remain in force.

| Area | Points | Review decision |
| --- | ---: | --- |
| Two-service feature | 15/20 | Accept the reviewed implementation and rollback evidence. Independently specified acceptance cases and budget checks remain open. |
| Concurrency | 10/15 | Accept the single-process fix and repeated contention tests. Independently specified acceptance cases and budget checks remain open. |
| Performance | 15/15 | Reproduced the indexed replay improvement over the linear implementation. |
| Recovery and rollback | 15/15 | Reproduced lost acknowledgement recovery and compensation. Reviewed the earlier source rollback log. |
| Fresh evaluations | 0/25 | No candidate met 9/10 twice. |
| Internal portfolio review | 10/10 | Completed under the revised project rule. Recheck material changes before final acceptance. |

## Findings and checks

1. **Order input validation fixed.** A replay with order A and quantity 3.0 returned success for a previously committed integer 3. SQLite and Python numeric equality allowed a cached receipt to bypass the inventory check. Invalid new orders could also leave pending rows. Both service entry points now require nonblank text keys and positive integers before database access. The new regression failed before the change and passed afterward, including a boolean replay against quantity 1. The check compares both ledgers before and after invalid calls. Repeated compensation, prevention of a second reservation after cancellation, unrelated orders and recovery after exit 79 passed. The original receipt is historical. Compensation changes inventory and does not rewrite order history.
2. **Concurrency and cost.** The lock belongs to one inventory and covers receipt lookup, conflict detection, stock change and receipt publication. This serializes writers to a single inventory. Direct calls to reserve are outside this guarantee. The indexed table retains one receipt per unique key, so memory grows with order count. Both implementations passed 100 rounds each of four identical retries and four different keys competing for two units. The 10,000-submission times were 0.5534 s linear and 0.0053 s indexed against a 5 s limit. Median replay of 1,000 late keys was 259.65542 ms versus 0.36149 ms, about 718 times faster for this fixture. No production throughput claim follows.
3. **Storefront.** Reviewed the four-file patch against the pinned Online Boutique scope. The handler trims the query, the RPC selects list or search, and the catalog preserves order with one combined predicate. The template retains automatic escaping. Scanning the catalog is reasonable for the nine-product fixture. The saved run logged 13 HTTP cases in 114 to 396 ms each against 2 s, both Go builds and available tests, four restored files, the preserved unrelated edit and cleanup. The frontend root package had no unit tests. Supporting services were fixtures and swap limits were unavailable. This review used the existing log, without a new build or dependency download.
4. **Model evidence.** Rechecked the two saved Qwen2.5-Coder evaluations. Both reference runs passed 158 tests. The 3B model scored 0/10 twice. The 7B model passed only bank-account in both runs. All 60 recorded containers reported cleanup. These public exercises are retired. The assisted tree repair and internal review cannot contribute to fresh scores.

No unresolved high-severity issue was identified in this limited review of the development fixtures. Production deployment, general model reliability and the remaining independent tests are outside this approval.

## Reproduction

From the project root with the installed virtual environment and WSL runner, run the following commands.

```powershell
.\.venv\Scripts\python.exe scripts\check_service_recovery.py
.\.venv\Scripts\python.exe scripts\check_order_performance.py
.\.venv\Scripts\python.exe scripts\report_external_engineering.py .cache/m10/external-4ad9c0c426dd4992a75d56c76304620c .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

All 211 project tests passed. See [the evidence guide](REVIEW.md) for workload details. The storefront log is `.cache/m10/jarvis-storefront-5b86b3a18c7f40d4825094fd0422cd65.log`. The reviewed patch SHA-256 is `e09af36e9fd36abbcd57089c9549beb394323fd683a12d72bf75dafd6603e6d7`.

## Supplementary decision on 13 December 2026

The [separately specified checks](ACCEPTANCE.md) completed after the original 65-point review. Award 5 additional points each for the frontend and catalog feature (20/20) and concurrency (15/15). The current internal score is **75/100**. Independence here refers to deriving expected outcomes without running the candidate or its existing matcher. Codex authored and ran these checks. No external attestation is implied.

Both Go services built and passed available tests. The 13 original and 18 supplementary HTTP requests took 38 to 85 ms each against 2 s. Four hashes restored, unrelated edit retained and cleanup confirmed. Other services used fixtures. WSL could not enforce a swap limit. The unlocked order starter failed the forced overlap with a duplicate debit. The reviewed service passed 400 four-worker batches with a maximum of 4.705 ms. All cleanup checks passed. Original order checks passed again, including 10,000 indexed submissions in 4.9 ms and a 487x median replay speedup on this fixture. All 213 project tests passed.

Records in .cache/m10/jarvis-storefront-bdea6261ffdb43aa9403f81243ea7c20.log, .cache/m10/order-acceptance-50ad80e2c356489a9fa378dcf3160093.json and .cache/m10/order_performance.json.
