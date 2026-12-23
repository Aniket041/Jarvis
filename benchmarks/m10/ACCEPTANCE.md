# Milestone 10A supplementary acceptance contract

Frozen 2026-12-13 before the first run. Codex is the designated internal reviewer. These black-box expectations are specified separately from the candidate code and development test logic. No outside author or model-qualification credit is claimed. Keep the reviewed order modules and storefront patch unchanged.

## Storefront

Use the original catalog at c7cb6d5bfd6ea3aed768634ebbcb98cb7a523712. The following expected IDs were transcribed from the product data. Do not compute them with the candidate or the development matcher.

| Query | Expected catalog IDs in order |
| --- | --- |
| Mixed case kitchen surrounded by tab and spaces | LS4PSXUNUM, 9SIQT8TOJO, 6E92ZMYYFZ |
| kitche | LS4PSXUNUM, 9SIQT8TOJO |
| outfits | OLJCESPC7Z, 1YMWWN1N4O |
| Salt & Pepper | LS4PSXUNUM |
| TOPS | 66VCHSJNUP |
| footwe | none |
| 57 oz (1.7 l) | 9SIQT8TOJO |
| apostrophe and double quote plus markup | none |
| nonbreaking spaces only | all nine in original order |

Run these nine requests twice in opposite order through the real HTTP frontend and catalog RPC under /shop/. Require 200, exact results, trimmed decoded GET form, correct heading and empty state. Keep the 13 development checks. All 31 requests must take at most 2 s each. Use the existing two CPU, 2 GiB memory and 600 s process limits, both Go builds and tests, four restored hashes, preserved unrelated edit and successful container cleanup. Swap enforcement is outside the claim.

## Concurrent retries

Use stock 5. Release four requests together and compare all four replies and the final stock against the set of valid serial executions of that workload. Use all 24 permutations, tracking only contractual successful debits and their original receipts. Cover same-key conflicts, insufficient stock, mixed retries and independently invalid quantities. Run 100 batches per scenario. Replay every successful request after the batch. Each batch must complete within 3 s under the existing 30 s runner, one CPU and 128 MiB address-space cap. Require cleanup. A forced overlap must expose the unlocked starter and pass with the reviewed implementation. Retain the original contention and performance checks.
