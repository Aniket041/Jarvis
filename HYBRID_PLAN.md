# JARVIS hybrid AI delivery plan

Adopted 14 December 2026, Asia/Kolkata. This is the active delivery plan. The current runtime still uses local Ollama. No cloud provider, paid budget or data transfer is configured by this plan.

**Goal.** Improve complex task completion while preserving the working offline assistant. Keep Milestones 1–9 at their recorded scope. Milestone 10A stays at 75/100 until it passes fresh evaluation. Start the 10B development database alongside provider work. Continue 10C and the integrated project as their test fixtures become available.

**Ownership.** Codex owns planning, implementation, tests, defect triage, internal review, retesting, evidence and daily handoff during active sessions. The owner has delegated all project reviews to Codex. A review by the implementer is internal. Keep automatic checks and independent expected results. Do not report independent human certification. User decisions remain necessary for paid service use, releasing private data and existing consequential action approvals. Physical observations such as audible pronunciation may still require the user.

## Where work runs

| Request | Default | Optional remote scope |
| --- | --- | --- |
| Wake word, speech input and output, language preferences, ordinary conversation | Local voice engines, SQLite and Ollama | None in the first release |
| Calculator, app control, file search, confirmations, shutdown and cancellation | Existing local handlers and policies | None |
| Complex Python work | Local coding model and isolated runner | First trial uses public exercise instructions or synthetic inputs only |
| Database design | Local disposable database, execution and verification | Synthetic schema descriptions and generated examples after the first trial |
| Defensive review | Local fixtures, logs and evidence | Synthetic, sanitized design questions only after a separate review |

Start with an explicit hybrid option for eligible tasks. Leave existing commands local by default. Never silently escalate on a local failure. Show the requested route, actual provider and model, and any fallback reason. A remote response can propose text or code. Only local validators and the existing approval flow may authorize actions, writes, execution or restart.

## Return to fully offline operation

Make Offline a persistent mode available before, during and after a hybrid trial. Switching to Offline must cancel pending remote jobs, discard late results, clear any unsent queue and prevent new remote calls, including retries. Switching cannot retract a request already delivered. Keep Ollama, local speech models, tools and preferences installed. Cloud credentials must be optional. Provide an offline-only installation profile with no cloud adapter required.

Before release, preload and verify the local models, packages and runner images. Record their hashes and test a cold restart with external networking blocked and no API credential. Local loopback may remain available. Require zero attempts to contact external services from JARVIS, including telemetry and automatic model downloads. Verify wake, microphone, spoken replies, text chat, preferences, permitted local actions, code proposals, isolated tests and rollback. Repeat after switching from Hybrid while a simulated request is in progress. Confirm that Offline persists after restart and no queued content is sent on reconnect.

Publish separate results for offline, hybrid and fallback. Record unavailable internet-dependent tasks. A local model does not acquire remote model weights or reasoning ability from using an API. To close gaps, retain reviewed local tools and tests, compare locally licensed model upgrades on this PC and rerun the same qualification criteria offline. Do not claim offline parity without evidence.

## Mock accounting checkpoint, 14 December 2026

Tests inject a local quote and a temporary SQLite ledger. Integer microcredits measure synthetic input and output units. Each provider starts with zero allowed spend. Reserve both caps at their quoted rates before submission and settle validated usage against the original reservation. Daily limits use the India calendar day at reservation time. Uncertain outcomes retain the maximum. A test may supply a local fallback with the remaining deadline. No production adapter exists. Before a live pilot verify provider-enforced token caps, price coverage, durable shared ledger configuration, authorization and provider-side limits.

## Provider review checkpoint, 14 December 2026

[Provider comparison](PROVIDER_REVIEW.md) completed. A Gemini fixture exercises accounting locally. Keep personal deployment offline under the reviewed use restrictions. No live provider, credentials, billing or model comparison enabled. [SQLite results](benchmarks/m10b/RESULTS.md) include FIFO and index migration drills.

## Daily work queue

Each row is a work session target. Check off only verified work in [TODO.md](TODO.md). Overlap independent development work, but serialize the shared isolated runner. The earlier five-to-eight-week estimate is a planning range contingent on availability, cost and scores. Reforecast after the first paired benchmark. There is no unattended schedule.

| Session | Provider and coding work | Parallel work | Evidence required |
| --- | --- | --- | --- |
| 1 | Capture the local regression baseline. Map calls in `jarvis/chat.py` and `jarvis/code_review.py`. Define a provider interface, local adapter and fake provider. | Define the 10B tenant, order, item and payment invariants and synthetic dataset. | Existing tests stay green. Default and private requests make zero cloud calls. Record schema decisions. |
| 2 | Test routing, payload allowlists and request previews with fakes. Validate structured Python output and reject invalid or unchanged code. | Implement the disposable relational schema, composite tenant boundaries and negative tests. | No implicit access to history, files or preferences. Invalid rows and cross-tenant references fail. |
| 3 | Add request timeouts, cancellation, usage accounting, a hard cost ceiling and local fallback. | Test transaction rollback, conflicting writes, idempotent retries and crash recovery. | Simulate outage, missing credentials, throttling, exhausted balance and cancellation. No double execution or duplicate billing retries. |
| 4 | Compare provider candidates using current official API documentation, cost, data terms and availability. Verify credentials without logging them. Build one adapter against mocked responses. | Capture workload baselines and freeze database acceptance budgets before measuring candidates. | Record the model, terms, pricing date and budget assumptions. No live requests without configured access and spend limits. |
| 5 | Run a small paired public-data pilot if enabled. Otherwise run the full mock suite and continue database work. | Review the schema, query plans, indexes and analytics design. | Compare completed tasks, regressions, total latency, cost and intervention count. Decide whether to expand. |

## Remaining work by track

| Target window | Work | Completion evidence |
| --- | --- | --- |
| Weeks 2–3, 10A | Batch the retired coding tasks across local and hybrid routes. Reserve time for at most one retry on invalid or unchanged output. Use one combined 180-second generation budget including fallback. Verify the original and changed code in isolated environments. Keep rollback and unrelated edits intact. | Freeze model, prompts, allowed tools, task manifest, costs and scoring before two clean runs. Require at least 9/10 fresh expert tasks in **each** run plus mandatory checks. No retired exercises, assistant-corrected answers or leaked reference code count toward the remaining 25 points. |
| Weeks 2–4, 10B | Deliver a tenant-isolated transaction model, justified reporting design, skewed load and lock tests, staged migrations, backup/restore and interrupted recovery. Start with disposable SQLite fixtures. Evaluate a server database separately for server-specific isolation, permissions and recovery requirements. | Freeze workload size, concurrency, throughput, p95 latency, interruption, recovery time and data-loss limits before acceptance. Verify restored records against independently generated totals and hashes. Zero cross-tenant access. Complete both fresh runs and internal review. |
| Weeks 3–5, 10C | Review defensive controls in isolated synthetic fixtures. Cover trust boundaries, access policies, dependency inventory, redacted logging, evidence, remediation and retesting. Keep live systems and production data out of the benchmark. | Freeze scope and ground truth. Detect all designated critical cases, reach at least 90% recall and 95% precision, pass every boundary, privacy and cancellation check, then complete both fresh runs and internal review. |
| Weeks 2–5, desktop and voice | Show routing, offline status, cancellation and local-only mode. Check English, Hindi, Hinglish and Marathi for acknowledgment, commands, follow-ups and fallback. Recheck the existing visual interface and sign-in behavior. | Simulate disconnection and confirm local actions still work. Record real microphone and speaker observations separately from synthetic checks. |
| Weeks 5–8, capstone and release | Build one multi-service app with synthetic data. Migrate its database, review controls, fix findings, interrupt a job and restore it. Test local-only operation, provider outage and rollback to the prior release. | All three portfolios, two runs of ten fresh tasks per track, all mandatory checks, no unresolved critical or high findings, internal review record and reproducible release notes. |

## Cloud activation checklist

1. Select an available provider and model. Confirm permitted payloads, retention settings, authentication and per-request pricing. Do not assume an existing chat subscription pays for API use.
2. Start with zero allowed spend. Set a provider-specific request limit and daily limit only after authorization. Reserve the worst-case charge before dispatch, include concurrent requests, and block if cost is unknown. Count uncertain outcomes conservatively. Cancelled jobs must not be retried or silently resumed.
3. Keep credentials outside the repository and prompts. Build a new request from approved fields. Exclude raw audio, chat history, saved preferences, private source, personal files, credentials, live database rows and raw logs. A future private-data route requires specific consent and a preview of the exact content.
4. Verify that offline mode and a disabled provider cause no outbound inference calls. Test malformed responses, oversized output, budget exhaustion, network failure and cancellation. Discard late replies. If safe, finish locally within the remaining budget. Otherwise report the failure.
5. Compare paired runs on identical inputs. Keep only necessary metadata for cloud trials, including task ID, route, model, latency, cost, pass/fail, intervention and cleanup. Do not reuse local raw transcript logging for private cloud requests.

## Internal review and daily handoff

Use the [review register](REVIEWS.md) for each implementation batch. Freeze acceptance criteria before evaluation. Record findings, changed files, test commands, evidence, limitations and pass, rework or blocked decisions. Re-run affected checks after repairs. A passing review does not award absent benchmark evidence. Scope changes or unresolved high-impact findings reopen the relevant decision.

Start with README, PROGRESS, TODO and the relevant roadmap criteria. At the end of an active session update the checklist, append history and give one exact resume action. Preserve the stop-before-usage-limit workflow.
