# Whole-function repair on retired Dominoes

Run from the project environment with the pinned exercise archive, local Qwen2.5-Coder 7B and the prepared WSL runner.

    python scripts/check_domino_function.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644

The benchmark checks the original module in a network-disabled container. Qwen receives the exercise contract, the return format and public failure diagnostics. It generates a complete replacement function. Syntax-tree checks require the original function signature and preserve surrounding code. The validator rejects obvious reads of uninitialized local variables. Valid replacements run only in the isolated runner. Project files are never patched by this experiment.

The trial allows two generation attempts in total, with a combined 180-second limit including 31.93 seconds for the saved baseline generation. The timer excludes isolated test execution. A late response is discarded. The process can take longer to return control if the host pauses. All 13 public tests and 462 additional checks must pass with confirmed cleanup. Results from this retired task cannot earn fresh qualification points.

## Independent checks

Generate every multiset of zero through five tiles from the six possible unordered pairs of values 1, 2 and 3. Reverse alternate input tiles. The oracle tests even vertex degrees and connectivity among used vertices. A second exhaustive search in the project tests verifies all 462 expected outcomes. The isolated checker accepts any closed chain that preserves tile multiplicities and joins adjacent ends, including the final join to the first tile. Empty input requires an empty list and impossible chains require None. The extra checks cover one input order per multiset.

## Results

The original scored 0/13 and 4/462. The first run recorded 565.58 seconds combined after a long timing gap. Generation timed out and no candidate was accepted. Receipt in `.cache/m10/domino-function-9fbae8007ec64fb59213f67591cb5fd6.json`.

## Restart and control, 15 December 2026

The separate restart reproduced 0/13 public and 4/462 supplemental. The generated replacement reached 8/13 and 401/462. It detects successful searches but discards the constructed path and repeats a tile in the returned list. Five public tests failed. The saved baseline took 31.93 seconds, generation took 93.22 seconds and the retry timed out after 54.91 seconds. The recorded total including teardown was 180.05 seconds. No late output was accepted.

Run the independent replay with the following command.

    python scripts/replay_domino_function.py .cache/m10/domino-function-f20880faa36c407bac8ddd5b61ccd211.json

| Implementation | Public | Solvable including empty | Impossible |
| --- | ---: | ---: | ---: |
| Pinned reference control | 13/13 | 80/80 | 382/382 |
| Unchanged Qwen candidate | 8/13 | 19/80 | 382/382 |

The reference was used only after generation. Each replay ran in its own network-disabled container and reproduced aggregate scores across two passes. All container cleanup checks passed. Receipt in .cache/m10/domino-replay-44b17223cbac426fa3efc73c6b0c4400.json. This trial failed the all-cases requirement. Keep it separate from any follow-up using algorithm-specific guidance.

## 2026-12-15 guided path trial

    python scripts/check_domino_function.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 --guided-path
    python scripts/replay_domino_function.py .cache/m10/domino-guided-2b8e2698da504e128aa8226694bd1b08.json --assistant-control

| Implementation | Public | Solvable including empty | Impossible |
| --- | ---: | ---: | ---: |
| Guided Qwen | 12/13 | 66/80 | 247/382 |
| Assistant control | 13/13 | 80/80 | 382/382 |
| Pinned reference | 13/13 | 80/80 | 382/382 |

The guided prompt included algorithm advice. The first answer checked whether either end matched, then tried both orientations. This admitted broken links and reduced the supplementary score from 401 to 313. The retry timed out at the shared 180-second limit. Replay reconstructed the last executed candidate and verified its scores in isolation. The separate domino_assisted.py control only appends a tile with a matching left end. Neither control was included in the prompt. This retired exercise earns no qualification points.

Replay receipt in .cache/m10/domino-replay-7880c38e322f4834b7da10c9086c1d0c.json.

## 2026-12-15 broken-link retry

    python scripts/check_domino_function.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 --guided-path --link-feedback
    python scripts/replay_domino_function.py .cache/m10/domino-guided-link-e50a152e6dfe4bc7b279970d1f7841d5.json --assistant-control

The first prompt and implementation matched the prior guided trial. The isolated probe checked tile counts and values before reporting the first mismatched adjacent pair, including closure. The retry saw (1, 1) followed by (2, 1) and guidance to check each orientation separately. It repeated the exact implementation. Both attempts scored 12/13 public and 313/462 supplementary. Generation took 82.64 and 54.92 seconds, totaling 169.49 seconds including baseline time.

Independent replay confirmed 66/80 solvable and 247/382 impossible. Both controls passed 13/13 and 462/462. Receipt in .cache/m10/domino-replay-3720bfe138c84e6ba3d6533bfb2f11ae.json. Supplemental examples now inform development retries with this flag, so keep these runs outside qualification.

## 2026-12-15 targeted search loop

    python scripts/check_domino_function.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 --guided-path --link-feedback --loop-retry
    python scripts/replay_domino_function.py .cache/m10/domino-guided-link-loop-f180af7d2d814df096ef08f08105354e.json --assistant-control

The first candidate scored 12/13 public and 313/462 supplemental. The retry received the broken pair, loop source and explicit orientation guidance. It reproduced the same syntax tree. The validator rejected it before execution. Total generation including baseline took 122.59 seconds. No additional attempt was made.

Replay of the only executed candidate confirmed 66/80 solvable and 247/382 impossible. The pinned and assistant controls each passed all 475 checks. Receipt in .cache/m10/domino-replay-3b4f8c8d47f14ae7afb6a3dc32068192.json. Successful loop insertion was exercised with a test fixture only. This retired trial earns no qualification credit.

## 2026-12-15 header-only retry

    python scripts/check_domino_function.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 --guided-path --link-feedback --loop-retry --header-only
    python scripts/replay_domino_function.py .cache/m10/domino-guided-link-loop-header-ce85ee2725994ae0970e0f9f33b76412.json --assistant-control

The first candidate matched the prior loop trial (12/13 and 313/462). Only the loop body was removed from the retry prompt. The model checked orientation but called undefined recursive_search and used remaining.pop(i) during iteration. Two attempts took 113.56 seconds of generation including the baseline.

Independent isolated replay confirmed 4/13 public, 4/80 solvable and 20/382 impossible. Both controls passed all 475 checks. Replay receipt in .cache/m10/domino-replay-bf751315c5f645bfbff6a899a23f60f1.json.

After the trial, added a narrow direct-call vocabulary and checks for common mutating methods on remaining. Feeding both saved responses through the updated runner with recorded execution results rejected the retry for both errors before another execution. Historical replay still reconstructs the original candidate. These checks do not cover arbitrary aliases or all mutations. No fresh evaluation credit.

## 2026-12-15 exact helper guidance and duplicate fallback

    python scripts/check_domino_function.py .cache/m10/external-b73b3cf17fc94ce4bb00cf6458745644 --guided-path --link-feedback --loop-retry --header-only --helper-hint
    python scripts/replay_domino_function.py .cache/m10/domino-guided-link-loop-header-helper-b466b215f4e34dd59090442dffb16fb7.json --test-trim --assistant-control

The first candidate matched the previous trial. The retry received the exact recursive call with sliced arguments and instructions to preserve both lists. Two attempts consumed 119.13 seconds including baseline generation. The model used the matching orientation and correct helper but also returned a trailing return None already present after the loop. Strict validation rejected the extra statement.

| Isolated replay | Public | Solvable | Impossible |
| --- | ---: | ---: | ---: |
| First candidate | 12/13 | 66/80 | 247/382 |
| Saved retry with duplicate removed | 13/13 | 80/80 | 382/382 |
| Pinned reference | 13/13 | 80/80 | 382/382 |
| Assistant control | 13/13 | 80/80 | 382/382 |

Replay receipt in .cache/m10/domino-replay-d45893b4964c40818df346f113263acb.json. No additional model calls. The opt-in --trim-duplicate mode accepts only the redundant final literal when the same fallback already follows the loop at matching indentation. The original strict result remains unchanged. This guided retired exercise does not establish independent transfer or earn fresh points.
