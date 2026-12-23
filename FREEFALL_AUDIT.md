# Freefall integration review

19 December 2026 · Windows · Milestones 11B and 11C

**Keep JARVIS as the application.** Reuse selected Freefall planner and safety behavior inside the existing local screen session. The first deliverable should be a multi-turn preview that stops on refusal, ambiguity or stale evidence. Leave live input disabled.

## What was checked

The [existing adaptation source](https://github.com/walidboulanouar/freefall/tree/8fc22dd0255aebf05d1aa777dd2920ebdcdd472a) and [audited main revision](https://github.com/walidboulanouar/freefall/tree/67d375713405aab12cea4bc5eadab121d822af71) are separate checkouts. The earlier frame gate has its own provenance in [THIRD_PARTY.md](THIRD_PARTY.md). The [inventory](FREEFALL_INVENTORY.csv) compares tracked paths and Git object IDs between upstream revisions. It does not measure equivalence with the JARVIS port.

| Evidence | Result |
|---|---|
| Full tracked tree | 763 to 770 paths. 725 unchanged, 38 modified, 7 added, none removed. All 28 paths under clients/windows unchanged. |
| Static Python syntax scan | 347 files parsed, including 107 under src and 227 under tests. No upstream code executed. |
| Focused source review | Planner, commands, Windows UI Automation and background routing, safety decisions, session feedback, routine recording, provider boundaries and relevant regression tests. Other paths received inventory coverage. |
| JARVIS baseline | 29 Python files under jarvis/freefall including its initializer. 97 focused tests passed for screen, Freefall adaptations, sandbox monitor and guest probes. Prior full suite passed 482. |
| Scope limits | No upstream executable, dependency installation, comparative speed benchmark, live input, or proof of Windows feature parity. This is an integration review, not a security certification. |

## Why selective reuse

The [package metadata](https://github.com/walidboulanouar/freefall/blob/67d375713405aab12cea4bc5eadab121d822af71/pyproject.toml) describes the Windows CLI as experimental. Its exact dependency pins conflict with [requirements.txt](requirements.txt). Installing both directly into the same environment would require resolving these pins.

| Package | JARVIS | Freefall |
|---|---|---|
| certifi | 2026.10.23 | 2026.11.20 |
| httpx | 0.28.1 | 0.29.0 |
| pydantic | 2.14.3 | 2.14.4 |

Keep JARVIS wake words, voice, memory, app catalog, confirmation flow, local Ollama and VM runner. Exclude upstream account, remote provider, update, telemetry and server startup paths from the screen runtime. Explicitly test that ambient provider keys cannot route any frame, OCR text, decision or voice outside the computer. Preserve the [MIT notice](THIRD_PARTY.md) and record the source revision for each new adaptation.

## Integration map

Upstream paths below refer to the audited revision under `src/freefall/` unless otherwise indicated.

| Area | Existing JARVIS evidence | Next change and acceptance check |
|---|---|---|
| 11A observation | [screen_demo.py](jarvis/screen_demo.py), [uia_win.py](jarvis/freefall/uia_win.py), [screen_guide.py](jarvis/screen_guide.py) | Keep selected-window capture, redaction and local answers. Treat visible instructions as data. Regress hidden, closed and password-field cases. |
| 11B Windows safety | [safety_gate.py](jarvis/freefall/safety_gate.py) already assesses commands and finalizes live confirmations. | Compare new `safety/gate.py` normalization and Windows deny rules with local decisions. Port defensive coverage with benign controls and denial fixtures before live testing. Never loosen existing refusals. |
| 11B planner | [screen_plan.py](jarvis/screen_plan.py) consumes one confirmed preview. [stream_guard.py](jarvis/freefall/stream_guard.py) addresses duplicate stream chunks. | Adapt [brain/loop.py](https://github.com/walidboulanouar/freefall/blob/67d375713405aab12cea4bc5eadab121d822af71/src/freefall/brain/loop.py) turn budgets, repeat and refusal accounting. Chunk deduplication alone cannot detect repeated decisions on later turns. |
| 11B app feedback | Current previews simulate events. The HUD accepts Guide and Dry-run. | Adapt `act/executor.py`, `server/dispatch.py`, `server/session.py` and `brain/prompt.py` together. Distinguish app, folder, URL and draft observations. Require a verified window before continuing. Never reopen an app just because it stayed behind another window. |
| 11B mode controls | [screen_guide.py](jarvis/screen_guide.py) has an acting lock and optional input monitor. [background_win.py](jarvis/freefall/background_win.py) targets a window and process. | Keep Background and Drive unavailable until the HUD starts an explicit session with takeover monitoring, visible Stop and confirmation. Recheck identity, focus, geometry, display and control immediately before each step. Refuse unsupported shortcuts without escalating mode. |
| 11B application evidence | [SCREEN_PREVIEWS.md](SCREEN_PREVIEWS.md) records Chrome, fixtures and guest Notepad. | Run the separate Calc DVD, check the unchanged workbook and VM reset. Add cell identification, window movement, scaling and independent outcome checks. Window scrolling alone cannot qualify spreadsheet control. |
| 11C recovery | Upstream `tasks/routines.py` records acknowledged steps and resolves them against an element table. | Build a local per-task record with intended effect, step ID and verified result. Resume by inspecting actual state. If a side effect is uncertain, ask before retrying. Store no screenshots, credentials or raw field contents. |
| 11C completion | Upstream `Brain._verify_done` uses a model decision. | Check workbook values and report contents against known fixtures. Test delayed startup, missing input, midway cancellation, correction and resume without duplicate output. A planner's success claim alone cannot pass. |

## 19 December verification

Ported the Windows deny-only checks from 67d3757. All 14 benign text controls retained their original decisions and all seven prior denials remained blocked. An eighth indirect deletion fixture is now denied. All checks used simulated events. The independent local planner restricts model output to a visible button number or refusal. A first local model test timed out cold at 30 seconds. The per-request timeout is now 55 seconds within the plan deadline. A warm repeat passed 6/6, including the two-goal selection in 1.66 seconds. The HUD test passed three separate simulations, cancellation and unchanged READY state. No cold-start improvement is claimed.

## First implementation batch

1. Freeze existing safety decisions in local tests and compare the updated Windows rules. Include benign filenames and ordinary text to catch overblocking.
2. Add a dry-run-only planner with a fake local provider and synthetic observations first. Use the upstream starting limits of six turns and 120 seconds. Stop after three entirely refused turns. Stop immediately on a safety denial, Stop, user takeover, target loss or ambiguous controls.
3. Adapt cases from `tests/test_planner_repeats.py`, `test_refused_turns_stop_1226.py`, `test_background_open_note.py`, `test_stop_before_send.py` and `test_local_planner_keeps_jobs_local_1220.py`. Verify no duplicate event, no external provider and no operating-system input. A dry run must report only simulated steps.
4. Connect that tested path to the local HUD. Keep Calc acceptance separate so a VM issue cannot block planner development. Record elapsed time, refusals, interventions and verified outcomes before claiming any speedup.

Reproduce the inventory by comparing `git ls-tree -r HEAD` in each pinned checkout by path, mode and object ID. The local cached sources are under `.cache/freefall` and `.cache/freefall-audit-67d3757`. Use only project tests for the local baseline.
