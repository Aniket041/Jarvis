# Bookstore repair development check

This retired exercise cannot earn fresh evaluation points. Use the pinned local archive, Qwen2.5-Coder 7B and the existing network-disabled WSL runner. Run from the project root in the project environment.

    python scripts/check_repair_transfer.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 book-store --structured

The command audits the original receipts and checks the pinned prompt and local model digest. It reproduces the original failure before generating a replacement. Each run counts 30.375 seconds of original generation toward the 180-second limit. Only an invalid or structurally unchanged response with time remaining gets one retry. The runner checks original test identities, scores and cleanup. The structured mode accepts one complete Python file as a JSON array of lines under the source key.

Append `--guided-bookstore` for a separate assisted experiment. This version omits the failed implementation and supplies the algorithm, group prices and output units. It allows Ollama to select GPU placement. Do not attribute any difference to a single change.

For a changed candidate, run `python scripts/check_bookstore_cases.py PATH_TO_RESULT_JSON`. The additional oracle enumerates every possible first group containing a fixed available title. Every valid partition includes such a group, so recursively taking the minimum covers every partition. For each of the 243 ways to choose zero, one or two copies of five titles, check ascending and descending basket order. These 486 comparisons include some identical orders.

## Internal review, 14 December 2026

The baseline passed 1 of 20. The first structured run returned lines with newline delimiters and repeated the faulty recursion. The validator rejected it. The remaining retry timed out and no repair was accepted. The recorded total including process teardown was 180.023 seconds. Receipt in `.cache/m10/transfer-ab051d0d018f4a4c89e7c2bf8917c229/result.json`. The later schema explicitly excludes line delimiters. The first guided launch failed to allocate host memory with the original fixed GPU setting.

The guided rerun used automatic placement. First response again contained trailing line endings. The retry produced valid Python but passed 0/20 in 163.443 seconds combined, losing the empty basket case. The memoized function received lists. The implementation also multiplied a group price by all selected copies and discarded remaining copies. Both baseline and candidate containers cleaned up. Receipt in .cache/m10/transfer-74e8f9e6bf4c47d3934c2c56582bc81c/result.json.

The assistant-written bookstore_assisted.py uses an immutable descending count tuple and consumes only one copy from each selected title. For any chosen group size, one may select the most frequent titles first. If a group contains a less frequent title instead, another group must contain the more frequent title without the less frequent one. Swapping those two copies preserves group sizes and discounts. The search tries all group sizes. This recursive solution is for the development workload and may reach recursion limits on very large baskets.

Run python scripts/check_bookstore_cases.py --assistant to verify the separate solution. All 20 public tests and 486 price comparisons passed with cleanup confirmed. Receipt in .cache/m10/bookstore-check-9e4e5e88d6514f2885025a51e2f1e4a5.json. No model credit.

A later opt-in --allow-terminated experiment accepts one terminal LF or CRLF per array item if every item is terminated. Embedded and multiple line breaks remain invalid. Unit tests passed. Neither recorded run used this option. Project editing behavior is unchanged.

## Cache diagnostic experiment, 14 December 2026

The static check found both list arguments to min_partition on line 9 of the failed guided repair. For the separate assisted experiment, append --guided-bookstore --allow-terminated --cache-feedback .cache/m10/transfer-74e8f9e6bf4c47d3934c2c56582bc81c/result.json to the structured command above. The harness passes the diagnostic messages and cache guidance without the assistant solution. It rejects obvious mutable arguments before execution, within the original one-retry limit. Unknown types and indirect calls still require runtime tests.

The guided whole-module experiment reproduced 1/20. A stray brace invalidated the first candidate. Its one retry switched to tuple keys, eliminated the cache error and passed 3/20 in 136.967 seconds combined. The remaining assertions failed on prices. Receipt in .cache/m10/transfer-4d4e3294b3094c9592e82ead049db249/result.json.

A separate assisted experiment targeted group_cost and remaining_counts with task-specific instructions. The first reply combined statements on one line and mishandled zero counts and ordering. The follow-up gave explicit filtering and sorting hints. Both replies were originally rejected for returning a single array element. The revised parser checks exactly two assignment statements and their targets using the syntax tree. Replaying the second response passed all 20 original tests plus 1,410 ordered price comparisons. These include the original 486 and 462 sorted count profiles from zero to six copies per title in two basket orders. Some cases overlap. The model sorted only the decremented prefix before concatenation. Finite tests do not prove correctness for all sizes. Cleanup was confirmed. The 152.334 seconds of cumulative generation include two extra guided calls outside the original retry protocol. No qualification credit.

Run python scripts/check_bookstore_patch.py .cache/m10/transfer-4d4e3294b3094c9592e82ead049db249/result.json --replay .cache/m10/bookstore-study-d2820c9f71694887a70f8d8e44b2fd11.json to repeat the extended check. First patch receipt bookstore-study-6a56c3fd3425462eb5345be3750cfdbe.json. Extended verification bookstore-check-3ea91ab7aa9f4a27b6ce83e42b5adb75.json. Both are under .cache/m10.
