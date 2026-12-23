# Engineering portfolio review

Use the pinned Online Boutique revision and the workload contracts in this directory's subfolders. Record reviewer identity, date, versions, actual results, findings and disposition before signing off.

| Evidence | Reproduction | Attribution and review focus |
| --- | --- | --- |
| Concurrent retries | scripts/check_order_retry_benchmark.py with --candidate benchmarks/m10/order_retry/reviewed --concurrency | Check atomicity of receipt lookup, stock mutation and receipt insertion. The local model needed design guidance and import feedback. |
| Receipt lookup cost | scripts/check_order_performance.py | Inspect functional equivalence, the late-key workload and its scope. The reviewed indexed implementation was evaluated against linear lookup. |
| Process recovery | scripts/check_service_recovery.py | Verify the inventory commit survives loss of the acknowledgement, the replay does not debit stock twice and compensation preserves unrelated orders. |
| Cross-service search and source rollback | scripts/run_storefront_acceptance.py | Inspect the four-file patch, nine original HTTP expectations and four additional cases, dependency fixtures, elapsed times and post-rollback hashes. The first Qwen3 catalog draft failed inspection. The tested patch was corrected by the coding assistant. |

The development cases above have already been used for implementation or debugging. Reserve a separate ten-task engineering set for qualification. Freeze the task IDs, rubrics, budgets and expected behavior before inference. Start each of two evaluation runs with clean sessions, score each task separately, and retain failures, assistance, elapsed time and cleanup results. The roadmap requires at least nine fully passing tasks in each run. The owner designated Codex to review 10A internally. [Review and findings](ASSISTANT_REVIEW.md) completed on 2026-12-13. Fresh qualification remains pending.

## External Python assessment

The [Exercism Python revision](https://github.com/exercism/python/tree/1cc1ba5719672d8cf2342c7b3e3cb5030f40d863) supplies the instructions, stubs, tests and reference solutions for ten public exercises. The selection includes all seven practice exercises rated 7 or higher at this revision, plus bank-account, react and zipper. Public training exposure is unknown. A reviewer still needs to assess the difficulty and coverage against the engineering portfolio.

Use the project Python environment and the existing WSL runner. Fetch the pinned revision once from the project root.

```powershell
git init .cache/m10/exercism-python
git -C .cache/m10/exercism-python fetch --depth 1 https://github.com/exercism/python.git 1cc1ba5719672d8cf2342c7b3e3cb5030f40d863
.\.venv\Scripts\python.exe scripts\check_external_engineering.py --validate-only
.\.venv\Scripts\python.exe scripts\check_external_engineering.py --model qwen2.5-coder:3b
.\.venv\Scripts\python.exe scripts\check_external_engineering.py --model qwen2.5-coder:7b --gpu-layers 19
```

Each run first executes the upstream examples and tests in isolated containers. The model receives just the public instructions, starter module and a generic Python output request. Each exercise uses a fresh single-turn call with seed 101 or 202, temperature 0.2 and a 1,500-token ceiling. The evaluator accepts plain source or one enclosing Python fence. No repair feedback is provided. A pass requires a complete response within 180 seconds, a successful suite matching the reference test count with no skips, the completion marker and verified cleanup. A model timeout scores zero. A runner or cleanup error interrupts evaluation. The target is nine complete exercises in each run. Report each model separately.

The manifest in each `.cache/m10/external-*` directory identifies the revision, model digest, evaluator hash, task list and seeds. Each task receipt contains the prompt, raw response when available, timing, and any container report. Review these results alongside the portfolio and the independent sign-off requirement.

## Portfolio checks on 2026-12-12

The storefront passed the extended 13-case HTTP suite under `/shop/` in 114–396 ms per request. Both Go modules built and passed their tests. The rollback restored all four files and preserved the unrelated README edit. Other services used fixtures. WSL warned that the memory limit excluded swap. The run log is `.cache/m10/jarvis-storefront-5b86b3a18c7f40d4825094fd0422cd65.log`.

Both order implementations passed 100 rounds of four simultaneous retries and 100 rounds of distinct reservations competing for two units. The indexed implementation took 0.0064 s for 10,000 submissions. Its median late-key replay time was 0.485 ms against 309.143 ms for linear lookup over the same workload. Reproduce with `scripts/check_order_performance.py`. The measurements apply to this in-memory fixture.


## Reading saved evaluation results

Run `scripts/report_external_engineering.py` with the project Python and one or more evaluation directories as arguments. It checks both seeds against the reference prompts and suite sizes, execution records and cleanup reports before summarizing. It reads local files without executing candidates. This consistency check cannot authenticate modified logs.

Public exercises can rely on conventions visible only in their tests. For example, satellite asks for a reconstructed tree. Its public instructions omit the dictionary key names. One candidate returned value, left and right where the suite expected v, l and r. Keep the original scores. Include explicit interface examples in future development prompts, and reserve unseen tests for a separately reviewed evaluation. Retire all ten exercises from future fresh scoring.

### Results on 2026-12-12

Reference solutions passed all 158 tests. Qwen2.5-Coder 3B scored 0/10 and 0/10. With 19 GPU layers, 7B scored 1/10 and 1/10. Each run needed 9/10. The first automatic 7B attempt timed out before completing a run. The table covers complete evaluations only. The 3B and 7B evaluator hashes differ because the later version added placement and timeout handling. Each directory includes the model digest and evaluator hash.

| Model | Seed 101 passes | Seed 202 passes | Receipts |
| --- | --- | --- | --- |
| qwen2.5-coder:3b | None | None | .cache/m10/external-4ad9c0c426dd4992a75d56c76304620c |
| qwen2.5-coder:7b | bank-account | bank-account | .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 |

### Repair comparison on retired exercises

Run these commands from the project root with the saved 7B baseline and original clarified candidates.

```powershell
.\.venv\Scripts\python.exe scripts\check_tree_contracts.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 --repair-from .cache/m10/tree-development-7d1e487e126d4807bc0650785b67f7ff
.\.venv\Scripts\python.exe scripts\check_tree_contracts.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 --repair-from .cache/m10/tree-development-7d1e487e126d4807bc0650785b67f7ff --reviewed
```

Both modes start from the same failed implementation and send the first 1,400 characters of its test output to the local model. Each uses one generation per exercise with seed 101. The reviewed variant adds specific design advice. The script writes the proposed source to a new cache directory before running the unchanged public tests inside an isolated container. A complete pass requires all expected tests, generation within budget and confirmed cleanup. These development cases cannot count toward fresh qualification.

### Clarified interfaces on retired exercises

Run scripts/check_tree_contracts.py with the completed 7B evaluation directory as its argument. Using seed 101 with the same weights and options, explicit examples raised satellite from 3/9 to 8/9 tests and zipper from 1/14 to 3/14. The former omitted duplicate input validation. The latter assigned left and right attributes that shadowed its navigation methods. Neither passed the full suite. Both isolated runs confirmed cleanup. Receipts are in .cache/m10/tree-development-7d1e487e126d4807bc0650785b67f7ff. These assisted development trials are excluded from the original scores.

## Repair results on 2026-12-13

2026-12-13. 10A remains 55/100. Test feedback alone left satellite at 8/9 and zipper at 3/14. Guided satellite passed 9/9. Guided zipper dropped to 2/14 before a second review on root traversal brought it to 14/14. All 192 project tests passed. Next implement generic checks for instance fields shadowing methods and try their diagnostics on the original zipper candidate without manual guidance.

For the final zipper-only run append --focus-review to the --reviewed command. Each experiment starts from the original clarified candidate.

Updated scripts/check_tree_contracts.py and tests/test_external_report.py. Repair uses a matching failed development record, bounded feedback, one local 7B generation per case and the unchanged isolated suites. All five containers confirmed cleanup. No candidate was applied to the application. Assisted results do not count toward 9/10 twice on fresh tasks. Independent feature and concurrency checks, qualified review and live multilingual tests remain open.

Receipts under .cache/m10 in order of feedback alone, review and additional zipper review are tree-repair-cc2013e454fd49288b1fe5353cf7593d, tree-reviewed-e7ec6541b14043d8b8f8eb4acce225fc, tree-reviewed-42eeb3d2684146b880f53b20a66e6673.

## Automated field diagnostics

Both runs start from the original clarified development candidate. The first adds generic diagnostics to the model prompt. The second directly renames colliding fields in a disposable candidate without calling the model.

```powershell
./.venv/Scripts/python.exe scripts/check_tree_contracts.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 --repair-from .cache/m10/tree-development-7d1e487e126d4807bc0650785b67f7ff --diagnose
./.venv/Scripts/python.exe scripts/check_field_rewrite.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 .cache/m10/tree-development-7d1e487e126d4807bc0650785b67f7ff
```

2026-12-13. Milestone 10A remains 55/100. Static analysis detected both hidden methods. Diagnostic-only model repair stayed at 3/14. An isolated field rename reached 7/14 with zero runtime errors and seven failed assertions. All 198 project tests passed. Next replay the renamed candidate with the failing tree reconstruction and edit assertions, checking for lost updates without manual design advice.

Added jarvis/code_diagnostics.py, scripts/check_field_rewrite.py and tests/test_code_diagnostics.py. Updated scripts/check_tree_contracts.py and tests/test_external_report.py. Both runs confirmed cleanup. The limited single-class rewrite treats non-call reads on self as data. It cannot distinguish every bound method reference or indirect receiver. Keep it experimental and isolated. No candidate was applied. Fresh qualification, independent review and live multilingual checks remain open.

Receipts in .cache/m10/tree-diagnostic-8db6480442d84f6798b2db6b2960c92b/zipper.json and .cache/m10/field-rewrite-a9c91ab80f1b4ecf9983d3e5f4d2e5dd.json.

## Lost edit recovery

Run the following from the project root. Replace --repair with --examples for a fresh candidate based on the three shortest matching public test methods. The separate replay applied trial_private_fields to that fresh source and used the same isolated tests. These are retired development exercises.

```powershell
./.venv/Scripts/python.exe scripts/check_field_rewrite.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 .cache/m10/tree-development-7d1e487e126d4807bc0650785b67f7ff --repair
```

2026-12-13. Milestone 10A remains 55/100. The original renamed zipper candidate passed 7/14. Repair using all seven assertion summaries stayed at 7/14. Regeneration with three public examples passed 3/14 and reintroduced both method collisions. Renaming its fields reached 6/14. Keep the original baseline. Next add a regression check comparing individual test outcomes and detect method references stored in child data before another repair attempt.

Updated scripts/check_field_rewrite.py and tests/test_external_report.py. The local 7B comparison used seed 101 and the original model digest. All 201 project tests passed. All five isolated executions confirmed cleanup. Neither approach recovered the lost edits. No generated changes were applied. Fresh 9/10 twice, independent acceptance and review, and live multilingual checks remain open.

Under .cache/m10, field-rewrite and field-repair receipts share ID 668bfdf5d9734dc48544aff1491db15e. The second field-rewrite, field-examples and its separate .renamed.json replay share ID 5dcf11c6011743c98b44f91181ff3404.

## Per-test regression checks

The first file is the baseline. Replays compare all 14 test identities, then check whether editing the left child preserves a plain data tree. This probe covers a single edit. A higher score cannot compensate for losing a passing test. The field repair command above now includes the probe and its feedback.

```powershell
./.venv/Scripts/python.exe scripts/tree_regressions.py .cache/m10/field-rewrite-668bfdf5d9734dc48544aff1491db15e.json .cache/m10/field-repair-668bfdf5d9734dc48544aff1491db15e.json .cache/m10/field-examples-5dcf11c6011743c98b44f91181ff3404.json .cache/m10/field-examples-5dcf11c6011743c98b44f91181ff3404.renamed.json .cache/m10/tree-reviewed-42eeb3d2684146b880f53b20a66e6673/zipper.json
```

2026-12-13. Milestone 10A remains 55/100. Added per-test regression checks and a runtime probe for child edits. The new local repair still passed 7/14 and placed a bound method at root.left. Rejected with no gains or losses. All 204 project tests passed. Next compare fresh generation against a version that omits the faulty up and to_tree bodies and uses the runtime findings. Require all original passing tests to remain green.

Updated scripts/check_external_engineering.py, scripts/check_field_rewrite.py and tests/test_external_report.py. Added scripts/tree_regressions.py. Five isolated replays scored 7, 7, 3, 6 and 14 of 14. The 3/14 and 6/14 candidates lost four and one previously passing tests respectively. Only the previously guided solution passed all tests and the runtime probe. All seven containers including the new baseline and repair confirmed cleanup. No generated source was applied. Fresh qualification, independent acceptance and review, and multilingual live checks remain pending.

Receipts in .cache/m10/tree-regression-bf7ccfe73867490386d3b7b7a9a0c4db and .cache/m10/field-rewrite-39c7b09b9f5440c483dc8cdf54441c77.json and .cache/m10/field-repair-39c7b09b9f5440c483dc8cdf54441c77.json.

## Selected method regeneration

Run from the project root. Each invocation replays the same renamed candidate. The runner hides the selected method bodies and copies back only their replacement statements, preserving the original signatures and unrelated lines. It also checks that editing either of two identical children preserves its sibling and the old version of the tree.

```powershell
./.venv/Scripts/python.exe scripts/check_field_rewrite.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 .cache/m10/tree-development-7d1e487e126d4807bc0650785b67f7ff --methods return --cpu
./.venv/Scripts/python.exe scripts/check_field_rewrite.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 .cache/m10/tree-development-7d1e487e126d4807bc0650785b67f7ff --methods navigation --cpu
./.venv/Scripts/python.exe scripts/check_field_rewrite.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 .cache/m10/tree-development-7d1e487e126d4807bc0650785b67f7ff --methods control
```

The return experiment replaces up and to_tree. Navigation adds left and right. The control uses the assistant-written fragment in benchmarks/m10/engineering_eval/zipper_methods.py.txt. It records direction on descent and calls the parent's immutable setter on ascent. This is an assisted control on a retired exercise, excluded from qualification. The CPU flag affects only this experiment.

2026-12-13. 10A remains 55/100. The local model scored 7/14 regenerating two methods and 5/14 regenerating four. Both failed the edit checks. The assistant-written four-method control passed 14/14 including separate sibling and persistence checks. All 206 project tests passed. Next test whether the model can infer the missing branch information from before-and-after state traces without supplying the control implementation.

Paired receipts under .cache/m10 for two methods, four methods and the assisted control respectively use IDs b4f9cc9982f845b598121fddddffb77d, 031ba988b4bd4b1ba1b4ae157761320b, 429a6fb9f7a6424eba55097ec77d5e8a.

## Sibling state traces

Run the following from the repository root to supply the observed state before and after each child edit. The probe records selected fields of this exercise and cannot establish equality of arbitrary objects.

```powershell
./.venv/Scripts/python.exe scripts/check_field_rewrite.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 .cache/m10/tree-development-7d1e487e126d4807bc0650785b67f7ff --methods navigation --cpu --trace
```

2026-12-13. Milestone 10A remains 55/100. Traces located the loss of branch identity after set_value on identical siblings. Local 7B produced the same four method bodies as the earlier untraced run, lost two passing tests and scored 5/14 against the 7/14 baseline. Rejected. The separate assistant-written control passed 14/14. Next test a compact prompt that asks the model to predict both branch states before writing code. Compare with this run and keep the control out of the prompt.

Updated scripts/tree_regressions.py, scripts/check_field_rewrite.py, tests/test_external_report.py, README.md and benchmarks/m10/REVIEW.md. All 209 project tests passed. All four isolated executions confirmed cleanup. Seed 101, CPU only, 110.3 s for generation. After editing either leaf the baseline retained neither child identity nor a direction flag. The control preserved distinct flags and returned [9, 2] and [2, 9]. Only the original failing run supplied trace feedback. No generated source was applied. Fresh qualification, independent review and live multilingual validation are pending.

Receipts in .cache/m10 with paired field-rewrite and field-repair ID 02bc04eef9a64908b448896e4d837b38 and separate field-rewrite and field-control ID 9e68d84749f9497f86453f2e4fc4fb02.

## Prediction before generation

The evaluator validates both child pairs before requesting code and counts both requests against the generation budget. This development experiment uses a retired exercise.

```powershell
./.venv/Scripts/python.exe scripts/check_field_rewrite.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 .cache/m10/tree-development-7d1e487e126d4807bc0650785b67f7ff --methods navigation --cpu --predict
```

2026-12-13. Milestone 10A remains 55/100. Local 7B predicted both pairs correctly. Compact prediction trial scored 7/14 versus 5/14 with traces and 7/14 baseline. It gained one baseline test but lost test_dead_end and returned the focused leaf after both edits. Rejected. Next validate missing children, parent state and full-root reconstruction predictions before generating code.

Receipts in .cache/m10 share ID c0de0bb088854c3ab6d9ba6a0b1aff11 for field-rewrite, field-prediction and field-repair. Compared with field-repair-02bc04eef9a64908b448896e4d837b38.json. The prompt changed too, so the score difference cannot be attributed to prediction alone.

## Supplementary acceptance results

See the [frozen contract](ACCEPTANCE.md) and [review addendum](ASSISTANT_REVIEW.md#supplementary-decision-on-13-december-2026).

Both Go services built and passed available tests. The 13 original and 18 supplementary HTTP requests took 38 to 85 ms each against 2 s. Four hashes restored, unrelated edit retained and cleanup confirmed. Other services used fixtures. WSL could not enforce a swap limit. The unlocked order starter failed the forced overlap with a duplicate debit. The reviewed service passed 400 four-worker batches with a maximum of 4.705 ms. All cleanup checks passed. Original order checks passed again, including 10,000 indexed submissions in 4.9 ms and a 487x median replay speedup on this fixture. All 213 project tests passed.

Records in .cache/m10/jarvis-storefront-bdea6261ffdb43aa9403f81243ea7c20.log, .cache/m10/order-acceptance-50ad80e2c356489a9fa378dcf3160093.json and .cache/m10/order_performance.json.

## Intermediate predictions

Use the installed local models with CPU inference, seed 101 and the same six JSON fields. The comparison checks predictions only. The repair command requires all six correct and supports --contract for explicit navigation rules. These are two variants of one development exercise. They cannot establish general coding accuracy.

```powershell
./.venv/Scripts/python.exe scripts/compare_state_predictions.py --model qwen2.5-coder:7b
./.venv/Scripts/python.exe scripts/compare_state_predictions.py --model qwen3:4b-instruct-2507-q4_K_M
./.venv/Scripts/python.exe scripts/check_field_rewrite.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 .cache/m10/tree-development-7d1e487e126d4807bc0650785b67f7ff --methods navigation --cpu --states
```

2026-12-13. Milestone 10A remains 75/100. On a retired exercise, Qwen2.5-Coder 7B scored 4/6 with and without explicit navigation rules. Qwen3 4B scored 2/6 and 5/6 respectively. Neither met the full prediction gate. No repair was generated and the configured model is unchanged. Next test execution-based feedback for wrong intermediate predictions on varied development trees, then recheck without the reference implementation.

Updated scripts/check_field_rewrite.py, scripts/tree_regressions.py and tests/test_external_report.py. Added scripts/compare_state_predictions.py. Verified identical prompt texts across models. The 7B errors were root boundary and immediate parent. Qwen3 still failed full tree reconstruction with explicit semantics. The previous candidate and baseline each passed 7/14 but failed deep edit checks. The assistant control passed 14/14 and all probes. All 214 project tests passed. Fresh qualification requires 9/10 twice. Live multilingual verification remains open.

Under .cache/m10 see field-prediction-4ae43da3886e477990d0eb8bfc46d88a.json and field-prediction-8f524703e2fe4ba488588ef803ddfa50.json, state-comparison-0d98899bb38740058c1dd764fe09344f and tree-regression-d2c57eff70c944699c9da0f7ecda6774.

## Execution feedback transfer

Run the project Python with scripts/check_state_feedback.py. It uses the saved contract response in .cache/m10/state-comparison-0d98899bb38740058c1dd764fe09344f and checks the model digest before comparing the two prompts. The model sees the previous correction only in the feedback variant. It receives no reference code or expected result for the new task.

2026-12-13. Milestone 10A remains 75/100. On three new development trees, Qwen3 4B predicted 11/18 fields correctly without feedback and 9/18 with the previous execution correction. Neither approach solved a whole case. Both missed the root boundary on every tree. Keep the default model unchanged. Next compare explicit path-based state computation against model-only predictions on new cases, separating tool-assisted scores from model accuracy.

Added scripts/check_state_feedback.py and tests/test_state_feedback.py. The script executes an immutable path map to produce calibration feedback and score new trees. The same single correction was shown on each feedback call. Calls were independent, with seed 101, CPU, temperature 0.2 and no further feedback. Four expected results were cross-checked in isolation against the working control. All four passed and cleanup was confirmed. All 217 project tests passed. No generated changes applied. These are small development checks, excluded from the 9/10 twice qualification requirement. Live multilingual checks remain open.

Receipts in .cache/m10/feedback-c926f5bb55dc4d81a5fab3b26b589c06 include the six raw responses and control.json. Baseline and feedback scores for right-left were 4/6 and 2/6, left-left 4/6 and 3/6, right-right with equal siblings 3/6 and 4/6.

## Path computation comparison

Run the project Python with scripts/check_path_reasoning.py. The direct prompt asks for six fields. The second prompt asks the same local Qwen3 4B model to extract seven input arguments for a fixed computation. The harness chooses the tool. No model selects or writes the algorithm. Seed 101, CPU inference and alternating call order were used.

| Path | Direct fields | Tool fields |
| --- | --- | --- |
| Left then left | 4/6 | 6/6 |
| Right then left | 5/6 | 6/6 |
| Left then right | 3/6 | 6/6 |
| Right then right | 5/6 | 6/6 |

All four cases used the same four-node shape with one leaf edit. Root-parent absence and one missing child are fixed by construction. The median model call took 9.63 seconds for direct prediction and 8.25 seconds for extraction. This sample does not establish broader speed or coding ability.

2026-12-13. Milestone 10A remains 75/100. On four new development trees Qwen3 alone got 17/24 fields and 0/4 complete cases. Qwen3 extracted all four input records correctly and the deterministic evaluator delivered 24/24 fields. This is a limited experiment. Next test tool-assisted repairs on retired cases with varied depths, absent moves and multiple successive edits before considering a fresh qualification run.

Added jarvis/tree_state.py, scripts/check_path_reasoning.py and tests/test_tree_state.py. Updated README.md and benchmarks/m10/REVIEW.md. All 221 tests passed. A separate isolated control passed all four answer keys and confirmed cleanup. Recomputed every saved response against its fixed key. Receipts in .cache/m10/paths-d20da97e9ecb44f4953474a1e263f719. No changes to live chat, voice, model configuration or qualification score. Two fresh 9/10 engineering runs and live multilingual checks are pending.

## Repeated tree edits

Use one isolated run at a time. The first command generates a repair. The second reproduces the saved comparison. For a new run supply the newly printed baseline and repair filenames instead.

```powershell
./.venv/Scripts/python.exe scripts/check_field_rewrite.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 .cache/m10/tree-development-7d1e487e126d4807bc0650785b67f7ff --methods navigation --cpu --paths
./.venv/Scripts/python.exe scripts/check_path_repairs.py .cache/m10/field-rewrite-039e7c1c617945feaefd9b6a2b0ca7de.json .cache/m10/field-repair-039e7c1c617945feaefd9b6a2b0ca7de.replay.json
```

The local path tool supplies three example edits to Qwen2.5-Coder 7B. Separate guest tests cover all 30 paths of depths one through four, absent moves, repeated updates, sibling updates and prior version preservation. Expected trees are built independently. A candidate must retain previous passes, pass the 14 public and 30 extra tests, and pass the edit probes. The baseline scored 7/14 and 0/30. The model treated a parent object as a dictionary and propagated stale branch markers. The assistant cleared the opposite marker on descent and used the parent setters to rebuild the root. The reference also passed both suites.

2026-12-13. Milestone 10A remains 75/100. With path-tool examples the local 7B repair passed 5/14 original and 0/30 repeated edit tests. Rejected. A separate assistant correction passed 14/14 and 30/30. Next detect parent-object indexing and stale direction fields automatically before testing another repair. Keep assisted results out of the two required fresh 9/10 evaluations.

Under .cache/m10 the field-rewrite and field-repair receipts use ID 039e7c1c617945feaefd9b6a2b0ca7de. Suffixes .replay.json and .replay.assisted.json separate the unchanged response from the assistant correction. Comparison directories are path-repairs-7a7cde4b510e4cfab9d369f22af6d67b (reference), path-repairs-2fb92418cecd450da56748750e28ee35 (local) and path-repairs-b34f604b8ce14136a1c30653a241f9d3 (assisted).

## Guided navigation repair

The first command requests one local repair of the failed development candidate. Each invocation handles one attempt. The second command verifies the saved final result against the stronger 7/14 baseline. Use the newly printed receipt instead to test a new generation. Only the archived results reflect the original sequence of evolving diagnostics.

```powershell
./.venv/Scripts/python.exe scripts/repair_navigation.py .cache/m10/field-repair-039e7c1c617945feaefd9b6a2b0ca7de.replay.json
./.venv/Scripts/python.exe scripts/check_path_repairs.py .cache/m10/field-rewrite-039e7c1c617945feaefd9b6a2b0ca7de.json .cache/m10/navigation-4450a12dac544acdadee91f6b35b5b06.json
```

2026-12-13. Milestone 10A remains 75/100. A guided local 7B repair on the retired tree exercise passed 14/14 public tests and 30/30 repeated edit checks after three attempts. This took 221.9 seconds of generation in total and used exercise-specific advice. Next freeze the diagnostic rules and test transfer to a different development exercise under one combined 180-second budget before fresh qualification.

Added scripts/repair_navigation.py and extended tests/test_external_report.py. Direct syntax checks cover parent indexing, stale direction flags, wrong flag comparisons, possible parent mutation and recursion on a cursor alias. They are exercise-specific heuristics. The first two attempts scored 5/44. The second passed the original static checks but recursed at runtime. Added targeted guidance before the final attempt. Confirmed only selected method bodies changed, no original passes were lost, all extra edit probes passed and all replay containers cleaned up. All 228 project tests passed. No live code was replaced. Fresh 9/10 twice and live multilingual verification remain open.

Under .cache/m10 the navigation receipts are 914b62a8ef584cb38626ef3dfb2062b8, 116b520f79324a07b7a961a3f885b587 and 4450a12dac544acdadee91f6b35b5b06. The corresponding path-repairs directories are 3632a3146eef4af199addb632064a46c, 567f33501bd24b9185c5fa930feb97c4 and 74119feea62d45b2bba80837d676dc17.

## Bookstore repair transfer

Run one general repair on an already evaluated development task. The original generation plus the new request must fit 180 seconds. The original test runner output is capped at 1,400 feedback characters. A full pass requires the original test identities, all tests passing and confirmed guest cleanup. This is a development comparison.

```powershell
./.venv/Scripts/python.exe scripts/check_repair_transfer.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 book-store
```

2026-12-13. Milestone 10A remains 75/100. Bookstore transfer failed within the combined 180 s budget. The raw reply included prose and could not be imported. A separate code-only replay had the same Python syntax tree as the failed original and passed 1/20. Next test structured source-only output and a bounded retry for unchanged code, keeping both attempts inside the same generation budget.

Added scripts/check_repair_transfer.py, factored the original diagnostic prompt out of scripts/check_tree_contracts.py and extended tests/test_external_report.py. General method shadowing found no issue. Zipper-only rules were excluded. No pricing hints or reference source were supplied. CPU repair time 106.6 s plus saved generation 30.4 s. Three isolated runs confirmed cleanup. Added rejection of invalid and unchanged source after the trial. All 232 project tests passed. No generated code was applied. Fresh 9/10 twice and live multilingual checks remain open.

Saved baseline external-b73b3cf17fc94ce4bb00cf6458745644/101-book-store.json and trial transfer-8b953cfdde93440cb81f5989659906dc/result.json under .cache/m10. The diagnostic.json in that trial directory contains the separate unscored replay. The original result retained the import failure and no individual outcomes. The evaluator now rejects this source before running it.
