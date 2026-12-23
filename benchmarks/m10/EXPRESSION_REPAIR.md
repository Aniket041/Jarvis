# Targeted expression repair

Internal review on 14 December 2026. This development experiment uses the retired Satellite exercise and the original seed 101 failure. It does not contribute to the two fresh evaluations.

## Reproduction

From the project environment with the pinned Exercism archive, local Qwen2.5-Coder 7B, and the prepared WSL container runtime, run the following command.

    python scripts/check_expression_repair.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 satellite

Use the emitted JSON receipt as the last argument for the supplementary check. The recorded run used this command.

    python scripts/check_satellite_cases.py .cache/m10/expressions-ec707f81d8aa44f3bbebabdfed0aa62b.json

## Evidence

The original failed six of nine tests. The first experiment exposed every editable assignment and return. Both replies proposed nine edits, exceeding the four-edit limit. Neither was executed. Combined generation took 70.35 seconds. The receipt is `.cache/m10/expressions-bb9023b4482b4e49828b83ce056eea4c.json`.

After reviewing that failure, Codex added a rule matching complete literal assertion differences to a unique constant or dictionary key set in the original Python. The second experiment identified lines 12 and 23 automatically. The model received those expressions and observed failure examples, with no reference implementation or manually specified replacement values. It corrected the empty return and the dictionary keys on its first reply. All nine tests passed, including the original three. Generation took 11.63 seconds for this repair and 37.00 seconds including the original answer. Each experiment separately allowed one retry within 180 seconds of generation. Neither timing includes container execution.

The supplementary test constructs tree shapes first and derives both traversals and the expected tree from each shape. The identical candidate passed the nine tests again and matched all 197 ordered shapes with zero through six nodes using one distinct labeling per shape. All containers reported successful cleanup. Receipt in `.cache/m10/satellite-shapes-41e749d45acd4507868d92c6be97d95f.json`.

## Limits

The rule assumes the assertion displays the actual value first. Missing or ambiguous literal evidence can leave the broader edit search in use. The parser checks that edits change only permitted syntax tree locations. Expressions can still call functions, so generated code runs only in the isolated runner. This experiment does not automatically edit user files. The rule was developed after seeing these failures. Freeze it before evaluating transfer to a different problem.

## Dominoes transfer, 14 December 2026

**Failed.** [Frozen settings and file hashes](DOMINOES_FREEZE.json) were recorded before this run. All four files tracked in the successful Satellite receipt matched. The model digest, options and prompt construction were unchanged. No exercise-specific hints were supplied.

    python scripts/check_expression_repair.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 dominoes

| Stage | Passed | Assertion failures | Runtime errors | Generation time |
| --- | ---: | ---: | ---: | ---: |
| Original, reproduced | 0/13 | 12 | 1 | 31.93 s |
| First edit | 0/13 | 0 | 13 | 6.34 s |
| Retry | Rejected before execution | — | — | 9.50 s |

The mismatch rule found no unique literal target. Qwen changed the initialization of `start` to read that same local variable before assignment. All 13 cases raised `UnboundLocalError`. A score of zero in both runs hides the increase in runtime errors. The retry used a return statement where an expression was required. The validator rejected it. Total generation took 47.77 seconds of 180. No further attempts were made.

Both containers confirmed cleanup. An offline replay reconstructed both prompts, the edit, test comparison and rejection using recorded responses. All nine frozen file hashes matched after the run. Receipt `.cache/m10/expressions-5eb2ec58b6bc44e1a5a9ca0d04b35f4e.json`, SHA-256 `5386aad3f3a439683f9db3db1769f172dbc7e9d304bcef560f8738ab99b911d1`.

Keep this failed run separate from later development. A future diagnostic should flag obvious reads of uninitialized locals before execution. The underlying exercise also requires handling empty inputs, tracking each tile once and returning a complete chain. A local initialization fix alone cannot establish correctness.

## Local read diagnostic, 14 December 2026

The original frozen runner is preserved byte for byte in check_expression_repair.frozen.txt in this directory. Use the following command for the separate diagnostic experiment.

    python scripts/check_expression_repair.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 dominoes --check-locals

The checker inspects compiled CPython 3.13 instructions without executing the candidate. It reports a checked local read before any observed store in the same function. It deliberately skips uncertain cases after a possible store. This does not prove that every path initializes every variable. Ordinary project proposals show warnings. Only this opt-in benchmark rejects newly detected warnings and feeds them back to the model.

The 0/13 baseline reproduced with cleanup confirmed. The first edit matched the frozen candidate exactly. Both attempts read start in its own initializer on line 11. The validator rejected both before execution, including the retry after feedback. No new candidate score was observed. Total generation took 63.48 seconds including the original 31.93 seconds. Offline replay verified both diagnostic decisions, the single baseline execution, the new runner hashes and all original frozen hashes using the archived runner. Receipt in .cache/m10/locals-4e56cc1e8c974ad7a2f943dfafe5f0a4.json. The task remains unsolved.

## Excluding rejected edits, 14 December 2026

Run the following from the project environment with WSL access.

    python scripts/check_expression_repair.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 dominoes --exclude-rejected

When a local read warning appears, the benchmark rechecks each validated edit separately against the original source. It removes labels that independently introduce warnings from the retry prompt and from the validator's allowed set. Unrelated labels remain available. If the original focus is exhausted, the benchmark stops. Errors caused only by interacting changes may be hard to attribute. Local checks still apply to the combined candidate. The single retry shares the original 180-second generation limit.

Both development runs reproduced the same initial L11 failure as the previous trial. The validator blocked it before execution. The first retry prompt listed original expressions next to their labels. Qwen copied all 11 unchanged expressions, exceeding the four-edit limit. No candidate ran. Combined generation took 55.82 s. Receipt in .cache/m10/alternative-fc4e3791dbd744dd92f0fdd5d53db5f5.json.

The revised prompt requested one change using a labeled source listing. Qwen changed L34 from dfs(num, []) to dfs(start, []). The original L11 remained intact. Both baseline and candidate produced the same 12 assertion failures and one empty-input error, 0/13. Total generation was 41.46 s including 31.93 s of original generation. All containers confirmed cleanup. Offline replay reproduced the final prompts, decisions, comparison and test identities. Receipt in .cache/m10/alternative-2df962f092e04a36a0efa72da7c6fcd3.json.

The retry restriction worked. The exercise remains unsolved. Next evaluate a separate whole-function repair because a single expression is poorly suited to correcting tile reuse, orientation, empty inputs and chain closure together. Preserve the failed results.
