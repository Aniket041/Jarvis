# Daily tasks

## 2026-12-25 Milestone 11D — NLU & Intelligent Action Planning

- [x] Implement `jarvis/nlu/` (`normalizer.py`, `entities.py`, `aliases.json`, `intents.py`, `schema.py`, `model_parser.py`, `recognizer.py`).
- [x] Extend `jarvis/plans.py` (`ActionPlan`, `ActionStep`), `jarvis/task_context.py` (`TaskContext`), `jarvis/actions.py`, and `jarvis/chat.py`.
- [x] Add 200-case + 15 held-out evaluation (`scripts/evaluate_nlu.py`, `tests/nlu_eval_cases.py`) and `tests/test_nlu_11d.py`.
- [x] Document architecture and evaluation in `NLU_ARCHITECTURE.md` and `NLU_EVALUATION.md`.
- [ ] Perform live manual acceptance for NLU-routed Chrome/YouTube confirmation, voice NLU, and live Ollama fallback latency.

## 2026-12-25 Chrome search

- [x] Recognize the reported Chrome command, check the installed executable and preview the online search before confirmation.
- [ ] Check live Google and YouTube result pages after explicit confirmation in a restarted JARVIS session.

## 2026-12-25 desktop overlay

- [x] Connected panel, floating orb and voice capsule. Verified native layout, offline controls and launch from the Windows desktop shortcut.
- [ ] Confirm microphone, audible reply and return to standby in the overlay on the next live session. Verify opted-in sign-in startup.

## 2026-12-25 desktop installation

- [x] Built and copied the Windows JARVIS folder bundle. Verified Desktop and Start menu shortcuts using the signed Python runtime. Desktop window responded.
- [ ] Windows Application Control blocked the unsigned JARVIS.exe. Require a trusted publisher build or administrator review before testing the packaged executable and updating shortcuts.

## 2026-12-24 active tasks

- [x] Implement 12B-E project recall, permission controls, background job queue and resource routes. Real local recall and desktop integration passed.
- [x] 12B-E migration and acceptance checks finished. Compilation, 601 tests, live local recall and desktop workflow passed. See REVIEWS.md for limits.

- [x] 12A persistent workspace, local project folders, explicit requirements and notes, task progress and restart recovery. All 584 tests and the Tk check passed.

- [x] Verify exact page navigation, both 47-case written planner runs, HUD routes, sequence and voice draft. Compilation and 566 tests passed.
- [x] Verify the ten-minute monitor expiry and sustained capture backlog.
- [x] Recheck Chrome three times, UIA identity stability, document fixtures, and the spoken English plan draft.
- [ ] Improve localized speech recognition and retest Hindi, Marathi and mixed speech independently of typed planning.
- [x] Confirm guest Calc opens and scroll preview passes. Generic B2 provider failure reset safely. Improve query diagnostics and test missing/ambiguous grids.
- [x] Confirm missing UIA grid in guest. Add read-only IA2 check, temporary idle-sleep protection and bounded 480/490-second extraction. Compilation and 605 tests passed.
- [ ] Testing paused by owner. RAM recovered. On request, recheck 11B Calc B2. The live accessibility fallback has not reached the workbook yet. Verify reset, then run guest selection and 11C sales checks separately.

## 2026-12-23 active tasks

- [x] Add pre-approval RAM waiting, real-time handoff tests and an optional guest-only Notepad selection trial.
- [x] Move the separate sales export to the guest desktop session and distinguish launcher, process and export timeouts.
- [ ] Run the new selection action inside the disposable guest after local approval and verify caret restoration, takeover and reset.

- [x] Verify synthetic English report controls and add the guest Calc CSV check. Compilation and 539 automated tests passed.
- [x] 11B packaged guest import and sample report test passed with simulated export. All 540 tests passed.
- [x] Enable review during low RAM while preserving launch checks. Windows Tk review and cancel verified.
- [x] Separate 11B B2 from the 11C export after the timed-out run and verified reset.
- [ ] Retry the isolated 11B cell check after freeing host RAM (4608 MB needed). Diagnose the separate 11C conversion timeout.

- [x] 11C fixed sample HTML to spreadsheet and report. Test interruption, resume, missing input, cancellation, grouping corrections and no overwrite.
- [x] Check desktop Stop during delayed publication, draft preservation and resume in a disposable workspace.
- [ ] 11C verify the workflow with a real spreadsheet application, delayed app, live speech corrections and broader multi-app recovery.

- [x] Keep long screen text and answers scrollable, discard stale replies on changed observations and verify real OCR transitions.
- [x] Verify Windows HUD and Chrome integration. All 426 project tests passed.
- [x] Milestone 11A Windows Guide voice integration and cancellation passed. User confirmed live transcription and spoken READY.
- [x] 11B single-button simulation with confirmation, target recheck, cancellation, Stop and request-edit takeover tests.
- [x] 11B.1 monitor and fixed offline planner package, VM preflight and simulated cancellation tests.
- [x] Visible VM, standard user, all six guest simulation checkpoints and automatic reset passed.
- [x] Verified Stop test during guest startup and independent snapshot reset.
- [x] Verified the updated CPU and RAM reader against the running validation VM.
- [x] Verified guest login, all six simulation checkpoints, integrated CPU and RAM peak history and clean reset.
- [x] Verified GPU engine readings, single-use approval and cancellation, emergency power-off and reset of the disposable clone.
- [x] 11B.1 Original guest login verified in maintenance and after restore. Full Controls simulation and reset passed.
- [x] 11B simulated button, field and scroll requests in the Windows HUD and disposable Chrome profile. Rejected a moved button and stopped on hidden and closed windows.
- [x] 11B native editor and grid fixtures, movement rejection, simulated DPI changes and manual HUD mouse takeover passed.
- [x] 11B native editor and grid previews passed at 96 and 120 DPI on one Windows display.
- [x] 11B guest transfer succeeded and session mismatch confirmed.
- [x] 11B show RAM shortfall and test cancellation, recovery and desktop handoff with simulated guest checks.
- [x] 11B guest Notepad verified the unique draft, typing and scrolling previews, unchanged content and VM reset.
- [x] 11B verify LibreOffice MSI and prepare isolated Calc preview with automated tests.
- [x] 11B add and unit-test host extraction deadline and Windows Installer diagnostics.
- [x] 11B replace the large MSI transfer with a dedicated verified runtime DVD.
- [x] Recheck Calc preflight after closing speech windows. Powered-off isolated clone passed with 5278 MB available.
- [x] Verify Calc DVD startup, guest login, package checksum and installer launch. Added fixed diagnostics for error 1603.
- [x] 11B verify extraction, live Calc workbook scroll preview, unchanged file and guest reset.
- [x] Build read-only B2 UI Automation check and reject movement and incorrect values in disposable WPF grids at three layout scales.
- [ ] Run updated Calc cell check at guest display scales in a newly opened monitor. Keep live input disabled.
- [x] Add strict JSON source, metadata and starter API checks for isolated retired exercises.
- [x] Compare 3B, 4B and 7B structured responses on retired checkpoint, publish and plugins. All three scored 0/3.
- [x] Index public validation, effect and rollback requirements and repeat retired 3B trial. All three failed functional assertions.
- [ ] Establish reliable one-pass behavior with a stronger local coding candidate before qualifying on unseen tasks.

## 2026-12-17 carry-forward

- [x] Build a read-only Windows screen demo restricted to its own synthetic test window, with a visible capture indicator and stop control.
- [x] Test capture ownership/visibility checks, stop behavior, displayed-frame flow and the full project test suite.
- [x] Fix the vertically inverted preview and verify top-to-bottom pixel orientation with a red/blue fixture.
- [x] Add and test local Windows OCR for synthetic loading/completed/error states; discard in-flight OCR on Stop and clear stale observations when the test window is hidden.
- [x] Add an explicit Chrome-window picker that validates window process identity and keeps capture user-started, local and read-only.
- [x] Confirm Chrome OCR text capture, Stop, and minimized-window handling; user confirmed Stop and minimize behavior on 2026-12-17.
- [x] Adapt and test Freefall's sampled frame-change gate to avoid repeated OCR on stable frames, with a two-second refresh heartbeat.
- [x] Build a draggable, always-on-top violet HUD with compact Start/Stop controls and an expandable screen observer panel.
- [x] Test HUD expand/collapse state and run the complete project test suite.
- [x] Confirm the compact HUD renders from the user-provided screenshot.
- [x] Verified drag handler, expansion and visible control geometry on Windows using a synthetic HUD. Manual visual review is separate.
- [x] Verified COMPLETED and hidden/closed target loss on a disposable local Chrome page.
- [x] Set Milestone 11 target: Windows first, local-only, Freefall-style modes and safety; no remote providers or cross-platform scope.
- [x] Add a read-only Guide mode that answers questions from the active selected window's OCR text using local Ollama only; unit tests verify no action tools and stale-answer discard.
- [x] Live-test the Guide in the expanded HUD with local Ollama; user confirmed it works on 2026-12-17.
- [x] Verified simulated Guide error and Stop during a delayed answer in the real HUD.
- [x] Add a local-only Dry-run that previews proposed steps and cannot execute them.
- [x] Adapt Freefall's MIT-licensed safety gate, command grammar, dry-run executor, acting lock, kill switch, and Windows SendInput/hook primitives into `jarvis/freefall/` (`ScreenSessionController`, `KillSwitch` wired to `screen_demo.py`).
- [x] Adapt Freefall's MIT-licensed Windows UI Automation reader (`uia_win.py`), element-table sanitizer (`elements.py`), Background window-message planner (`background_win.py`), stream guard (`stream_guard.py`), and Windows prompts (`prompt.py`), and wire visible controls into `screen_demo.py` / `screen_guide.py`.
- [x] Compare both pinned Freefall trees and document reuse, dependency conflicts and release checks in FREEFALL_AUDIT.md.
- [x] Review Jiwa Windows and language behavior against JARVIS. See JIWA_AUDIT.md.
- [x] Add foreground identity checks to confirmed launch plans, private UIA identity checks to named previews and three Hindi aliases.
- [x] Add expiring single-use numbered button previews in the HUD. Synthetic Windows badge and expiry checks passed.
- [x] Verify automatic English Tesseract fallback on the four synthetic Windows HUD states with Application Control intact.
- [x] Benchmark bulk capture, frame sampling and three English OCR modes. Validate identical-frame reuse and fresh controls. See [results](SCREEN_BENCHMARK.md).
- [x] Check numbered Chrome overlay and synthetic speech selection. Omit colliding badges and revalidate all eligible buttons.
- [x] Verify foreground identity for both apps in the fixed Hinglish text plan and support Marathi plan separators.
- [x] Add a preview-only comparison of saved settings and temporary language hints on one recording in scripts/preview_spoken_plan.py.
- [x] Reproduce the live Hinglish baseline failure. Verify optional Turbo weights, add recording levels and scope Turbo to a single comparison.
- [ ] Verify real spoken number selection and compare live Turbo transcription. Both base passes missed the live Hinglish plan. Synthetic Hindi and Marathi samples failed with both models.
- [ ] Benchmark any proposed capture or vision replacement against the existing stack.
- [x] Compare Windows safety decisions and test multi-step simulation planning against refusals, duplicates and cancellation. Local Qwen passed 6/6 on a warm run. Windows HUD confirmed three simulated steps and cancellation.
- [x] Add the bounded planner and Background and Drive previews with confirmation, Stop, mode-change cancellation and takeover checks.
- [x] Verify navigation shortcuts, menu and dialog dismissal simulations at 96 and 120 DPI.
- [ ] Keep real desktop input disabled pending guest action tests, focus and independent outcome verification.
- [ ] Extend voice to explicitly controlled task sessions after 11B safety checks. Guide voice is complete.

## 2026-12-15 active tasks

- [x] Add Milestone 11 to the roadmap for live screen understanding, universal GUI automation and advanced autonomous task execution.
- [x] When starting 11A, prepare a read-only Windows demo with a selected test window, visible capture indicator and stop control.

- [x] Rerun whole-function Dominoes and verify the category scores in isolation. Qwen passed 8/13 public tests.
- [x] Test guided path repair separately. Qwen passed 12/13 and 313/462 before retry timeout. Assistant control passed 13/13 and 462/462.
- [x] Verify broken-link feedback on retired Dominoes. Retry returned identical code within budget.
- [x] Test a localized orientation loop retry. The validator rejected an unchanged loop before execution.
- [x] Test header-only retry. It regressed to 4/13. Verified new checks reject both recorded mistakes before execution.
- [x] Test exact search call and unchanged lists. Strict retry rejected a duplicate return. Separate normalized replay passed 13/13 and 462/462.
- [x] Test source-derived signatures on retired POV. Public score rose from 1/15 to 2/15. Generated navigation results did not improve.
- [x] Constrain POV to two navigation method bodies with reproduced failure examples. Model exceeded scope then timed out. Assistant control passed 15 public and 872 generated checks.
- [x] Test split navigation under one budget. Combined code passed 3/15 public, 0/153 root and 209/719 path checks. All inputs preserved. Repair failed.
- [x] Run isolated root repair. First candidate failed all root cases. Retry exceeded scope. Verified unsupported field diagnostics on both saved answers.
- [x] Run and replay --check-fields on POV. Both attempts referenced unsupported attributes and were blocked before execution.
- [x] Test and replay standalone reroot(root, target). Retry passed 3/8 public and 34/153 generated root checks with 153/153 inputs intact.
- [x] Generate and verify edge maps before tree reconstruction. Isolated replay passed 156/156 maps, 8/8 public root tests and 153/153 generated roots with inputs preserved.
- [x] Reuse verified POV root repair. Guided path retry and isolated replay passed 15/15 public and 872/872 generated checks with all input structures preserved.
- [x] Audit 10A readiness and run retired SGF transfer. General repair reached 3/23. Guided trial had a startup failure then a CPU timeout.
- [x] Validate all 20 disputed SGF cases using a separate control. Test standalone value decoding. First response invalid, retry timed out.
- [x] Test compact value prompt. Neither raw answer passed validation. Separate JSON-only correction passed 103/344 checks.
- [x] Split scanning and decoding. Raw scanner failed syntax and decoder passed 74/158. Three assistant changes passed 322 scanner, 158 decoder and 344 combined checks.
- [x] Test revised SGF prompts. Unedited scanner passed 322/322. Decoder timed out, then separate shorter trial had invalid syntax and a 52/158 retry. Combined checks blocked.
- [x] Verified escape pairs and retained prefixes in isolated replay. Scanner 322/322, decoder 158/158 and combined 344/344 after one guided retry.
- [x] SGF property parsing passed 216/216 in standalone replay after guided retry. Shared trial timed out.
- [x] Single SGF node parsing passed 255/255 on the first guided attempt and isolated replay.
- [x] Linear SGF sequences and branching trees each passed 147/147 on first guided generation and isolated replay.
- [x] Assisted SGF integration passed 23/23 original and eight extra checks in isolation.
- [x] Local SGF adapter attempt rejected before execution. Replay confirmed scope violation. Added checks for nested redefinitions.
- [x] Body-only SGF trial and isolated replay completed. First attempt 0/31. Retry 19/23 original and 5/8 extra. Seven diagnostics remain incorrect.
- [x] Handler scope tests and isolated trials complete. 7B load failed, 3B scored 20/31 and retry was rejected. Assistant-written handler passed 31/31 twice.
- [x] Predeclare 10A qualification rules and test reviewed score aggregation on synthetic records.
- [x] Preflight ten locally authored tasks. All 30 isolated calibration checks passed after fixing a checkpoint test. Frozen 3B run manifest in .cache/m10/fresh-10a-v1.
- [x] Reviewed all 20 frozen receipts and 18 isolated diagnostics. Both runs scored 0/10. These tasks are retired.

## 2026-12-14 tasks and carry-forward

Follow [the hybrid plan](HYBRID_PLAN.md). Codex owns implementation, validation, reviews and daily records during active sessions.

- [x] Map the local chat and code proposal calls. Run the 232-test baseline.
- [x] Plan 10A and 10B in parallel, 10C, desktop, multilingual checks and the capstone. Record review ownership and the return-to-offline release gate.
- [x] Add the local provider interface and a fake remote provider. Verify local-only defaults, no forwarding of private context and identical proposal validation.
- [x] Start the synthetic 10B schema and tenant isolation tests alongside the provider work.
- [x] Test SQLite writer contention, idempotent replay and process exit in the disposable pilot.
- [x] Freeze workload and recovery budgets. Run three SQLite load and snapshot restore drills.
- [x] Measure per-writer lock waits and test index migration interruption and rollback targets.
- [x] Test resumable column backfill and process failure during a migration.
- [x] Persist Offline for coding, revoke mock dispatch, reject late results and test a fresh router process without credentials or socket access.
- [ ] Verify full disconnected JARVIS restart including voice, Ollama and the isolated runner.
- [x] Test mock pricing, daily and per-request limits, missing credentials, outages, throttling, cancellation and opt-in local fallback.
- [x] Compare provider terms, pricing and availability. Test an offline Gemini fixture. No live pilot without authorization.
- [x] Run a paired synthetic harness with local Ollama and static fixtures. Report mock results separately from model quality.
- [x] Run the retired bookstore experiment. Model repair failed. Assistant solution separately verified.
- [x] Detect mutable cache arguments and rerun with bounded feedback. Guided whole-module repair passed 3/20. Separate assisted patch passed all checks.
- [x] Generalize targeted repair to Satellite. Focused run passed 9/9 tests and 197 supplementary shapes.
- [x] Freeze and test unchanged Satellite rules on retired Dominoes. Failed 0/13. Invalid retry rejected.
- [x] Add local read warnings and verify the saved failure, parameters, reassignment and shadowing. Both new Dominoes proposals were rejected before execution.
- [x] Test excluding rejected sites. The retry edited a different line within budget. Dominoes remained at 0/13.
- [x] Run a separate whole-function repair on retired Dominoes with the original task contract, a shared generation budget and independent chain checks.
- [ ] Compare local and hybrid coding on public fixtures. Preserve the structured output and bounded retry work below.
- [ ] Finish the remaining milestone gates in ROADMAP.md and update REVIEWS.md after each verified batch.

## Earlier work and carried tasks

2026-12-13. Milestone 10A remains 75/100. Bookstore transfer failed within the combined 180 s budget. The raw reply included prose and could not be imported. A separate code-only replay had the same Python syntax tree as the failed original and passed 1/20. Next test structured source-only output and a bounded retry for unchanged code, keeping both attempts inside the same generation budget.

2026-12-13. Milestone 10A remains 75/100. A guided local 7B repair on the retired tree exercise passed 14/14 public tests and 30/30 repeated edit checks after three attempts. This took 221.9 seconds of generation in total and used exercise-specific advice. Next freeze the diagnostic rules and test transfer to a different development exercise under one combined 180-second budget before fresh qualification.

2026-12-13. Milestone 10A remains 75/100. With path-tool examples the local 7B repair passed 5/14 original and 0/30 repeated edit tests. Rejected. A separate assistant correction passed 14/14 and 30/30. Next detect parent-object indexing and stale direction fields automatically before testing another repair. Keep assisted results out of the two required fresh 9/10 evaluations.

2026-12-13. Milestone 10A remains 75/100. On four new development trees Qwen3 alone got 17/24 fields and 0/4 complete cases. Qwen3 extracted all four input records correctly and the deterministic evaluator delivered 24/24 fields. This is a limited experiment. Next test tool-assisted repairs on retired cases with varied depths, absent moves and multiple successive edits before considering a fresh qualification run.

2026-12-13. Milestone 10A remains 75/100. On three new development trees, Qwen3 4B predicted 11/18 fields correctly without feedback and 9/18 with the previous execution correction. Neither approach solved a whole case. Both missed the root boundary on every tree. Keep the default model unchanged. Next compare explicit path-based state computation against model-only predictions on new cases, separating tool-assisted scores from model accuracy.

2026-12-13. Milestone 10A remains 75/100. On a retired exercise, Qwen2.5-Coder 7B scored 4/6 with and without explicit navigation rules. Qwen3 4B scored 2/6 and 5/6 respectively. Neither met the full prediction gate. No repair was generated and the configured model is unchanged. Next test execution-based feedback for wrong intermediate predictions on varied development trees, then recheck without the reference implementation.

2026-12-13. Milestone 10A is 75/100 under the internal review rubric. The separate storefront and order checks passed. The remaining 25 points require at least 9/10 on each of two fresh engineering evaluations. Next test intermediate predictions for missing children, parent state and full-root reconstruction on retired exercises before choosing a coding backend.

2026-12-13. Milestone 10A is 65/100. The owner designated Codex to review the portfolio internally. Review completed after a recovery fix. No external reviewer is pending for 10A. The remaining 35 points require independently specified feature and concurrency checks (5 each) and two fresh 9/10 evaluations (25). Next test intermediate predictions for missing children, parent state and full-root recovery on retired examples before spending a fresh evaluation set.

2026-12-13. Milestone 10A remains 55/100. Local 7B predicted both pairs correctly. Compact prediction trial scored 7/14 versus 5/14 with traces and 7/14 baseline. It gained one baseline test but lost test_dead_end and returned the focused leaf after both edits. Rejected. Next validate missing children, parent state and full-root reconstruction predictions before generating code.

2026-12-12. Milestone 10A remains 55/100. Qwen2.5-Coder 3B scored 0/10 and 0/10. With 19 GPU layers, 7B scored 1/10 and 1/10. Each run needed 9/10. Both storefront and order regression checks passed, as did all 190 project tests. Saved-language wake replies passed silent synthesis checks. Live multilingual checks remain open. The 7B development replay with explicit tree formats improved satellite from 3/9 to 8/9 tests and zipper from 1/14 to 3/14. Next test a single automated repair pass using the duplicate-input failure and the left/right method collisions on these retired cases. Keep independent evaluation and qualified review open.

2026-12-11. All four reviewed Qwen2.5-Coder 7B candidates passed the original retired-task checks and the additional edge cases in isolated replay. Frame passed with initial implementation guidance. Dependencies and migration each needed a targeted code review. Watermark needed two reviews to advance only through consecutive pending offsets. The unguided plan-then-code result was 0/4. Independent qualification remains pending and 10A remains 55/100. Next obtain independently specified fresh tasks for the two qualification runs and independent portfolio review.

2026-12-08: Qwen2.5-Coder 7B plan-then-code trial passed 0/4 retired tasks. A fresh request generated a plan from each contract, and a second request used the plan and contract to generate the candidate. All four candidates compiled and ran in isolation. The frame parser rejected valid fragmented input, the offset result failed an assertion, the dependency solver could not handle a prerequisite-only node, and the migration called fetchone on a connection. Both requests finished within the 180 s budget per task in 46.7-75.1 s combined. All four containers confirmed cleanup. Receipts in .cache/m10/coder7b-plan-6dc638ea39e04dacb536778b7cae0307. Task-specific guidance remains the strongest result at 2/4. Milestone 10A remains 55/100. Next compare the recorded development results with the 10A review packet and identify a stronger coding backend that fits local hardware before running another qualification screen. Fresh qualification and independent review are still pending.

2026-12-08: A reusable input-trace prompt repaired 0/4 retired development tasks with Qwen2.5-Coder 7B. It changed two answers. The frame reply supplied two code blocks. Isolated diagnostic replay of the implementation still failed because it treated byte strings as integers. The revised watermark function rejected valid iterators. The dependency and migration implementations were identical to their original versions. Generation took 28.3-42.6 s and all four isolated executions, including the frame replay, confirmed cleanup. Receipts in .cache/m10/coder7b-trace-repair-16f828ee32644d06ba22595e4feb9813. The best development result remains 2/4 with task-specific implementation guidance. Milestone 10A remains 55/100. Next test a two-step workflow on the retired tasks: generate an implementation plan from the contract, then generate fresh code from that plan in a separate turn. Compare with the 0/4 unguided and 2/4 guided baselines. Fresh qualification and independent review remain open.

2026-12-08: Compared the saved Qwen2.5-Coder 7B original and retry code on all four retired tasks. Frame, watermark and dependencies returned identical Python. Migration preserved the function and appended a top-level demo that called it before creating items. Fresh prompts with task-specific implementation guidance passed 2/4 in isolated tests with cleanup confirmed. Frame and migration passed. Watermark retained offsets it had advanced past, and dependencies reversed prerequisite edges and indexed a missing graph key. Generation took 14.9-23.1 s. Receipts in .cache/m10/coder7b-guided-39f5ecf28036473f9518498752cf88ba. Milestone 10A remains 55/100. Next test a reusable repair prompt that asks for an input trace and a check of the violated requirement before returning code. Use retired development tasks for comparison. Fresh qualification and independent review remain open.

2026-12-08: Qwen2.5-Coder 7B repaired 0/4 retired development tasks after one retry using its prior answer and actual error. Ran the single Python block or raw source in isolation. Frame, watermark and dependency failures recurred. Migration failed with missing main.items. All four containers reported cleanup; generation took 11.3-22.7 seconds. Receipts: .cache/m10/coder7b-repair-035b142ba2cf496c805ed3be330fefe1. Next compare original and repaired source against the failing inputs to identify which assumptions persisted before changing the workflow. Fresh qualification and independent review remain open. 10A remains 55/100.

2026-12-08: Qwen2.5-Coder 7B plain-Python generation on the same four retired tasks produced four single fenced blocks. Removing the outer fence allowed all four to run (one of four with line arrays), but 0/4 passed. Frame mishandled iterators, watermark iterated an integer, dependency waves reported a false cycle, and migration failed an assertion. Generation 10.7-22.2 s; cleanup confirmed for all four. Receipts: .cache/m10/coder7b-plain-369c72bb87cb4aeda0ff5f8e704e918e. Next try a single isolated-test feedback retry on the saved 7B answers and score against the same probes. 10A remains 55/100.

2026-12-08: Installed and measured Qwen2.5-Coder 7B locally. Cold frame response 38.1 s including 15.7 s loading. All four generation times were within 180 s (24.4-45.1 s). Strict line-array development score 0/4: three format/syntax failures; migration failed an isolated assertion and cleanup succeeded. Ollama reported 5.2 GB and 55% CPU / 45% GPU. Receipts: .cache/m10/coder7b-da30e4f875d24719903ef7221f5fed8a. Next test direct Python output on the same retired contracts to isolate the serialization failure. Milestone 10A remains 55/100.

2026-12-08 hardware check: RTX 3050 Laptop 4096 MiB VRAM, 1810 MiB free with the 3B benchmark model loaded. System RAM 11.71 GiB total, 2.90 GiB available. C: has 11.51 GiB free. Ollama lists Qwen2.5-Coder 7B Q4_K_M at 4.7 GB. Disk capacity is sufficient; plan for partial CPU offload. Next measure a cold 7B development task against the 180-second budget before running the remaining cases. 7B latency and correctness unverified. Milestone 10A remains 55/100.

2026-12-08: Example-guided repair on Qwen2.5-Coder 3B passed 0/4 retired development tasks. Each prompt included the original answer, runtime error and one concrete example. All four returned executable blocks, failed behavior checks and confirmed isolated cleanup. Receipts: .cache/m10/example-repair-e14fa84172d24d3f8d14fa1463f08ec5. Next assess hardware headroom for a larger offline coding model before downloading one. Fresh qualification and independent review remain pending. 10A remains 55/100.

2026-12-08: Milestone 10A remains 55/100. Qwen2.5-Coder 3B one-error-feedback repair scored 0/4 on the retired tasks. Each returned explanatory prose. Diagnostic replay of the single Python block also failed 0/4 passed (frame fragmentation, integer iteration, missing dependency key, duplicate migration). All eight isolated runs confirmed cleanup. Receipts in .cache/m10/repair-c9d253011eac4824bf3d6f46634fbb43. Next evaluate a different local coding model or repair workflow on development cases. Qualification requires fresh independently specified tasks and a qualified portfolio reviewer.

2026-12-03: Expanded multilingual app command matching in jarvis/multilingual.py for polite Hindi/Hinglish requests and romanized Marathi. All three targeted multilingual tests passed, including launcher routing and negation cases. Next restart the listener and compare a real spoken phrase with the displayed Request and audible reply. Model training and microphone validation remain pending.

2026-12-03: Installed Qwen2.5-Coder 3B locally and added --model to scripts/compare_engineering_formats.py. On four retired contracts with the same seed and settings, its JSON line arrays compiled on 3/4 (Qwen3 4B: 1/4). Both models scored 0/4 for behavior in each strict format and 0/4 after removing one outer Python fence. Receipts: .cache/m10/formats-a0e164929abe407484e059c579df9664. Keep Qwen3 as the chat default. Next run one error-feedback retry per coding-model candidate for comparison with the Qwen3 retry baseline. Fresh qualification and independent review pending. Milestone 10A: 55/100.

2026-12-03: One diagnostic-feedback retry per retired task repaired 0/4 with local Qwen3 4B. Frame still called len() on an iterator. Watermark, dependencies and migration failed syntax checks. All four generations ended normally and all isolated runs reported cleanup. Evidence: .cache/m10/repair-0af4e12c1d274d23bf29e21bf734bb08. Milestone 10A remains 55/100. Next compare a local coding-specialized model on the same four development tasks before spending fresh qualification tasks. Independent review remains pending.

Milestone 10A remains 55/100. On four retired tasks with Qwen3 4B and seed 101, plain Python compiled 0/4 and JSON line arrays compiled 1/4. Both passed 0/4 behavior checks. Removing one Markdown fence from each saved plain response allowed all four to execute, but none passed. Frame decoding rejected an iterator, watermark output failed an assertion, dependency ordering exhausted memory, and migration accepted duplicates. All diagnostic containers reported cleanup. Evidence in .cache/m10/formats-1a582cae97644200aa968e46593408d5. Next evaluate a bounded diagnostic-feedback retry on these retired tasks before using fresh qualification tasks. Independent review remains open.

## Current focus - 2026-12-01

Milestones 19 complete for their recorded scope. 10A benchmark and budgets are defined. Independent local-model attempt scored. First diagnostic-feedback repair scored. Second repair failed. Reviewed correction passed sequential and concurrent checks. Concurrency repair and syntax-feedback retry scored. Line-array validation and guided concurrency repair passed. Next establish the unfamiliar two-service feature and qualification review.

## Completed and recorded

- [x] Audit README, progress, roadmap, and actual conversation implementation.
- [x] Record 20-second initial/follow-up listening windows and last passing 84-test suite.
- [x] Record user's live multi-turn conversation and idle-to-standby evidence.
- [x] Preserve earlier app/search, preference, desktop, and consecutive speaker confirmations.
- [x] Add new milestones for tools/model integration, context/tasks, lifecycle/system operations and reviewed coding assistance.
- [x] Update stale six-second/one-wake-per-command instructions and recover the handoff missed at the prior usage cutoff.

## Installed-app expansion requested 2026-11-18

- [x] Discover Windows desktop/packaged apps; 107 registered entries observed.
- [x] Local Open/Launch/Start and Close/Quit app routing, aliases, ambiguity handling and /apps refresh.
- [x] Normal window closure by executable/package identity; no forced termination or user-provided shell commands.
- [x] Structured close_app proposal with confirmation; local action history and pending-proposal invalidation.
- [x] 112 tests pass; real Character Map and Clock open/close verified; cached matching measured separately from actual startup.
- [x] Reload listener with app-control support.
- [x] User confirmed live Open Paint then Close Paint with audible replies (2026-11-18).

## Milestone 6 - completed 2026-11-18

- [x] Define shared app registry and tool schemas for existing apps and search.
- [x] Supply capability prompt from registry; remove blanket app denial.
- [x] Evaluate ten synthetic intent cases; correct common capability/architecture answers, guarded non-action proposals and ambiguous app requests. 96 tests pass.
- [x] Correct observed self-edit claims and review sampled capability answers with selected Qwen3 model. General model factual accuracy remains an ongoing regression concern.
- [x] Reload listener; user accepted improved answers and subsequent GPU conversation accuracy/speed.
- [x] Implement validated single-tool proposals, confirm action/cancel, expiry/reset and actual result reporting.
- [x] Cover lead-ins, proposal misclassification protection, invalid tools/arguments, cancellation and launch failure; 91 tests pass.
- [x] Verify exact lead-in routes to mocked launcher with actual handler result.
- [x] User confirmed live lead-in, unfamiliar-wording tool proposals, confirm action/cancel, and capability/result reporting (2026-11-17).
- [x] Install local Qwen3 4B Instruct candidate; selected as default after comparison (2026-11-18).
- [x] Compare Qwen2.5 3B and Qwen3 4B locally on 16 cases; select Qwen3 for clearer capability answers, document latency/memory and rollback. No cloud integration.
- [x] Measure CPU/GPU timings; enable verified GPU acceleration, background warm-up and15-minute model residency; add --cpu fallback.
- [x] 114 tests and16 accelerated routing checks pass; sampled warm inference0.3-0.9s.
- [x] User accepted live GPU conversation accuracy/speed and conversational follow-up (2026-11-18).
- [x] Add immediate factual self-edit capability replies; 100 tests pass.
- [x] Real three-turn simulated tool proposal/confirmation/result follow-up distinguishes launch request from window verification.

- [x] Add Microsoft Edge plus browser/Edge aliases to app registry, direct routing, model tools and help; 99 tests pass.
- [x] Restart listener and confirm live Open browser launches Edge with an audible result (user confirmed 2026-11-18).

## Milestone 5 acceptance - completed 2026-11-17

- [x] Live transcript demonstrates multiple follow-ups without repeating Hey Jarvis and eventual idle-to-standby.
- [x] Timed live 15-second pause followed by a successful request; measure response latency separately from idle timeout.
- [x] Confirm repeated live Yes acknowledgments and reply playback after the SAPI repair.
- [x] Noisy-room false/missed wake and unintended-request regression.
- [x] Playback does not self-trigger; Pause/Stop and microphone loss/reconnect recover correctly.
- [x] Next fresh Windows sign-in launches exactly one listener without a command/click.
- [x] Controlled standby pipeline sample: 30.17s, 9.17% of one core, 345.8-351.2 MiB; excludes UI/Ollama. Recognition measured separately at 0.679-0.816s for synthetic commands.

## Milestone 7 - completed 2026-11-19 (bounded scope)

- [x] Add bounded decimal arithmetic with no eval, direct routing and structured calculate tool.
- [x] Validate precedence, exact decimals, approximation labels, division by zero, injection/resource bounds and model-result handling;123 tests pass.
- [x] Real local calculation/follow-up probe returned0.3,5,15 and division-by-zero guidance; listener reloaded.
- [x] User confirmed live 4+4=8 and 15 percent of 200=30, displayed and audible (2026-11-18).
- [x] Explicit local app/calculation references, clarification, expiry and lifecycle clearing;132 tests pass.
- [x] User confirmed contextual follow-ups working: Open Paint then Close it; calculate4+4 then Multiply that result by three (2026-11-18).
- [x] Bounded2-3 step explicit plans, one confirmation per step, cancellation/expiry and stop-on-failure with no automatic replay;141 tests pass.
- [x] User confirmed both two-step execution and cancellation after the first step work (2026-11-19).

## Future backlog (not implemented)

- [x] Milestone8 implementation: hands-free exit and separate shutdown proposal/confirmation/countdown/cancel controls;155 tests pass.
- [x] Milestone8 user confirmed audible voice exit and shutdown proposal/cancellation (2026-11-19); assistant relaunched afterward.
- [x] Milestone8 acceptance: user confirmed reopened wake/reply;8 simulated real-Tk countdown/cancel/expiry/close checks pass. Actual Windows power-off remains untested.
- [x] Milestone9 first slice: explicit text /code proposal, diff/snapshots, syntax check, exact approval and guarded same-session rollback;162 tests pass.
- [x] Milestone 9 closed on 1 December for reviewed single-file work. Broader engineering qualification remains in 10A.

## Carry-forward rules

Read README then PROGRESS before work. Update evidence and handoff before stopping; keep unverified checks open. Preserve history in PROGRESS, not an ever-growing daily checklist. If a visible usage warning indicates an approaching limit, save the handoff and stop; do not invent quota information.

## Wake phrase expansion requested2026-11-18

- [x] Add optional second acoustic model loader, independent consecutive-frame checks and loaded-phrase status;143 tests pass. Existing model loads and rejects synthetic silence.
- [x] User supplied plain Jarvis ONNX; hash recorded, both models load and synthetic wake/silence checks pass. Listener restarted.
- [x] User confirmed3/3 plain Jarvis wakes and no accidental wakes during2minutes of usual background noise (2026-11-19).
- [ ] Optional broader pronunciation/playback regression beyond the accepted3-cycle and2-minute room-noise check. Similar words remain unsupported.

## UI design - 2026-11-19

- [x] Shared dark theme, header, status card, speaker labels and controls for desktop/voice.
- [x]145 existing tests pass; both windows rendered in silent preview; corrected scaling after visual inspection.
- [ ] User visual feedback and final layout acceptance.
- Milestones7/8 work deferred until morning at user request; wake and plan live checks remain open.

- [x] Replace first teal design with reference-inspired purple particle orb and violet palette; status-aware animation, paused stillness and lifecycle smoke check.
- [ ] Review purple UI visually with user. Morning2026-11-19:145/145 pass and both wake models/Whisper load; prior Application Control error did not recur.

- [x] User-requested capability benchmark:20/20 expected outcomes on small basic sample; explanation inconsistency documented. No Astra comparison available. See CAPABILITY_BENCHMARK.md.

## Milestone 10 - planned: expert-level qualification

- [ ] Define evaluated domains, workload budgets and internal review criteria before implementation.
- [ ] Evaluate model/toolchain upgrades against expert tasks; current local model is not assumed qualified.
- [ ]10A: cross-service coding, concurrency debugging, profiling, comprehensive testing and interrupted-execution recovery; reviewed portfolio.
- [x] 10B SQLite portfolio, scoped transactions, reporting, contention, migration and verified recovery. See [review](benchmarks/m10b/REVIEW.md).
- [x] 10B tenant relationship checks and disposable migration rehearsal. [Verified selection](benchmarks/m10b/GUARDED.md) reached 10/10 twice on known contracts with new wording.
- [x] 10B explicit relationship templates, 24 policy combinations and two new [unsupported-design trials](benchmarks/m10b/RELATIONSHIPS.md).
- [x] 10B local database track signed off for scoped designs. [Timing and refusal checks](benchmarks/m10b/TIMING.md) passed 40/40 with verification. [PostgreSQL permissions and restore](benchmarks/m10b/SERVER.md) passed three disposable runs.
- [ ]10C: scoped web/API/infrastructure/code security labs, validated findings, remediation/retest and internal review; meet recall/precision gates.
- [ ] At least30 held-out expert tasks,10 per track; at least90% full passes per track across two runs, with failures/interventions disclosed.
- [ ] Pass all mandatory integrity/authorization/cancellation/recovery checks and resolve reviewed critical/high findings.
- [ ] Complete internally reviewed integrated app/database/security/recovery capstone. Full criteria in ROADMAP.md; no claim of current expert capability.
- Current morning priorities remain Milestones7/8.

## Morning resume - 2026-11-19

- [x]145 tests pass; real wake models/Whisper load without the earlier import block; silence check passes.
- [x] Reopened current listening UI for user checks.
- [x] Collected live plan execution/cancellation and plain-Jarvis/noise results; both accepted.

## Milestone9 persistence checkpoint

- [x] Persistent manifests, snapshot hashes, event journal, list/show and restart approval/rollback review gate.
- [x] Interrupted-write reconciliation, conflict refusal and persisted discard;167 tests pass.
- [x] Enable VirtualMachinePlatform and Microsoft-Windows-Subsystem-Linux using native DISM with /NoRestart; logs confirm restart required, WSL feature exit code 3010.
- [x] User restarted; both optional features enabled. Installed Microsoft WSL 3.0.5 with administrator approval; wsl --version/status succeed.
- [x] Initial disposable container checks: nonroot, zero capabilities, network none, no host drive mount, CPU/RAM/process/file limits and cleanup; scripts/check_isolation.py and .cache/isolation-probe.json.
- [x] Correct source-edit capability replies to describe text/desktop review, approval and syntax-only limits;167 tests pass.
- [ ] Complete isolation acceptance: bound swap/aggregate resources and writable storage; passing/failing fixtures, runaway/output/time limits and cancellation/cleanup. Current memory.swap.max is max with swap available; do not claim a total 256MB limit.
- [ ] Implement bounded behavioral runner and candidate-bound test report after environment setup.

## Milestone9 selected-test execution checkpoint - 2026-11-19

- [x] Internal bounded WSL container runner, pinned image, no mounts/network, nonroot/no-new-privileges, AS/process/CPU/RAM/file/output/time limits and tmpfs workspace.
- [x] Seven fixed live runner fixtures pass, including cancellation with child cleanup; no containers remain.
- [x] /code test/result/cancel-test, asynchronous selected Linux unittest, candidate/test-bound persistent reports and stale/failure approval refusal.
- [x] Real fixture test/apply/byte-exact rollback passed;171 unit tests pass.
- [ ] Crash/orphan cleanup recovery, storage/process exhaustion acceptance, full-project dependencies and Windows-specific testing.
- [ ] User-facing text/desktop acceptance after restart. Milestone9 remains in progress.

## Background wake availability - 2026-11-19

- [x] Diagnosed missing listener: startup enabled; latest launcher recorded normal exit, no running listener.
- [x] X minimizes preserving listening/paused state and cancels pending PC shutdown; wake/error restores window. Explicit Stop and close / Close Jarvis still exits.
- [x] Startup launcher now uses --minimized; existing registration preserved. Updated listener launched minimized.
- [x]171 tests pass; four silent real-Tk background checks and eight lifecycle checks pass.
- [ ] User live wake from minimized window and next sign-in minimized launch acceptance.

- [x] Close Jarvis now minimizes to wake standby after acknowledgment; Quit completely button/voice fully stops listener.173 tests and background/lifecycle desktop checks pass.
- [x] User cleanly closed old version; updated listener relaunched minimized.
- [ ] Live check: wake, Close Jarvis, wait for minimized standby, wake again and hear acknowledgment. Explicit complete quit requires relaunch/sign-in.

## Milestone9 completion push - 2026-11-19

- [x] Cross-process execution lease, durable owner/name/phase journal, ownership-checked orphan cleanup and /code recover.
- [x] Abrupt fixture-worker termination, recovery and subsequent clean run verified. Creating-phase ambiguity fails closed.
- [x] Added process and storage exhaustion fixtures; nine live runner fixtures pass.179 unit tests pass.
- [x] Require passing, current test evidence and cleanup before code approval; syntax-only approval removed.
- [x] Inspected Windows VM tools/registrations and host resources; none available in standard locations. Researched official90-day evaluation at user request; details in MILESTONE9_CHECKS.md.
- [ ] Microsoft evaluation registration/ISO and adequate guest storage, compatible VM installation and isolation verification.
- [ ] Windows/full-project dependencies and behavioral checks, then final user acceptance. Milestone10 remains queued until this gate passes.

- [x] Rechecked actual Downloads path and ISO/partial-ISO filenames in user/project folders and C: root; none found. Opened official evaluation registration page.
- [x] User supplied evaluation ISO; official hash verified and VirtualBox guest created (2026-11-20).

## Windows guest setup - 2026-11-20

- [x] Located evaluation ISO; SHA256 exactly matches Microsoft's26H2 x64 en-US reference.
- [x] Installed VirtualBox7.2.22 and created separate TPM2/Secure Boot guest with no network/sharing,4GB RAM and64GB dynamic disk.
- [x] User closed unused apps; verified4.72GB RAM available before boot. Last disk free65.2GB.
- [x] Resolve first firmware boot:3vCPUs passed DXE_AP and reached Windows Setup. Guest installation remains unverified.
- [ ] Guest Windows installation, baseline snapshot, dependency/test harness and isolation acceptance; Milestone9 remains open.
- [x] Resolved2-vCPU firmware hang using3vCPUs; DVD boot selected and Windows installer loading. No security settings disabled.

- [x]2026-11-25: after user closed apps, verified4.49GB available RAM and booted existing disk; installation advanced to54%.
- [ ] Inspect current running guest after black display captures; verify installation/OOBE state before configuring test harness. Do not overwrite existing disk.

- [x] Recovered stalled Windows setup: recovery snapshot, CPU cap100, guest-only restart; reached first-run account setup.
- [ ] User finishes account/password/security questions directly and confirms desktop ready; then configure test harness and nonadministrator account.

2026-11-25 desktop verified by user and guest screenshot. Guest slmgr /dlv reports EnterpriseEval TIMEBASED_EVAL, version10.0.26100.9457, License Status Notification, reason0xC004F009 (grace time expired). Do not mark clean baseline ready. Next: resolve legitimate evaluation activation, then guest tools/nonadministrator test account and Windows harness. No license bypass or clock changes performed; Milestone9 incomplete,10 queued.

2026-11-25 activation follow-up: user authorized temporary internet for guest activation. Hot-enabling disabled NIC failed; offline /ato returned0x80072EE7. Normal guest shutdown completed, configured nic1 NAT/cable on, and restarted successfully. Latest capture black during boot; await user guest sign-in, then retry official activation. IMPORTANT: temporary NAT remains enabled; disconnect it and verify isolation before any generated-code testing. Activation not yet verified. No host networking/security changes.

2026-11-25 activation verified: guest slmgr /xpr reports EnterpriseEval timebased activation expires2027-02-23 22:53:01 (guest display time). Desktop reports90days valid. Temporary network removed: nic1=null and cableconnected1=off verified. Next: prepare guest tools, separate nonadministrator test account, offline dependencies and execution harness; verify boundaries and snapshot clean baseline before code tests. Milestone9 remains incomplete;10 queued.

- [ ]2026-11-26: recheck memory after user closes unused apps, resume saved VM and install bundled Guest Additions. No installer has run yet.
`n- [ ] Memory remains3.86GB after cleanup; close unused Edge/extra VS Code windows and recheck before VM resume.

- [ ] Latest memory check2.93GB; keep4GB VM saved until resource pressure is reduced, then resume guest-tools setup.

- [x] Resumed VM and mounted bundled Guest Additions ISO.
- [ ] Resolve unresponsive guest/input before confirming installer launch; guest tools not verified installed.

- [x] Prepared and verified44-file offline project snapshot with per-file hash manifest.
- [ ] Offline Python/dependency provisioning, guest harness and actual Windows isolation/execution validation remain pending.

- [x] Staged48 binary wheels and verified ZIP integrity; wheel-manifest.json records hashes.
- [ ] Prepare pinned openWakeWord wheel and Python runtime; validate complete offline install inside guest.

- [x] Restarted frozen test guest; verified Windows lock screen.
- [ ] User signs in; verify desktop responsiveness and guest-tools state. Root cause unresolved.

- [ ] User checks manual Guest Additions launch; injected input produced no visible installer. Verify responsiveness before more launches.
- [x] Complete Guest Additions installer and restart guest.
- [ ] Verify guest operations and run offline Windows validation.
- [x] Stage and verify official Python installer.
- [ ] Transfer Python installer via optical media and verify guest installation.
- [x] Transfer Python via virtual DVD and verify guest Python 3.13.15.

- [x] Install 49 packages from offline DVD and pass guest pip check.
- [x] Fix ONNX Runtime guest DLL import and rerun Windows suite with standalone startup fixtures. All 179 passed.

- [ ] Provision standard test account and clean baseline, then verify Windows execution isolation and lifecycle.

- [x] Created and verified standard JarvisTest account.
- [ ] Verify process launch under JarvisTest and runner lifecycle.

- [ ] Resolve Windows task registration denial and verify standard-user runner lifecycle.

- [x] Verify guest process launches with the JarvisTest account SID.
- [ ] Verify Windows runner cancellation and cleanup against a clean baseline.

- [x] Capture powered-off Windows baseline after ejecting probe DVD.

- [x] Verify powered-off Windows baseline and offline configuration with read-only preflight.

- [x] Verify fixed Windows Job Object fixture stops parent and child and removes scratch directory on host Windows.
- [ ] Run the fixture under JarvisTest and integrate the guest runner.
- [ ] Run staged cancellation DVD fixture after private guest sign-in.

- [x] Run cancellation fixture under JarvisTest and verify child-process and staging cleanup.
- [ ] Integrate Windows runner and validate recovery and live acceptance.

- [x] Verify Windows Job Object worker interruption on host and both automated review command routes with Linux runner.
- [ ] Obtain guest recovery result, integrate Windows backend and complete live acceptance.

- [x] Verify guarded review workflow through actual Tk desktop Send and transcript with disposable proposal.
- [ ] Remaster recovery DVD with bounded readiness and capture guest result.

- [x] Remaster and mount recovery fixture with verified portable Python.
- [ ] Obtain guest recovery result after private sign-in.

- [x] Verify abrupt worker termination and cleanup under JarvisTest in offline guest.
- [ ] Integrate product Windows backend and obtain human acceptance.

- [x] Verify VM identity and additional device isolation settings.
- [x] Prepare disposable Windows runner session from baseline. Guest desktop confirmed.

- [x] Created and started disposable baseline clone Jarvis-Runner-Validation. 
- [ ] Complete Windows proposal runner integration on the clone and live text/desktop acceptance.

- [x] Verified JarvisTest Guest Control login and absence of Administrators SID on the running clone.
- [x] User completed private JarvisTest password setup in the validation clone.

- [x] Implement Windows selected-test dispatch and recovery command; 180 host tests pass.
- [x] Verify powered-off clone snapshot, Windows selected test, boot cancellation and interrupted-worker recovery.
- [x] Captured authenticated runner cold snapshot after verified power-off.
- [x] Retry Windows selected test with extended cold guest login timeout.
- [x] Verified Windows selected test and cleanup with extended cold login.
- [x] Verify live Windows proposal, cancellation during boot, and interrupted host-worker recovery.
- [x] Confirm interactive terminal approval and desktop rollback of disposable sample.



- [x] Calibrate two-module development benchmark against a broken starter and known correction in isolation.

- [x] Score unedited Qwen3 answer on the two-file order benchmark and record timeout, failure and cleanup.

- [x] Run first feedback-only repair with unchanged checker and preserve unedited output and separate result.

- [x] Verify reviewed retry fix and reproduce double charge with lock removed.

- [x] Score unedited local-model concurrency diagnosis and repair on both isolated development checks.

- [x] Fix source representation, score assisted repairs separately and measure indexed replay performance.
- [x] Run separately specified functional and budget checks for the two-service feature and concurrency fix under internal review.
- [x] Demonstrate two-process recovery after lost acknowledgement and idempotent inventory compensation in an isolated development fixture.
- [x] Pin public Online Boutique checkout and inspect frontend/catalog search boundary (10A 35/100).
- [x] Freeze nine storefront search cases and verify isolated builds/tests of both original Go services.
- [ ] Verify offline Hindi/Hinglish and Marathi in live conversation, including short app commands, acknowledgments and pronunciation.

- [x] Correct the catalog draft, connect the frontend, pass nine HTTP checks, and verify multi-file rollback.

- [x] Complete the owner-designated internal 10A portfolio review and retest the recovery fix.
- [ ] Reach 9/10 in each of two fresh, independently scoped evaluations. Current 10A score 75/100.
- [x] Run and score local ten-task engineering screen twice. Qualification failed (0/10, 1/10).
- [x] Run and audit two external screens per coding model. Both models missed the target.
- [x] Verify 13 HTTP cases, four-file rollback and 100 rounds per contention scenario per implementation.
- [x] Add saved-language wake replies and verify offline synthesis with playback mocked.
- [x] Compare explicit tree contract examples against the original satellite and zipper results on retired exercises.
- [x] Test one error-guided repair on each retired tree exercise in isolation.

- [x] Compare automated repair and explicit reviewer advice in isolation.
- [x] Detect method shadowing automatically and replay the original zipper case without task-specific advice.
- [x] Test automatic recovery of missing tree edits after the isolated field rename.
- [x] Detect bound methods in returned data and prevent repairs from regressing passing tests.
- [x] Evaluate regeneration of faulty method bodies with the regression check enabled.
- [x] Compare state traces from identical sibling edits and test trace-guided regeneration.
- [x] Test branch-state prediction before generation using a compact prompt and compare saved candidates.
- [x] Check intermediate state predictions and boundary behavior before regeneration.
- [x] Evaluate execution feedback across varied development trees before more repair attempts.
- [x] Compare path-based state computation with model-only results on new development trees.
- [x] Evaluate tool-assisted repairs with variable-depth paths, absent moves and repeated edits.
- [x] Detect parent-object indexing and stale direction fields before another automatic repair.
- [x] Test repair transfer on a different development exercise with a combined generation budget and no new task-specific hints.
- [ ] Test structured source output with an unchanged-code retry inside the combined time budget.
