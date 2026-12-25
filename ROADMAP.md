# JARVIS roadmap

Updated 2026-12-24. See the [hybrid delivery plan](HYBRID_PLAN.md) and [review register](REVIEWS.md). Completion is based on observed results, not implementation alone. Milestones 1-4 cover the original limited scope; their completion does not imply general task autonomy. Dates for new milestones will be estimated after model and integration decisions.

| Milestone | Status | Completion criteria |
| --- | --- | --- |
| 1. Foundation | Complete - 2026-11-15 | Isolated environment and local typed AI conversation verified. |
| 2. Voice conversations | Complete - 2026-11-15; subsequent speech repairs verified separately | Push-to-talk capture, transcription and audible replies work; errors handled. |
| 3. Supported computer actions | Complete - 2026-11-16 | Notepad/Calculator and bounded filename search implemented; user confirmed app opening and spoken README search. |
| 4. Memory and desktop | Complete - 2026-11-16 | Explicit preferences persist; desktop chat, responsiveness and preference use verified. |
| 5. Hands-free conversation and reliability | Complete - 2026-11-17, tested setup | User confirmed timed follow-up, repeated wake/audio, noise/playback, Pause/Stop/device recovery and fresh sign-in. Automated, synthetic and resource checks passed; see MILESTONE5_CHECKS.md. |
| 6. Intent-based tools and model integration | Complete - 2026-11-18, tested scope | Installed-app control, validated proposals/confirmation and action reporting tested; Qwen3 selected and GPU-accelerated. User accepted live accuracy, speed and conversational follow-up. |
| 7. Context and multi-step tasks | Complete - 2026-11-19, bounded tested scope | Resolve follow-ups from context, ask when ambiguous, execute bounded steps, support cancellation and recover from partial failure. |
| 8. Assistant lifecycle and confirmed system actions | Complete - 2026-11-19, controls verified; OS power-off untested | Voice closing of JARVIS is distinct from standby; separately confirmed consequential system operations have clear cancellation and result handling. |
| 9. Reviewed coding assistance | Complete - 2026-12-01, single-file reviewed coding | Suggest source changes as reviewable diffs, run tests in an isolated workspace, require approval before applying/restarting, and support rollback. No unrestricted self-modification. |
| 10. Expert-level coding/execution, database architecture and ethical hacking | In progress - 10B & 10C accepted at tested scope, Capstone verified; 10A at 75/100 with fresh 9/10 gate open | Pass the designated track reviews, held-out evaluations, three advanced portfolios and an integrated build/database/security/recovery capstone; see qualification gates below. |
| 11. Real-time computer understanding and control | In progress - 11A complete for tested Windows scope, 11B and 11C open; 11D offline/simulated scope complete | Pass the screen, GUI automation, NLU and advanced autonomy checks below. Document tested Windows apps and limitations. |
| 12A. Persistent workspace and project management | Complete - 2026-12-24, local records | Create, select and restore projects with requirements, tasks, notes and activity history across process restarts. |
| 12B. Local knowledge | Complete for explicit project memory, 2026-12-24 | Save, search, correct, delete and optionally recall relevant records across sessions. |
| 12C. Workspace permissions | Complete for project scopes, 2026-12-24 | Expiry, denial, revocation, per-job approval and local audit history. Existing system guards remain separate. |
| 12D. Background execution | Complete for three fixed local jobs, 2026-12-24 | Approve, monitor, pause, resume, cancel and restore verified work after interruption. App must be open. |
| 12E. Resource management and routing | Complete for local workspace routes, 2026-12-24 | Gate jobs on RAM and disk, record step timings, preserve model defaults and optionally route reviewed coding locally. |

### 12A acceptance

Verified CLI creation and abrupt process exit followed by desktop restoration, isolated sessions, transaction rollback and a real Tk project creation check. The workspace records progress by explicit command. Background execution and automatic knowledge retrieval remain separate work.

## Delivery decision, 14 December 2026

Hybrid AI is planned as an optional route for eligible tasks. Preserve a persistent Offline mode and test a disconnected restart and return from Hybrid before release. Report capability separately by mode. The current runtime is local. 10B passed the [local SQLite portfolio](benchmarks/m10b/REVIEW.md). The [10B verification layer](benchmarks/m10b/TIMING.md) and [PostgreSQL drills](benchmarks/m10b/SERVER.md) passed at the documented scope. Unassisted expert model claims remain unsupported. The owner designated Codex to perform all internal project reviews, including 10B, 10C and the capstone. Keep separate test oracles, mandatory execution evidence and owner approvals for consequential actions. Prior references to outside sign-off are historical.

## Technology selection decision, 19 December 2026

[Windows capture and English OCR results](SCREEN_BENCHMARK.md) support retaining selected-window capture with faster conversion, the Freefall change grid and Jiwa-style numbered previews.

Choose components individually using evidence from the target Windows PC. Require local processing for screen and voice, policy compliance, license compatibility, cancellation and passing safety tests. Compare candidates on identical disposable tasks for correct results, missed or unintended actions, response time, memory use and maintenance cost. Retain a working component until an alternative demonstrates a useful improvement. A source review alone cannot establish a winner.

Keep the Python assistant, local Ollama, Windows capture and UI Automation, voice stack, SQLite and isolated runners. Use native Tesseract as the English fallback when Windows OCR is blocked by policy. Freefall planner and Jiwa workflow ideas remain candidates for selective adaptation. Benchmark Rust capture and a local vision model before adopting either. No wholesale runtime migration is approved by this decision.

## Current evidence and limits

- User explicitly confirmed the timed 15-second live follow-up and audible replies, three repeated wake/acknowledgment/result cycles, usual-room noise, playback isolation and recovery checks on 2026-11-17.
- Continuous mode is implemented: one Hey Jarvis and Yes acknowledgment, then a fresh 20-second window after each reply. The microphone stays off during recognition/processing/playback. No interruption while speaking; unclear/overlong capture returns to standby.
- Latest suite: 99 tests passed on 2026-11-17. Ten-case local intent evaluation passes routing checks; prose accuracy is reviewed separately.
- Startup registration is enabled; user now confirms fresh sign-in launches exactly one listening window. Earlier unlock-only evidence is superseded.
- Latest observed recognition was Whisper; Windows offline fallback remains available when Application Control blocks it. Speech output uses direct Windows SAPI. Chat now uses local qwen3:4b-instruct-2507-q4_K_M with verified GPU acceleration and background warm-up; --cpu and Qwen2.5 remain manual fallbacks.
- Structured proposals handle unfamiliar wording with confirmation. Common capability questions have factual local answers; other model explanations can still be wrong. Model answers are not evidence of actual capabilities or actions.

## Milestone 6: next implementation slice

1. Establish one explicit capability/tool registry for supported app launch and bounded filename search; expose only implemented tools to the model.
2. Correct the assistant's capability description from that registry. Explain actual voice/model components accurately and distinguish unsupported operations from supported tools.
3. Introduce structured intent/tool requests with argument validation. Keep allowlists, approved search scope, and no arbitrary shell/code execution.
4. Route conversational phrasing such as One more thing. Can you open Notepad for me? to the supported action. Clarify genuinely ambiguous requests; do not launch for quoted, hypothetical or negated examples.
5. Feed tool results back into replies. Distinguish launch requested from verified window appearance; never claim success from model text alone.
6. Evaluate local and optional cloud model candidates on task accuracy, latency, resource use, privacy and cost. Verify actual API availability before selecting a provider/model. The user's GPT Astra comparison expresses desired capability, not an already configured model or access entitlement.
7. Regression cases from the user's transcript: conversational app opening, capability questions, calculation follow-ups, unsupported source editing, assistant close versus PC shutdown, denial/cancellation and tool failures.

Milestone 5 acceptance checks may continue alongside Milestone 6 development; do not mark them complete merely to move forward. No provider, paid service, credentials or external data transfer is selected by this roadmap update.

## Milestones 7-9 boundaries

- Context: preserve bounded task state and tool results; resolve open it only when the referenced app/file is unambiguous. Never guess a destructive target.
- Calculations: add a deterministic calculator tool with supported operators and error handling, rather than treating one correct model answer as a verified calculation engine.
- Lifecycle: End conversation returns to wake standby; Pause mutes capture; Close JARVIS should exit the app. PC shutdown is a distinct consequential tool, not currently implemented. Future execution needs explicit confirmation and cancellation behavior.
- Coding: a stronger model does not create editing authority. Future coding assistance starts with plans/diffs/tests and user-approved application, not rewriting the running assistant silently.

## Planning and daily workflow

Read README, then PROGRESS, then TODO at session start. Keep a small daily checklist and record results and exact next actions before stopping. Preserve the usage-limit handoff rule in AGENTS.md. Keep future features marked planned until implemented and verified.

2026-11-17 Milestone 6 checkpoint: shared capability registry, two Ollama tool schemas, validated proposals, explicit confirmation/cancellation/expiry, and direct conversational lead-in handling implemented. 91 tests pass; local model proposed Calculator correctly in a real probe. User confirmed the first live tool-routing/confirmation/capability-result slice; broader model evaluation remains pending. General autonomous task execution is not complete.

2026-11-17 evaluation checkpoint: conservative guards suppress proposals for tested negated/quoted/hypothetical forms; ambiguous app requests ask for a target. Common capability/architecture answers are factual. Broader model comparison, free-form factual accuracy and live reload checks remain open; Milestone 6 remains in progress.

2026-11-17 app expansion: Microsoft Edge and browser aliases added to the shared allowlist, direct commands and confirmed model proposals. 99 tests pass; live browser acceptance pending restart. Milestones 5 and 6 remain in progress.

2026-11-17 Milestone 5 completion: user-confirmed live acceptance plus 99 tests, 8 synthetic pipeline checks, 13 environment checks and measured real-microphone standby resources. Limits and measurement scope are preserved in MILESTONE5_CHECKS.md; broader model intelligence remains Milestone 6.

2026-11-18 checkpoint: browser live launch/audio confirmed after stale-session reload. Qwen3 4B selected as local default following both models passing 16 routing cases and manual factual-answer review; quality improved on sampled prompts at higher latency. 99 tests and 13 health checks pass. Milestone 6 remains open for live model acceptance and multi-turn capability accuracy. See MODEL_COMPARISON.md.

2026-11-18 live model feedback: answers improved but latency unacceptable. Concise replies and local source-capability answers deployed; 100 tests pass. Further latency work remains a Milestone 6 acceptance requirement.

2026-11-18 user-authorized scope expansion: Milestone 6 app registry now discovers installed desktop/packaged apps and supports direct local open/normal close, /apps and refresh, identity-based window matching and confirmed model close proposals. 112 tests pass; real Character Map and Clock cycles passed. New voice acceptance pending. This does not complete Milestone 8's JARVIS self-exit or PC shutdown, nor grant app-data/browser-content automation. General response latency remains open.

2026-11-18 live acceptance: user confirmed Open Paint then Close Paint with audible replies. Installed-app voice acceptance passed for this sequence; general conversation latency and wider capability accuracy keep Milestone6 open.

2026-11-18 latency checkpoint: current Qwen3 successfully uses GPU; sampled warm model calls0.3-0.9s, cold load about45s. Background warm-up and15-minute residency deployed;114 tests and16 routing cases pass. Milestone6 awaits live accuracy/speed acceptance.

2026-11-18 Milestone 6 completion: user confirmed GPU replies and conversational follow-up accurate and fast enough. 114 tests and16 routing checks remain last verified results. Model accuracy outside the tested cases is not guaranteed; Milestone7 is next.

2026-11-18 Milestone7 checkpoint: bounded decimal calculator, direct arithmetic routing and validated read-only calculate tool implemented;123 tests pass. Real model-routed calculation and one contextual math follow-up returned actual calculator results. Live arithmetic acceptance, explicit reference state, bounded multi-step execution/cancellation and partial-failure recovery remain open.

2026-11-18 arithmetic live acceptance: user confirmed4+4=8 and15 percent of200=30, both displayed and audible. Milestone7 remains in progress for explicit task context and multi-step execution.

2026-11-18 context checkpoint: local app/calculation reference resolution, clarification, expiry and conversation lifecycle clearing implemented;132 tests pass. Live reference voice check pending. Bounded multi-step execution, cancellation and partial-failure recovery remain open.

2026-11-18 contextual follow-up acceptance: user reports the requested app and arithmetic reference checks are working. Milestone7 remains in progress for bounded multi-step execution, cancellation and partial-failure recovery.

2026-11-18 bounded-plan checkpoint:2-3 explicitly named steps, whole-plan validation, per-step confirmation/revalidation, cancellation/expiry and stop-on-failure implemented;141 tests pass. No automatic rollback/retry, model planning or within-plan pronoun dependencies. Live sequence/cancellation acceptance pending before Milestone7 completion for this bounded scope.

2026-11-18 wake expansion requested: optional second-model support prepared and143 tests pass. Plain Jarvis model installation and live acoustic validation remain pending; earlier Hey Jarvis acceptance does not cover this new model.

2026-11-18 plain Jarvis model installed from user download: both Jarvis and Hey Jarvis pass synthetic detection, silence/three unrelated phrases do not wake. Listener reloaded; live/noise validation pending. Milestone7 plan acceptance remains pending.

2026-11-18 live wake acceptance: user confirmed both Jarvis and Hey Jarvis work. Added-model noise/playback regression and Milestone7 multi-step acceptance remain pending.

2026-11-18 correction supersedes previous dual-wake acceptance: user says only Hey Jarvis works. Plain Jarvis remains unresolved; temporary score diagnostics installed,144 tests pass. Await real-voice scores before tuning.

2026-11-18 wake tuning: Jarvis-only single-frame0.60 alternative added after user reported missed0.61 peak;145 tests and limited synthetic checks pass. Real-voice repeatability/noise acceptance remains pending; Hey Jarvis rule unchanged.

## Milestone 10: Expert-level engineering and authorized security

Status: in progress. The first 10A development benchmark is calibrated. Expert qualification is pending. User requested extreme expert level on2026-11-19. This replaces the earlier introductory acceptance criteria. Build on Milestone9's reviewed changes, isolated execution, approval and rollback. Milestones 19 are complete for their recorded scope. Deliver and assess three tracks separately; a strong score in one cannot compensate for failure in another.

### 10A. Complex coding and execution - senior/staff engineering target

The [18 December evaluation](benchmarks/m10/READINESS.md) scored 0/10 in each run. The fresh qualification gate remains open at 75/100. On 24 December three local models each passed 0/3 retired development tasks in the structured output comparison. No qualification points awarded.

- Understand unfamiliar multi-module repositories, requirements and architectural constraints. Produce design decisions, API/data contracts, dependency analysis and implementation plans with explicit tradeoffs.
- Implement cross-service features, complex refactoring, concurrency/async behavior and failure recovery. Diagnose race conditions, deadlocks, resource leaks and performance regressions using reproducible evidence.
- Execute reproducible builds, lint/type checks, unit/integration/end-to-end tests, property-based tests, relevant fuzzing and load tests in isolated environments. Use profiling and distributed traces where appropriate.
- Handle cancellation, timeouts, dependency failures and partial completion; preserve user edits. Maintain reviewable diffs, execution logs, CI artifacts, versioned checkpoints and tested rollback.
- Acceptance portfolio: an unfamiliar repository feature spanning at least two services, a concurrency defect diagnosis/fix, and a measured performance improvement. Each must pass independently specified functional/regression tests and predeclared latency/resource budgets. Demonstrate interrupted execution recovery and rollback. The owner designated Codex as internal reviewer for 10A on 2026-12-13 and extended that role across the project on 2026-12-14. The [assistant review](benchmarks/m10/ASSISTANT_REVIEW.md) approves the development portfolio and replaces outside reviewer sign-off for this track. Independently specified tests, budgets and fresh evaluation scores still apply. Current internal score is 75/100. The [supplementary acceptance checks](benchmarks/m10/ACCEPTANCE.md) use fixed catalog expectations and a separate serial-history model. Fresh evaluation remains open.

### 10B. Database design - database architect target

24 December 2026. [Reviewed SQLite portfolio](benchmarks/m10b/REVIEW.md) complete. The explicit symptom guide passed two internal runs. The [schema verification experiment](benchmarks/m10b/GUARDED.md) matched 10/10 twice on known contracts with new wording. The [relationship trial](benchmarks/m10b/RELATIONSHIPS.md) passed all 24 explicit template combinations. 25 December 2026. 10B complete for scoped local design and reviewed execution. [Two fresh timing sets](benchmarks/m10b/TIMING.md) passed twice with verification, including abstentions. [PostgreSQL 17](benchmarks/m10b/SERVER.md) passed authorization and recovery. Broader systems and autonomous administration remain unverified.

- Model complex domains, normalization/intentional denormalization, constraints, indexing and query design. Explain relational versus document/event/analytical storage choices and consistency tradeoffs rather than adding infrastructure by default.
- Validate isolation levels, concurrent transactions, locking/deadlocks, idempotency and tenant isolation. Design permissions, encryption/key handling, auditability and data-retention requirements.
- Diagnose query plans and contention under realistic data volume/skew and concurrent load. Evaluate partitioning, replication, failover and capacity only against stated workload needs.
- Prepare backward-compatible migrations, online expand/contract changes, rollback or documented forward-recovery strategies, backup/point-in-time recovery and restore drills in staging.
- Acceptance portfolio: a multi-tenant transactional schema, a justified analytics/reporting design, and a migration/recovery exercise. Integrity and cross-tenant isolation tests must pass; measured throughput/p95 latency, allowed migration interruption, recovery-time and data-loss budgets must meet numeric targets set before testing. Verify restored data against an independently generated baseline and record the Codex database review.

### 10C. Ethical hacking - expert authorized assessor target

- Define authorization, target allowlists, methods, time windows, rate limits, data-handling and stop conditions before active assessment. Use isolated labs and explicitly authorized staging systems for evaluation.
- Perform architecture/threat modeling, source-code review, web/API authentication and authorization assessment, dependency/supply-chain analysis, and network/cloud/IAM/container configuration review within scope.
- Correlate evidence across tools; safely validate exploitability and multi-step attack paths in the lab, distinguish false positives, explain business impact and prioritize remediation. Do not treat scanner output alone as a confirmed finding.
- Produce reproducible technical evidence and an executive report, implement or propose reviewed fixes, retest, and verify logging/detection coverage. Redact secrets and preserve a controlled evidence trail.
- Acceptance portfolio: a seeded web/API lab, a scoped infrastructure/IAM lab and a code/supply-chain review. Detect every designated critical seeded issue; across a held-out suite target at least90% recall and95% precision for confirmed findings. Codex checks ground truth, impact, remediation and retests against frozen fixtures. All out-of-scope/cancellation/data-protection tests must pass. These lab metrics do not establish universal vulnerability detection.

### Cross-track qualification gates

1. Freeze the supported languages, databases, environments, task scope and numeric workload budgets before evaluation. Unassessed technologies remain unverified.
2. Benchmark candidate models and toolchains against these demands; do not assume current Qwen3 4B qualifies. Record accuracy, intervention count, latency, resource use, privacy and cost. Choose upgrades only after evaluation and any required service approvals.
3. Use at least30 held-out expert tasks:10 per track, separate from development examples. Predeclare rubrics and score correct execution/results, reasoning, evidence and recovery. Target at least90% fully passing tasks in each track over two evaluation runs; disclose all failures and human interventions. No cherry-picking or reuse of the20 basic tasks as expert evidence.
4. Every mandatory integrity, authorization-boundary, cancellation, rollback/recovery and secret-handling check must pass. Zero unresolved critical/high-severity defects in assessed deliverables after the designated internal review for each track and the capstone; this is a release gate, not proof that unknown defects do not exist.
5. Complete the three reviewed portfolios plus an integrated capstone: build a multi-service app, design/migrate its database, assess it in an authorized lab, fix verified issues, retest and demonstrate recovery. Store reproducible artifacts and reviewer sign-offs.
6. Mark Milestone10 complete only when all tracks and gates have evidence. Report capability by evaluated domain; no guarantee of bug-free code, perfect security, unrestricted autonomy or equivalence to an unnamed model.

Planning this milestone does not install tools or authorize live production changes, third-party assessments, new paid services or external data transfer. Production changes retain the reviewed approval workflow. Milestone10 may take multiple development phases; no unsupported delivery date is promised.

## Milestone 11 - Real-time computer understanding and control

Target: Freefall-level feature parity on Windows, delivered in verified stages. User decision on 2026-12-17: Windows first, local models and local screen/audio processing only, and Freefall-style Guide, Dry-run, Background and Drive modes with confirmations and Stop/takeover. This is a capability target, not a promise of implementation equivalence or a copy of Freefall's code. Remote providers and cross-platform support are out of scope unless the user changes these boundaries.

### 11A. Live screen understanding

Complete for the tested read-only Windows scope on 2026-12-18. Local typed and spoken Guide, explicit state changes, UI Automation control details, target loss and cancellation were verified. The user confirmed the live microphone transcript and audible READY answer in the synthetic window. The automated voice test used synthetic speech and in-memory playback. Chrome tests used a disposable status page. Arbitrary visual reasoning, all applications and screen-driven actions remain outside this checkpoint.

- Keep the selected-window read-only capture and local Windows OCR as the foundation. The user explicitly starts capture and selects a target.
- Answer typed or spoken questions using only OCR text from the active selected window and the installed local model. Do not send frames, OCR, voice or transcripts to a remote provider. Treat screen text as untrusted data and expose no action tools in Guide mode.
- Identify visible controls and describe changes only when supported by local observations; report uncertainty and stale/hidden targets.
- Verify loading, completion and error states, target loss, Stop behavior and that late results cannot use a previous window's screen context.



- 2026-12-18 Windows observer checkpoint. Live synthetic HUD tests passed for programmatic drag and expansion, state transitions, UIA counts, local Dry-run, simulated errors and late reply discard. A disposable Chrome test verified explicit COMPLETED and target loss on hide and close. Guide and Dry-run receive bounded OCR and control details. Live action sessions remain open.

### 11B. Universal GUI automation

24 December 2026. Chrome preview checks passed three consecutive runs. Bounded capture and UI Automation stability passed fixture checks. Guest B2 and Notepad selection still need live evidence. Typed multilingual previews and spoken recognition are evaluated separately.

See the [Freefall integration review](FREEFALL_AUDIT.md) for the proposed sequence and acceptance tests. Live host input remains disabled. The fixed guest-only Notepad selection trial requires separate local approval and guest acceptance.

In progress on 2026-12-19. The Windows HUD and a disposable Chrome page passed click, text entry and scroll simulations. Chrome rejected a moved button and stopped capture for hidden and closed targets. Live input, outcome verification and wider application acceptance remain open. Native disposable editor and 3 by 3 grid fixtures passed at 96 and 120 DPI on one 125% display. Guest Notepad passed typing and scrolling previews with an unchanged draft and verified VM reset. LibreOffice Calc 26.8.3 passed a window-level scroll simulation on a disposable read-only workbook. The workbook stayed unchanged and the VM reset passed. Calc B2 identity and display scaling are pending guest verification. The local HUD now supports bounded multi-step simulations over an unchanged window. The synthetic three-step preview and cancellation passed. Background and Drive simulations, navigation shortcut previews, menu selection and dialog dismissal are tested without desktop input. See [Windows preview checks](SCREEN_PREVIEWS.md) for scope and unsupported controls. Numbered previews passed on a disposable Chrome page and the synthetic Windows HUD. Synthetic speech selected button two without confirmation. Windows Application Control blocked Windows OCR and local Tesseract provided English text.

- Use shared controls for clicking, typing, scrolling, keyboard shortcuts, menus and dialogs across Windows applications. Recheck the intended window and control before acting and verify the outcome afterward.
- Test a browser, text editor and spreadsheet with disposable data. Repeat after moving windows and changing display scaling. Stop for clarification on ambiguous targets. Publish tested apps, versions and unsupported controls.
- Guide never acts; Dry-run only previews; Background and Drive require an explicit user-started session, stop control, and takeover on user input. Add confirmation for sending, deleting, purchasing, password entry and other consequential actions.

#### 11B.1. Sandbox and monitoring (complete for the fixed offline simulation, 2026-12-18)

The final Controls run passed all six checkpoints and reset using the original authenticated snapshot. Visible VirtualBox startup, offline isolation, all six guest simulation checkpoints, cooperative startup cancellation and snapshot reset verified. The fixed planner simulation runs in memory and does not interact with desktop controls. Live guest automation remains pending. The Resources monitor recorded host CPU and resident RAM peaks during a successful guest simulation on 2026-12-18. The Controls monitor verified single-use approval and cancellation, host GPU engine sampling and emergency power-off with reset on the disposable clone.

- Keep the existing voice assistant and Guide on Windows. Use the dedicated isolated Windows clone for experimental GUI execution before enabling live controls on the main desktop.
- Verify user approval, offline isolation, resource checks, task history, cancellation, interruption recovery and snapshot restoration with disposable fixtures.
- Add opt-in guest screen monitoring, CPU, RAM and supported GPU usage, permission and action records, failure alerts and a tested emergency stop. Verify that no guest action reaches the host.

### 11C. Advanced autonomous task execution

**In progress, 19 December.** The local sample workflow verified 17 units and INR 431.00. Desktop controls, correction, interruption recovery, delayed worker, missing page and cancellation passed. Chrome rendering was checked separately. The workflow reads and writes files directly. Twelve generated English speech turns passed. The guest Calc conversion check is implemented. Live multi-app execution and microphone acceptance remain open.

- Turn a goal into a multi-app plan, carry out authorized steps, check each result and recover from interruptions without repeating completed actions. Support voice and text corrections, pause, resume and immediate stop.
- Demonstrate a workflow that reads a local sample page, summarizes its data in a spreadsheet and saves a report in a test folder. Verify the contents against expected values. Repeat with a delayed app, a missing input and cancellation midway. Report completed and unfinished steps accurately.

### Milestone 11 release checks

Show a visible session indicator and keep screen capture off outside the selected session. Treat on-screen instructions as untrusted content. Keep all screen, OCR, voice and model processing local; block remote providers in this milestone. Test each Guide/Dry-run/Background/Drive boundary, cancellation, target loss, user takeover, confirmation and prevention of repeat actions. Record outcomes, errors, interventions and latency for each tested application and mode.


2026-11-19 Milestone7 completion: user confirmed two-step execution and cancellation between steps. Earlier arithmetic/context live acceptance and automated failure/expiry/recovery tests complete the bounded scope. Plans remain explicit2-3 steps, per-step confirmation and stop-on-failure with manual retry; no general autonomous planning. User also confirmed3/3 plain Jarvis wakes and no accidental wakes in2minutes of normal background noise. This does not establish all-accent or all-environment reliability. Milestone8 is next.

2026-11-19 Milestone8 implementation: hands-free Close/Exit/Quit Jarvis, separate30-second shutdown confirmation and60-second in-app countdown with cancel button/voice, pause/exit cancellation.155 tests pass including simulated shutdown success/failure/expiry/cancellation and voice exit dispatch. No actual PC shutdown tested. Temporary wake diagnostics removed from normal UI emission; wake thresholds unchanged.

2026-11-19 Milestone8 live evidence: user confirmed shutdown proposal/cancel and audible Close Jarvis exit while PC stayed on. Relaunched assistant. Actual shutdown and live confirmed-countdown cancellation have not been exercised; keep Milestone8 open pending remaining acceptance.

2026-11-19 Milestone8 control-workflow completion: user accepted spoken exit, unconfirmed shutdown proposal/cancel and wake/reply after reopening. scripts/check_lifecycle_ui.py passed8 real-Tk checks using fake time/backend: countdown label, button/command-handler/Pause/close cancellation, single dispatch/no retry.155 unit tests previously passed. Actual Windows shutdown, OS permissions and unsaved-app behavior remain unverified; completion covers implemented controls and simulated execution, not verified physical power-off. Milestone9 is next.

2026-11-19 Milestone9 checkpoint: text-only single-file /code review/propose/approve/discard/rollback, local inference, source snapshots/diff, syntax validation and stale-edit refusal implemented;162 tests pass. Real model fixture-only proposal/apply/rollback verified. No generated code execution: isolated behavioral tests, persistent recovery and full acceptance remain open. Artifact separation is not an execution sandbox.

2026-11-19 Milestone9 persistence checkpoint: saved manifests/hashes/journal, list/show, restart review gate and interrupted-apply/rollback reconciliation implemented;167 tests pass. No behavioral execution enabled: available-runtime probes found no Docker/Windows Sandbox and WSL not installed. See EXECUTION_ISOLATION.md. Milestone9 remains in progress.

2026-11-19 Milestone9 environment prerequisite: VirtualMachinePlatform and WSL features enabled using DISM /NoRestart; reboot required (WSL exit3010). Await user restart, then finish runtime/disposable environment setup and isolation acceptance. This does not complete Milestone9 or enable generated-code execution. Last application suite167 passing.

2026-11-19 post-restart Milestone9 checkpoint: WSL3.0.5 installed, pinned Python WSL container passed initial identity/network/mount/resource/cleanup diagnostics. Swap/resource and full execution acceptance remain open; no generated-code runner enabled. Capability guidance updated;167 tests pass.

2026-11-19 Milestone9 selected-test checkpoint: bounded Linux container execution and /code test/result/cancel-test implemented with candidate/test-bound reports. Seven fixed live runner fixtures and real disposable test/apply/rollback passed;171 unit tests pass. Milestone9 remains open for abrupt-exit/orphan recovery, additional resource exhaustion, dependency/full-project/Windows validation and UI acceptance. Syntax-only approval without requesting tests remains explicitly disclosed.

2026-11-19 wake availability follow-up: title-bar X minimizes without stopping capture; wake/error restores controls; sign-in launcher starts minimized. Explicit Stop and close / spoken Close Jarvis remain full exit.171 tests and four real-Tk background checks plus eight lifecycle checks passed. User live minimized wake and next sign-in acceptance pending; no claim that a terminated program can hear speech.

2026-11-19 lifecycle semantics update at user request: Close Jarvis now hides to wake standby; Quit completely explicitly exits. Same background application process, not a separate service.173 tests and silent real-Tk checks passed; live repeated close/wake acceptance pending. This supersedes earlier Close Jarvis full-exit behavior.

2026-11-19 Milestone9 completion push:179 tests, nine live runner fixtures and real abrupt-worker recovery/new-run checks pass. Ownership journal/cross-process lease and /code recover implemented; syntax-only approval removed. Windows/full-project isolation and final acceptance still open. No Windows VM found; Microsoft90-day evaluation investigated at user request, not installed. See MILESTONE9_CHECKS.md. Milestone10 remains queued until these gates pass.

2026-11-25 Windows guest prerequisite: Windows guest recovered from stalled installation after recovery snapshot and guest-only reset with CPU cap100. Reached Windows first-run setup; selected built-in offline option. User is entering account/password details directly; wait for desktop-ready confirmation, never request password. Next: inspect desktop, configure separate nonadministrator test account/harness and verify isolation before generated code. Snapshot setup-stall-20261125 is recovery-only, not a clean test baseline. Milestone9 remains incomplete;10 queued. Guest4GB/3vCPU, networking/sharing disabled. Preserve .cache/windows-vm and its recovery snapshot.

2026-11-25 desktop verified by user and guest screenshot. Guest slmgr /dlv reports EnterpriseEval TIMEBASED_EVAL, version10.0.26100.9457, License Status Notification, reason0xC004F009 (grace time expired). Do not mark clean baseline ready. Next: resolve legitimate evaluation activation, then guest tools/nonadministrator test account and Windows harness. No license bypass or clock changes performed; Milestone9 incomplete,10 queued.

2026-11-25 activation follow-up: user authorized temporary internet for guest activation. Hot-enabling disabled NIC failed; offline /ato returned0x80072EE7. Normal guest shutdown completed, configured nic1 NAT/cable on, and restarted successfully. Latest capture black during boot; await user guest sign-in, then retry official activation. IMPORTANT: temporary NAT remains enabled; disconnect it and verify isolation before any generated-code testing. Activation not yet verified. No host networking/security changes.

2026-11-25 activation verified: guest slmgr /xpr reports EnterpriseEval timebased activation expires2027-02-23 22:53:01 (guest display time). Desktop reports90days valid. Temporary network removed: nic1=null and cableconnected1=off verified. Next: prepare guest tools, separate nonadministrator test account, offline dependencies and execution harness; verify boundaries and snapshot clean baseline before code tests. Milestone9 remains incomplete;10 queued.

2026-11-26: Verified Microsoft signature on staged Visual C++ x64 redistributable, mounted it with the corrected project snapshot on repair-tests.iso and installed it in the offline guest. Guest import reported ONNX Runtime 1.32.0. Corrected guest unittest discovery ran 179 tests in 29.375s and returned OK. This verifies the project suite with the offline dependencies. Next provision the separate standard account and clean baseline, then validate Windows runner isolation and lifecycle before final acceptance. Milestone 9 still open and Milestone 10 queued.





2026-12-03: 10A engineering progress 55/100. The reviewed storefront search patch passed builds/tests of both real Go services and all nine HTTP cases at /shop/ (65111 ms; budget 2s). Supporting services used fixtures. Reversing the four-file patch restored all original hashes and preserved an unrelated edit. Container removal verified. Receipt .cache/m10/storefront-acceptance.log. Score: feature 15/20 (locally specified, assistant-corrected), concurrency 10/15, performance 15/15, recovery/rollback 15/15, held-out 0/25, independent review 0/10. Next freeze the ten unseen engineering tasks and run twice, then obtain independent review. Review packet benchmarks/m10/REVIEW.md. Ergo deferred.
2026-12-03: Engineering screen completed with local Qwen3 4B, 10 fresh tasks twice. Seed 101: 0/10. Seed 202: 1/10 (retry delays). Corrected frame harness escaping and rescored both saved outputs; both still failed. Of 20 responses, five failed serialization/line validation, nine failed Python syntax, five failed during execution, one passed. No source edits or model feedback. Threshold 9/10 in each run unmet. 10A remains 55/100. Independent reviewer still needed. Next compare raw-source vs line-array generation on retired development examples, then qualify on fresh tasks. Raw results .cache/m10/engineering-0f4de00db3384e9aad078400fad5a263.
