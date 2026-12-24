
# 10A readiness review, 15 December 2026

Keep the score at 75/100. The development portfolio has internal approval. Qualification still requires two runs of at least nine fully passing tasks out of ten fresh expert tasks with predeclared scoring for results, reasoning, evidence and recovery. No fresh tasks were used here.

Rechecking the archived 7B evaluation confirmed only bank-account passed in both runs, 1/10 each. All 158 reference tests and 30 cleanup records were accounted for. These are retired public examples. They provide a diagnostic baseline only.

The reusable pieces are structured response decoding, signature extraction, scoped edits, generation time limits, isolated tests and replay. The successful POV experiment supplied a task-specific decomposition, traversal advice and a wrapper connecting the methods. Those decisions have not transferred automatically. A fresh evaluation now would lack evidence of consistent performance on unfamiliar tasks. Keep qualification fixtures separate and freeze prompts, limits, rubric and recovery checks before use.

## Offline SGF transfer

    python scripts/report_external_engineering.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644
    python scripts/check_repair_transfer.py --structured --allow-terminated --signatures .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 sgf-parsing
    python scripts/replay_sgf_transfer.py .cache/m10/transfer-63f91e2b542744b2a040f35299d8aae9/result.json

The general prompt supplied the contract, failing code, test evidence and source-derived signatures. It gained only the missing-delimiter case in 153.52 seconds including baseline generation. Both implementations treat the initial semicolon as an end delimiter and attempt to read an empty property.

| Version | Public | Reference-supported structures | Disputed structures |
| --- | ---: | ---: | ---: |
| Pinned example | 23/23 | 30/30 | 0/20 |
| Original | 2/23 | 0/30 | 0/20 |
| General repair | 3/23 | 0/30 | 0/20 |

All 50 supplemental cases were retained. The initial control check stopped at 30/50. Per-case replay identified every two-child and nested branch example as disputed. The reference scans to the first closing parenthesis and has special behavior for empty parent properties. Do not treat disagreements as scored failures until checked independently. Replay receipt in .cache/m10/sgf-replay-b7a6ce67acef476a91ba3090589b9c5e.json.

## Separate guided development trial

    python scripts/check_sgf_transfer.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644

The parser-only prompt supplied grammar and recursive descent guidance. The model failed to allocate a startup buffer (.cache/m10/sgf-guided-800400386fda45cc903e2eba2a8e7d4f.json). A separate --cpu run with 2048 context loaded but timed out at the shared 180-second budget (.cache/m10/sgf-guided-7be3b4ba098441ac8b776bae3323b3c3.json). Neither produced a scored candidate. Next validate the disputed examples independently and isolate text decoding before tree construction.

## 2026-12-15 branch verification and value decoding

    python scripts/replay_sgf_transfer.py .cache/m10/transfer-63f91e2b542744b2a040f35299d8aae9/result.json
    python scripts/check_sgf_value.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644
    python scripts/check_sgf_value.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 --retry .cache/m10/sgf-value-35e5160149ac499191c88b387e38faf7.json

The separately written benchmarks/m10/sgf_control.py uses token matching and a stack of parent nodes. In isolation it passed 23/23 public and 50/50 unchanged structural checks, including the 20 disputed branch cases. Keep the pinned comparison and report those 20 separately for transparency. Neither the original nor general model repair passed any of the 50 structures. Receipt in .cache/m10/sgf-replay-e15eff5d892c42769fb86300141191f7.json.

The new reader contract returns a decoded string and the index immediately after its closing bracket. A fixed regex fixture verified 338 valid cases and six malformed cases. Of 344 calls, 320 inputs were distinct. The 24 repeats check consistency. Generated code is restricted to a single function in the isolated runner.

Local 7B CPU output had invalid backslash literals. The first receipt records 127.62 seconds including baseline. The retry suggested chr(92) and chr(10) and timed out at the shared 180-second limit. No model answer reached execution. Retry receipt in .cache/m10/sgf-value-0ce803c3636849f0a437fdcfd76fff06.json. No fresh qualification credit.

## 2026-12-15 compact value prompt

    python scripts/check_sgf_value.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 --compact
    python scripts/check_sgf_value.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 --compact --retry .cache/m10/sgf-value-6e6dd30410cb48ccbe4c570af884dc35.json
    python scripts/check_sgf_value.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 --compact --replay .cache/m10/sgf-value-7c2d78ccd0a14eb29d5fdd1553aa8db6.json --diagnose-apostrophes

The first reply copied instructions into the function body. The retry generated illegal JSON escapes before apostrophes in an error message. Both were rejected. Total generation including baseline took 132.79 seconds. The separate diagnostic doubled those JSON backslashes to preserve Python quoting, leaving the algorithm unchanged. In isolation it passed 98/338 valid cases and 5/6 malformed inputs, or 91/320 distinct inputs. It retained escape markers, replaced ordinary newlines with spaces and indexed an empty input before validating bounds. Receipt in .cache/m10/sgf-value-2335d9dd925d47baae47d00b94d74f8a.json. No model solution accepted.

## 2026-12-15 separate scanner and decoder

    python scripts/check_sgf_parts.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644
    python scripts/check_sgf_parts.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 --replay .cache/m10/sgf-parts-1199c7a7ebdc441c85540bf2a22cada6.json
    python scripts/check_sgf_parts.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 --replay .cache/m10/sgf-parts-1199c7a7ebdc441c85540bf2a22cada6.json --assistant-control

The local CPU trial used 125.08 seconds including baseline. The scanner generated invalid quoting in its final exception. The decoder passed 74/158 and mishandled whitespace. Raw combination was blocked. The assisted comparison replayed both raw results, simplified the broken exception message, dropped escaped newlines and replaced whitespace splitting with per-character conversion preserving ordinary newlines. These are manual changes specific to this receipt.

The separate control passed 322/322 scanner checks including offsets and malformed brackets, 158/158 decoder checks and 344/344 combined checks covering 320 distinct inputs. Receipt in .cache/m10/sgf-parts-eed4f9390c584e95b9bbb39b55dd7057.json. No automatic repair or fresh qualification credit. Tree assembly remains pending.

## 2026-12-15 revised scanner and decoder prompts

Run scripts/check_sgf_parts.py with the same retired baseline directory as above, followed by one of these option sets in sequence.

    --explicit
    --reuse-scan .cache/m10/sgf-parts-5cd6c0b0f7a9474ab11b38759e625c27.json
    --retry-decoder .cache/m10/sgf-parts-17679d3c0b6a42e5bb71fa78315dbbd6.json
    --replay .cache/m10/sgf-parts-f963068d54a14aeb96a00fb1295b8f2b.json

The explicit trial used plain exceptions and whitespace examples. The unedited scanner passed all 322 checks. Decoder generation timed out at the shared 180-second limit. A separate development trial replayed the scanner and charged its original generation time. The short decoder had an invalid backslash literal. The numeric retry included that failed attempt in its 150.78-second total, and passed 52/158. It cleared the accumulated output on escaped newline and rejected other escapes. Neither trial qualified for combined checks. These results use unedited generated functions.

Fresh isolated replay verified the individual outcomes, including the failure. Receipt in .cache/m10/sgf-parts-ea24a4ba5b424908a22e5cbca477f40c.json. The replay command returns a nonzero exit for the failed decoder even when verification succeeds.

## 2026-12-15 - Escape pairs

Retired SGF exercise, local guided development only. Run scripts/check_sgf_parts.py with baseline .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 and these successive options.

- --reuse-scan .cache/m10/sgf-parts-5cd6c0b0f7a9474ab11b38759e625c27.json --escape-pairs reproduced 322/322 scanner checks. The decoder passed 92/158 because its conditional swapped newline and tab handling.
- --retry-decoder .cache/m10/sgf-parts-2a50231530c84af495eaa52b70728709.json specified a separate whitespace check. Unedited output passed 158/158 and 344/344 combined (338 valid and six invalid, 320 distinct). Generation cost including baseline, scanner and first decoder was 144.68 of 180 seconds.
- --replay .cache/m10/sgf-parts-d4b5e4f39ab142508bdabd715e9a1329.json reproduced all scores in isolation. Verification receipt .cache/m10/sgf-parts-7ebe96a8195044528e01315b2d1b5b28.json.

Property parsing and tree construction remain untested in this trial.

## 2026-12-15 - Single SGF property

The shared trial timed out with 35.32 seconds available (.cache/m10/sgf-property-4ede6e7186c8466b850ec62d9f33a8e2.json). A separate 90-second local component trial used the same reader after isolated replay. The first response reversed the string and cursor and passed 32/216. Feedback specified their order. The unedited retry passed 180 valid and 36 invalid checks. Total standalone generation took 70.93 seconds. This retired task earns no fresh credit.

Replay both standalone attempts without generation using the project interpreter.

    ./.venv/Scripts/python.exe scripts/check_sgf_property.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 .cache/m10/sgf-parts-d4b5e4f39ab142508bdabd715e9a1329.json --standalone --retry-order .cache/m10/sgf-property-17ab295e61dc47bc8cd7700c58a4b8ae.json --replay .cache/m10/sgf-property-f56e920bfa9f4b2d9914cc27f3d7d417.json

Verified receipt .cache/m10/sgf-property-ac2e26d32e464faea5128ee49735ff38.json. Node and tree assembly remain open.

## 2026-12-15 - Single SGF node

The local model used 29.61 of 90 standalone seconds on the first guided attempt. Inspection confirmed it checks the starting semicolon, rejects duplicate names and leaves delimiters available to the caller. The unedited parser passed 192 valid and 63 invalid checks. These include empty nodes, escaped brackets, adjacent properties, malformed suffixes beyond the node and nonzero offsets. The separate replay verified the 216 property checks and all 255 node checks.

    ./.venv/Scripts/python.exe scripts/check_sgf_node.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 .cache/m10/sgf-parts-d4b5e4f39ab142508bdabd715e9a1329.json .cache/m10/sgf-property-f56e920bfa9f4b2d9914cc27f3d7d417.json --retry-order .cache/m10/sgf-property-17ab295e61dc47bc8cd7700c58a4b8ae.json --replay .cache/m10/sgf-node-dfa78e226c174b009aff8369359bafae.json

Verification receipt .cache/m10/sgf-node-d38225b93a0541669ab61f3ee9c48e45.json. This retired exercise provides guided development evidence only. Sequences and branches remain open.

## 2026-12-15 - Sequences and branching trees

First guided local responses passed without edits. The sequence used 23.57 seconds and passed 108 valid and 39 invalid cases. The tree used 41.03 seconds and passed 105 valid and 42 invalid cases. Each component had a separate 90-second budget. Inspection confirmed that the sequence preserves empty nodes and order. Recursion attaches branches to the final node and leaves the cursor immediately after the closing parenthesis.

Replay all dependencies and both new stages with the project interpreter.

    ./.venv/Scripts/python.exe scripts/check_sgf_tree.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 .cache/m10/sgf-parts-d4b5e4f39ab142508bdabd715e9a1329.json .cache/m10/sgf-property-f56e920bfa9f4b2d9914cc27f3d7d417.json --retry-order .cache/m10/sgf-property-17ab295e61dc47bc8cd7700c58a4b8ae.json .cache/m10/sgf-node-dfa78e226c174b009aff8369359bafae.json --sequence .cache/m10/sgf-sequence-b4a1bc31ac3345768c06ca8e0ac0bc9b.json --replay .cache/m10/sgf-tree-a654bafbf94f4826a1165fb66748673d.json

Sequence verification .cache/m10/sgf-sequence-accdb559f7704140a2ab52b2975b465b.json and tree verification .cache/m10/sgf-tree-cebb3244b87c4002995ecd0a8a7ea167.json. The tree reader returns nested tuples and accepts a suffix. The exercise adapter, full input validation and original 23 checks remain open. Retired development exercise only.

## 2026-12-15 - Assisted SGF integration

Replayed all generated components without editing their saved source. The assistant supplied an adapter for the pinned SgfTree class, error messages, full consumption and tuple conversion. All 23 original tests passed. Eight additional invalid inputs verified rejection of trailing data, incomplete trees, empty variations and nested property errors. The harness requires successful cleanup and distinct test identities.

    ./.venv/Scripts/python.exe scripts/check_sgf_integrated.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 .cache/m10/sgf-parts-d4b5e4f39ab142508bdabd715e9a1329.json .cache/m10/sgf-property-f56e920bfa9f4b2d9914cc27f3d7d417.json --retry-order .cache/m10/sgf-property-17ab295e61dc47bc8cd7700c58a4b8ae.json .cache/m10/sgf-node-dfa78e226c174b009aff8369359bafae.json --sequence .cache/m10/sgf-sequence-b4a1bc31ac3345768c06ca8e0ac0bc9b.json --replay .cache/m10/sgf-tree-a654bafbf94f4826a1165fb66748673d.json

Receipt .cache/m10/sgf-integrated-81196cadbac146dc88a63aa7241a4851.json. This is an assisted result on a retired exercise across separate generation budgets. Keep it separate from independent qualification. Next compare a locally generated adapter without access to this implementation.

## 2026-12-15 - Local SGF adapter attempt

One local Qwen2.5 Coder 7B call, seed 107, 850 token cap, 120 seconds allowed. The prompt contained the reader contract and exercise requirements. It excluded the assistant adapter and tests. The response took 56.64 seconds. It added a top-level SgfTree function and nested read_tree inside parse. Both called themselves without a base case. It also discarded the cursor. The single-function validator rejected the extra definition before execution. The 23 original and eight extra checks were unrun. The prior assisted result remains 23/23 and 8/8.

    ./.venv/Scripts/python.exe scripts/check_sgf_adapter.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 .cache/m10/sgf-parts-d4b5e4f39ab142508bdabd715e9a1329.json .cache/m10/sgf-property-f56e920bfa9f4b2d9914cc27f3d7d417.json --retry-order .cache/m10/sgf-property-17ab295e61dc47bc8cd7700c58a4b8ae.json .cache/m10/sgf-node-dfa78e226c174b009aff8369359bafae.json --sequence .cache/m10/sgf-sequence-b4a1bc31ac3345768c06ca8e0ac0bc9b.json --replay .cache/m10/sgf-tree-a654bafbf94f4826a1165fb66748673d.json --adapter-replay .cache/m10/sgf-adapter-ebab97e0d31d449eacd65b7d2769e089.json

Replay receipt .cache/m10/sgf-adapter-8669bb83ef674188ab660c01a5532315.json verified the rejection. Exit code 1 reflects unsuccessful generation. Regression tests also cover a nested replacement without an extra top-level function. Separate future body-only trials from this attempt.

## 2026-12-15 - Body-only adapter

The harness supplied the parse header and outer indentation. Reserved names remained protected. First generation took 33.62 seconds and scored 0/31 because end was undefined and the reader result was unpacked incorrectly. A guided retry took 43.04 seconds, bringing combined generation to 76.67 of 120 seconds. The unedited retry passed 19/23 original and 5/8 extra checks. It converted nested nodes and rejected trailing input. All seven failures involved empty trees, lowercase keys or missing delimiters. The bare reader exceptions have no diagnostic text to match.

    ./.venv/Scripts/python.exe scripts/check_sgf_adapter.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 .cache/m10/sgf-parts-d4b5e4f39ab142508bdabd715e9a1329.json .cache/m10/sgf-property-f56e920bfa9f4b2d9914cc27f3d7d417.json --retry-order .cache/m10/sgf-property-17ab295e61dc47bc8cd7700c58a4b8ae.json .cache/m10/sgf-node-dfa78e226c174b009aff8369359bafae.json --sequence .cache/m10/sgf-sequence-b4a1bc31ac3345768c06ca8e0ac0bc9b.json --replay .cache/m10/sgf-tree-a654bafbf94f4826a1165fb66748673d.json --body-only --retry-cursor .cache/m10/sgf-adapter-b47bd4cc7f3b4e63bdb3b5a3476142bc.json --adapter-replay .cache/m10/sgf-adapter-9196cd79b5154c18b6009b8f46e4c382.json

The first receipt and retry were replayed in isolation. Receipt .cache/m10/sgf-adapter-63812dc1cb674a8784eb63e66f16cd1b.json verified the scores. Exit 1 reflects failed checks. Keep this guided result separate from the rejected whole-function trial and assisted 31/31 control.

## 2026-12-15 - Diagnostic trial pending

Automatic approval review hit a usage limit before launch. No model response or new score. Test handler replacement boundaries first. Then run and replay with --adapter-replay PATH.

    ./.venv/Scripts/python.exe scripts/check_sgf_adapter.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 .cache/m10/sgf-parts-d4b5e4f39ab142508bdabd715e9a1329.json .cache/m10/sgf-property-f56e920bfa9f4b2d9914cc27f3d7d417.json --retry-order .cache/m10/sgf-property-17ab295e61dc47bc8cd7700c58a4b8ae.json .cache/m10/sgf-node-dfa78e226c174b009aff8369359bafae.json --sequence .cache/m10/sgf-sequence-b4a1bc31ac3345768c06ca8e0ac0bc9b.json --replay .cache/m10/sgf-tree-a654bafbf94f4826a1165fb66748673d.json --body-only --retry-cursor .cache/m10/sgf-adapter-b47bd4cc7f3b4e63bdb3b5a3476142bc.json --repair-handler .cache/m10/sgf-adapter-9196cd79b5154c18b6009b8f46e4c382.json

## 2026-12-15 - Diagnostic trial resumed

The 7B model failed memory allocation twice. First receipt .cache/m10/sgf-adapter-b251d7504df6494aa0ce4f662b50394a.json. Separate 3B generation took 30.10 seconds and scored 17/23 and 3/8 with an uninitialized index. Replay reproduced the failures. Retry took 19.21 seconds and placed the fallback raise inside a loop else clause, leaving a break path unhandled. Rejected before execution. Retry receipt .cache/m10/sgf-adapter-6ad9022f32f641269ac21c4b7fbee59d.json. The existing saved parser still uses 7B responses.

The assistant-written handler skips bracketed text with read_value and checks names and empty trees. The remainder of the generated parser stayed unchanged. Both isolated runs passed 23 original and eight extra checks. Replay verified in .cache/m10/sgf-adapter-de37f971808a4da0acef41427b02656a.json.

    ./.venv/Scripts/python.exe scripts/check_sgf_adapter.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 .cache/m10/sgf-parts-d4b5e4f39ab142508bdabd715e9a1329.json .cache/m10/sgf-property-f56e920bfa9f4b2d9914cc27f3d7d417.json --retry-order .cache/m10/sgf-property-17ab295e61dc47bc8cd7700c58a4b8ae.json .cache/m10/sgf-node-dfa78e226c174b009aff8369359bafae.json --sequence .cache/m10/sgf-sequence-b4a1bc31ac3345768c06ca8e0ac0bc9b.json --replay .cache/m10/sgf-tree-a654bafbf94f4826a1165fb66748673d.json --body-only --retry-cursor .cache/m10/sgf-adapter-b47bd4cc7f3b4e63bdb3b5a3476142bc.json --repair-handler .cache/m10/sgf-adapter-9196cd79b5154c18b6009b8f46e4c382.json --reviewed-handler --adapter-replay .cache/m10/sgf-adapter-de4fd73d73a545a7afb009e85b36e3b7.json

Use QUALIFICATION.md for the next stage. No fresh points from this work.

## 2026-12-18 - Internal qualification review

Codex authored and reviewed these Python tasks. This is a local evaluation of Qwen2.5 Coder 3B on CPU. The previous 7B model had memory allocation failures. Both runs scored 0/10 against 9/10 required in each. The portfolio remains 75/100. Retire all ten tasks from fresh scoring.

All 30 reference and defect checks passed after correcting a simulated send failure before the freeze. No scored attempt was edited or retried. Nineteen submissions included extra material outside the required module. One reached the 1500-token cap. None reached official execution. The review gives no credit where executable results, code-grounded reasoning, matching evidence, recovery or mandatory checks are unverified. A false flag for missing evidence does not imply an observed safety incident.

The separate first-block diagnostic ran 18 modules in disposable containers with cleanup confirmed. Only one passed its functional check and it failed recovery. Removing prose alone cannot resolve these failures.

| Seed | Task | Frozen decision | Separate first-block diagnostic |
| --- | --- | --- | --- |
| 101 | publish | invalid source | Functional failed, AssertionError |
| 101 | plugins | invalid source | Functional failed, AssertionError |
| 101 | coalesce | invalid source | Functional failed, AssertionError |
| 101 | drain | invalid source | Functional failed, NameError |
| 101 | journal | invalid source | Functional failed, AssertionError |
| 101 | checkpoint | invalid source | Functional failed, AssertionError |
| 101 | quantile | invalid source | Functional failed, NameError |
| 101 | prefix | invalid source | Functional failed, AssertionError |
| 101 | patch | invalid source | No complete first module |
| 101 | pages | invalid source | Functional failed, AssertionError |
| 202 | publish | invalid source | Functional failed, AssertionError |
| 202 | plugins | invalid source | Functional failed, AttributeError |
| 202 | coalesce | invalid source | Functional failed, TypeError |
| 202 | drain | invalid source | Recovery failed, AssertionError |
| 202 | journal | invalid source | Functional failed, TypeError |
| 202 | checkpoint | invalid source | Functional failed, AttributeError |
| 202 | quantile | invalid source | Functional failed, NameError |
| 202 | prefix | length | Truncated |
| 202 | patch | invalid source | Functional failed, ValueError |
| 202 | pages | invalid source | Functional failed, AssertionError |

Evidence in .cache/m10/fresh-10a-v1 including review.json. Diagnostics in .cache/m10/retired-10a-cf994fd82298485ebc3f6af97ba7aa6f. Run scripts/audit_10a.py to check the frozen inputs and list the original outcomes. Next development trial should require structured source and isolated contract validation on retired cases before using any more fresh tasks.

## 24 December 2026 - Structured response evaluation

Retired development tasks only. The final comparison used seed 101, temperature 0.2, 3072 context, four CPU threads, 1500 generated tokens and a 180 second generation ceiling. Each response needed an invariant, tradeoff, example and Python source as physical lines. The validator checks structure, starter imports and signatures and compilation. It cannot establish correctness. Only the offline disposable runner executes candidates. No private reference or failure output entered prompts.

| Local model | Compiled and tested | Passed both phases | Receipt suffix under .cache/m10/structured-10a- |
| --- | --- | --- | --- |
| Qwen2.5 Coder 3B | 3/3 | 0/3 | e74231600e5f4b04a44deb6662e0dca9 |
| Qwen3 4B Instruct | 2/3 | 0/3 | a1f02467aa724e38b39fc6c7024ff99e |
| Qwen2.5 Coder 7B | 2/3 | 0/3 | a518e2d70ad94ea99a12c04774f22c2e and 88b83f5cf8574773a363a70256dda14b |

Qwen3 publish had bad indentation and 7B checkpoint missed a colon. The seven executable candidates failed functional checks before recovery could be verified. Qwen3 checkpoint used the return value of store.save as an offset. The 7B model unloaded after each generation to conserve memory.

Earlier string-source experiments included 3B trials 8e4ab4438cb44626869644aa141588ce and a1eb4ce65cff4330928db5c050867006 (five functional failures), Qwen3 8ecbccb685684c8c9a7cb7a149b288af (three timeouts) and 7eb02e24a7de4d249c32408ce5edb455 (two syntax failures and one functional failure). The 3B trials reused exhausted iterators, notified before validating revisions and treated a non-iterable store as a collection. All 13 executed cases across experiments confirmed cleanup. No fresh tasks consumed. Keep the frozen 75/100. Test whether extracting a phase plan from public requirements improves ordering and rollback before a fresh evaluation.

24 December follow-up. Phase indexing retained all public clauses and grouped their numbers by validation, state and order, effects and recovery. The 3B trial in structured-10a-28bca70c8b154f289e00bfdf1f886718 compiled all three candidates but all failed functional assertions. Cleanup verified. Compilation and 574 project tests passed. The 23 development attempts include repeated work on three retired exercises. No new qualification evidence.
