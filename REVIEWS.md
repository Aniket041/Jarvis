# Internal review register

Codex owns internal reviews for all remaining JARVIS work under the 14 December 2026 delegation. Codex may also implement the changes. These records do not establish external or independent human certification.

| Scope | Decision | Evidence or remaining work |
| --- | --- | --- |
| Milestones 1–9 | Retain recorded scope | [Roadmap](ROADMAP.md). Recheck affected features during hybrid integration. |
| 10A development portfolio | Accepted internally | [Review and addendum](benchmarks/m10/ASSISTANT_REVIEW.md). 75/100. [Bookstore repair](benchmarks/m10/BOOKSTORE.md) failed for Qwen. Separate assistant solution passed 20 public and 486 supplementary checks. Cache feedback improved the guided retry to 3/20. A later two-assignment study passed 20 public tests and 1,410 price checks after explicit guidance and parser normalization. [Satellite](benchmarks/m10/EXPRESSION_REPAIR.md) improved from 3/9 to 9/9 and passed 197 generated shapes after the targeting rule changed. Frozen [Dominoes transfer](benchmarks/m10/EXPRESSION_REPAIR.md#dominoes-transfer-14-december-2026) failed 0/13 with 13 runtime errors and a rejected retry. Offline replay verified. The subsequent --check-locals run blocked both faulty proposals. No repaired candidate ran in that trial. With --exclude-rejected the final retry changed L34 instead of L11 and still failed 0/13. Offline replay verified all outcomes. [Whole-function Dominoes](benchmarks/m10/DOMINO_FUNCTION.md) reached 8/13, including 19/80 solvable and 382/382 impossible supplementary checks. Retry timed out. Guided path repair reached 12/13 but accepted invalid chains on 135 impossible inputs. The assistant control passed all 475 checks. Broken-link feedback produced identical code in 169.49 seconds total. Loop-only retry repeated the faulty loop and was rejected before execution. Header-only retry fell to 4/13 and 24/462. Added call checks and verified rejection on saved responses. Exact-call guidance plus removal of a duplicate return passed 13/13 and 462/462 on separate replay. Strict trial rejected the retry. [POV transfer](benchmarks/m10/POV_TRANSFER.md) with source-derived signatures reached 2/15, with no gain on generated cases and 43 new input changes. Scoped POV rejected three extra methods and the retry timed out. Separate assistant control passed 15 public and 872 generated checks with unchanged inputs. Split POV preserved inputs but failed all 153 root checks. Root-only POV failed 0/8 public and 0/153 generated root checks. Both saved replies used unavailable attributes. Live POV field validation rejected both replies before execution. Replay confirmed both decisions. Standalone POV retry passed 3/8 public and 34/153 generated root checks. It preserved the inputs but failed all actual root changes. Guided two-stage POV passed all 156 map and 153 root checks plus eight public root tests. The guided path retry and isolated replay passed 15/15 public and 872/872 generated checks, preserving inputs. [Readiness review](benchmarks/m10/READINESS.md) found 1/10 twice on the retired suite and 3/23 on general SGF repair. Guided parser generation failed. Independent SGF control passed all 23 public and 50 supplemental checks. Value-reader model output failed syntax validation, then timed out. Compact reader failed raw validation twice. JSON-only diagnostic passed 91/320 distinct inputs. Split SGF reader required three assistant changes to pass 344 combined checks. The raw decoder passed 74/158 and scanner syntax failed. Revised SGF prompts produced an unedited scanner passing 322/322. The separate decoder retry scored 52/158. Combination blocked. The guided SGF escape-pair retry preserved ordinary newlines and converted tabs correctly. Isolated replay passed all 344 combined checks. SGF property parsing timed out under the shared budget. A separate guided retry corrected swapped reader outputs and passed 216/216 in replay. Single SGF nodes passed 255/255 on the first guided generation and isolated replay. Sequence and branching parsers each passed 147/147 with guided prompts and isolated replay. The assistant-written SGF interface passed all 23 original tests and eight extra checks in isolation. The local adapter attempt redefined supplied functions and was rejected before execution. Replay confirmed the rejection. No exercise score was produced. Body-only trial improved from 0/31 to 24/31 after cursor feedback. Seven failures involved blank ValueError messages. No fresh points. Fresh evaluations remain open. |
| Hybrid architecture | Initial routing checks passed | [Hybrid plan](HYBRID_PLAN.md). Chat remains local. Project proposals use the local adapter. tests/test_code_provider.py checks the synthetic preview, default route, timeout and shared validation. Coding Offline persistence, queued cancellation, running-result rejection and timeout passed. Fresh router process recorded zero Python socket attempts. Synthetic pricing, concurrent reservations, failed submissions, outage, throttling and deadline-aware mock fallback passed. Local Qwen and static replay passed the isolated add check. Five [Gemini fixture checks](PROVIDER_REVIEW.md) passed. Personal deployment eligibility, full app restart and real provider limits remain open. No external inference path has been approved for release. |
| 10B | Accepted at evaluated scope, 25 December 2026 | Codex reviewed [SQLite](benchmarks/m10b/REVIEW.md), [guarded decisions](benchmarks/m10b/TIMING.md) and [PostgreSQL 17](benchmarks/m10b/SERVER.md). No unresolved high or critical finding for the bounded preview and test portfolio. Five timing corrections, eight abstentions, 40/40 verified, three server drills passed. Reject unverified automated deployment and standalone model qualification. |
| 10C | Accepted at evaluated scope, 25 December 2026 | Codex reviewed isolated Web/API, Infra/IAM, and Code/Supply-Chain labs (`scripts/check_m10c.py`, `tests/test_m10c.py`). 13/13 pre-remediation findings (12 crit/high, 0 FP), 0/0 post-remediation, 100.0% recall and 100.0% precision on held-out suite; out-of-scope, cancellation, and secret-redaction checks pass. |
| Desktop and multilingual | Open | Offline and hybrid status, cancellation, measured live recognition and pronunciation. |
| Capstone and release | Capstone verified at lab scope, 25 December 2026; 10A fresh 9/10 gate open | `scripts/check_m10_capstone.py` and `tests/test_m10_capstone.py` verified multi-service orders, v1->v2 migration rollback/recovery, crash-replay idempotency, and 10C security remediation/retest. Full Milestone 10 release remains gated on 10A fresh 9/10 evaluations. |

## Review record format

For each decision append the date, scope, reviewer and implementation involvement, change identifier or file hashes, frozen criteria, commands and results, evidence paths, known limits, severity and disposition of findings, retest results and next action. Redact sensitive details. A review cannot replace a required test or owner authorization.

## 14 December 2026 planning review

Codex wrote and reviewed the plan. The local baseline passed all 232 tests using the project Python with -m unittest discover -s tests. Accepted for implementation planning. Live cloud use and offline restoration have no release approval or test evidence yet. Verify the local adapter and fake provider first.

## 2026-12-15 - Diagnostic repair and qualification protocol

The assistant-written handler restored 31/31 while preserving the generated conversion and cursor checks. Local 7B could not load. The 3B handler scored 20/31 and its retry failed validation. Keep 10A at 75/100. Qualification scoring tests use synthetic rows only.

## 2026-12-19 Windows interaction review

Accepted for simulation only. [Screen checks](SCREEN_PREVIEWS.md) and [planner tests](FREEFALL_AUDIT.md) cover read-only preview routes, menu and dialog boundaries, named navigation shortcuts, revalidation and user takeover. 528 tests passed. No live GUI capability claim. Calc B2 in the disposable guest, live speech checks and real action outcome verification remain open.

## 2026-12-19 - Sample report

Fixed local paths, pinned source, immutable publication and verification receipts constrain this exercise. Approved for the supplied sample. Stop is cooperative. File validation assumes a trusted workspace. Real application control and live voice remain unverified.

## 2026-12-23 - Sandbox controls

The timed readiness watch cannot start a VM or retain a password. One-use review binds the display and task options to a specific source bundle. The guest selection module is absent from normal bundles. No release of general live control. Full guest checks and recovery evidence remain outstanding.

## 2026-12-24 - Windows integration and endurance

- scripts/check_capture_backlog.py --sustained generated 1501 1080p frames in 1516.06 seconds. All 303 slow reads reported gaps. Loss of the target displaced pending pixels. Python allocations peaked at 12.35 MiB and retained 0.04 MiB. This excludes native process memory.
- scripts/check_sandbox_wait.py --expiry expired in 600.89 seconds across 121 simulated readings without requesting credentials or starting a VM. A separate host sample met the reserve in 523 of 661 readings over 55 minutes.
- scripts/check_uia_stability.py passed 160/160 adjacent pairs after excluding volatile title-bar subtrees from proposals. Window controls and documents passed at 96 and 120 DPI. WPF B2 passed at three scales at 120 DPI, refusing changed values and movement. scripts/check_screen_chrome.py passed three consecutive runs with a startup settling interval for the test profile. Production stale checks unchanged.
- scripts/check_screen_hud.py --voice-plan verified generated English audio to editable draft and cancellation. scripts/check_navigation_speech.py and check_mixed_speech.py exposed poor synthetic localized recognition. Base and Turbo each matched 0/16 positive navigation cases and offered no incorrect proposals in eight negative cases. Mixed Indic two-step positives also failed. Keep current model and test real voice separately.

- Final verification. scripts/check_plan_languages.py matched 47/47 in standard and reversed order with zero inappropriate proposals. These are development cases. Maximum time was 33.55 seconds on the first run and 0.84 seconds on the second. The exact whole phrases Go forward a page and Go forward one page require an eligible Next page button. Tests cover missing targets and forwarding refusals. HUD --routes, --sequence and --voice-plan passed. Compilation and 566 tests passed. No live guest acceptance claimed.

## 2026-12-24 - 10A review

Reviewed all development trial outcomes and verified cleanup for every executed candidate. Confirmed the frozen audit still lists all 20 original attempts. Compilation and 573 tests passed. Reference format compatibility passed on all ten starters. Generated code failed the development comparison in benchmarks/m10/READINESS.md. No change to official scores.

24 December follow-up. Phase indexing retained all public clauses and grouped their numbers by validation, state and order, effects and recovery. The 3B trial in structured-10a-28bca70c8b154f289e00bfdf1f886718 compiled all three candidates but all failed functional assertions. Cleanup verified. Compilation and 574 project tests passed. The 23 development attempts include repeated work on three retired exercises. No new qualification evidence.

## 2026-12-24 - 12A accepted for local project management

Ten workspace tests cover command routing, abrupt process exit and restore, isolation across windows, concurrent creation, ambiguous names, inert project data, pagination and failure rollback. scripts/check_report_desktop.py exercised the real Projects button, unsent draft preservation, project creation and report regression checks on disposable data. Compilation and 584 tests passed. Voice phrases were exercised as text. No physical microphone or OS reboot was tested. No background execution or model context injection.

## 2026-12-24 - 12B through 12E workspace acceptance

- 12B. A fresh local Ollama session retrieved the expected synthetic inventory color. FTS search, editing, deletion, per-project isolation, tool refusal and Devanagari vowel marks passed. Legacy workspace records remained available.
- 12C. Tested explicit approval, grant expiry, revocation, denied edits, audit isolation and cross-project job access. Real desktop refused a job without permission.
- 12D. Real Tk checklist export and both background sample report groups passed in disposable workspaces. Abrupt child exit after the spreadsheet checkpoint recovered without rewriting that file. Changed outputs, pause, cancel and project switching tested. No unattended service or arbitrary command dispatch.
- 12E. Live capacity read and simulated low RAM and disk verified. Alternate coding route, memory refusal and unload request validated with mocks. Default local model unchanged. No live alternate inference claim.
- Python compilation and 601 unit/integration tests passed. No paid dependency added.

## 24 December 2026 - 11B guest validation

The first two runs opened Calc and verified scroll simulation. The second returned no visible UIA grid. The read-only IA2 fallback loaded and rejected an empty test window locally. Live attempts hit sleep and extraction time limits before reaching the probe. No positive guest B2 evidence. Reset and powered-off state verified. A later retry was blocked before boot. A temporary worker-thread Windows awake request was acquired and released in a smoke test. The 480-second installer and 490-second host extraction limits retain an independent 90-second launcher and 120-second desktop window. All 605 tests passed. Manual sleep and lingering VirtualBox processes can still interrupt subsequent runs.


## 2026-12-25 - Milestone 10C, Capstone, and 11D Ollama NLU Benchmark

- **10C**: `scripts/check_m10c.py` and `tests/test_m10c.py` (3/3) passed: 13 pre-remediation findings (12 crit/high, 0 false positives), 0 post-remediation findings, 100.0% recall and 100.0% precision on held-out suite, and passing out-of-scope, cancellation, and secret-redaction checks.
- **Capstone**: `scripts/check_m10_capstone.py` and `tests/test_m10_capstone.py` (1/1) passed: v1->v2 migration rollback + clean retry, crash-after-reserve replay recovery without double deduction, and IDOR/SQLi remediation retest.
- **10A**: Remains 75/100; `scripts/check_structured_10a.py` stopped in `audit_10a.py` due to pre-existing uncommitted `jarvis/execution_journal.py` edit (preserved per rules), and local 3B/4B/7B models remain below the 9/10 fresh qualification gate.
- **11D Live Ollama Benchmark**: `scripts/benchmark_nlu_ollama.py` (`qwen3:4b-instruct-2507-q4_K_M`) routed 9/10 unfamiliar prompts to LLM (100% valid JSON schema on LLM replies; cold first 35,761.73 ms, warm median 2,054.49 ms, warm p95 2,460.67 ms; 6/10 intent match on indirect phrasing).


## 2026-12-25 - Milestone 10A Option B Local Multi-Turn Repair Evaluation

- Updated `benchmarks/m10/QUALIFICATION.md` with the user-authorized Option B addendum (100% local, up to 3 repair attempts within 180s/task, re-frozen manifest including `jarvis/execution_journal.py`).
- Ran `scripts/qualify_10a_local_repair.py --seeds 101` with `qwen2.5-coder:7b` in disposable network-disabled WSL containers (`.cache/m10/fresh-10a-option-b/`).
- Result: **0/10** passed (`coalesce` passed `functional=True` but failed `recovery=False`; `drain` and `journal` hit `budget_exhausted` on attempt 3; the other 7 tasks failed `functional` assertions). Every executed container confirmed `cleanup_ok=True`.
- Decision: Keep Milestone 10A at **75/100**. Even with 3-turn test-feedback repair, local `qwen2.5-coder:7b` on this 4 GB VRAM / 11.7 GB RAM laptop does not meet the `9/10` qualification gate; reaching `9/10` requires Option A (a stronger cloud/hybrid coding model) or Option C (accepting `75/100` as the local-only ceiling).
