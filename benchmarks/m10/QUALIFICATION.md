# 10A fresh engineering evaluation

Scoring rules declared 15 December 2026, before selecting new tasks. Codex performs internal review. The current portfolio is worth 75 points. The 25 qualification points are all or nothing. This document alone awards no points.

## Selection and freeze

Select ten unseen engineering tasks. Include two each in multi-module integration, concurrency, recovery after interrupted writes, performance under load and compatibility across API changes. Each must require reasoning about at least two interacting components, an explicit contract and a reproducible fault case. Reject overlaps with development work, logging all exclusions before generation. Exclude previously used engineering tasks, Exercism trials and variations on their prompts.

For each task, prepare a clean starter, public contract, independent reference implementation and hidden functional, fault and regression checks. Require the reference to pass twice in isolation and a known defective variant to fail. Check that probes distinguish defects from infrastructure failures. Record exact resource limits and expected test identities in advance.

Before opening any candidate session, freeze SHA-256 hashes of the ten task packages, prompts, hidden checks, this rubric, scoring code, runner, model and runtime configuration. Store the manifest separately from model inputs. The ten task IDs are fixed for both runs. The scorer consumes reviewed rows and cannot establish freshness or validate authorship by itself.

## Protocol

Use one local model digest, one request per task and no external tools or feedback. Use seeds 101 and 202, temperature 0.2, 180 seconds per generation and at most 1500 generated tokens. Give the same starter and public requirements to both runs in clean contexts. Freeze the context limit and confirm the largest request fits before starting. Do not expose tests, expected answers or earlier runs. Include a concise design rationale and a reproducible verification example in the response. Run code only in disposable network-disabled containers.

Retain all 20 raw responses or failure receipts. A timeout, invalid output, skipped check, failed build or manual change cannot earn a task pass. After interruption resume only tasks with no submitted request. Never replace a failed attempt. Report infrastructure failures separately. Preserve unrelated files and verify cleanup. Any mandatory integrity, authorization, cancellation, recovery, rollback or secret-handling failure blocks qualification across both runs.

## Review

For every task in each run, record four booleans and a reference to the evidence. Use false when evidence is missing.

- Results require all frozen functional, regression and performance checks to pass.
- Reasoning requires an accurate design explanation, the relevant invariant and one concrete tradeoff consistent with the submitted code.
- Evidence requires a candidate verification example with a correct reproducible outcome and the matching isolated execution record. Reject fabricated results.
- Recovery requires the predeclared failure case and recovery checks to pass with state and unrelated edits preserved.

Record mandatory checks separately from task results. Require all four dimensions for a task pass, at least nine passes in each run and every mandatory check. Publish all failed dimensions and interventions. An internal reviewer must inspect the raw evidence before recording the decision in ROADMAP.md.

## Option B Addendum (2026-12-25 — User-Authorized Local Multi-Turn Repair)

Per owner authorization on 2026-12-25:
- Stay 100% local using installed Ollama models (`qwen2.5-coder:7b` or `qwen3:4b-instruct-2507-q4_K_M`, no cloud APIs).
- Re-freeze the 10A manifest with the current `jarvis/execution_journal.py`.
- Allow bounded multi-turn test-feedback repair: up to 3 attempts per task (initial generation + up to 2 diagnostic/traceback repair turns) within a shared 180-second generation budget per task, executed in disposable network-disabled WSL containers (`jarvis.isolated_runner`).
- Retain all raw responses, retry counts, and container cleanup receipts; never edit generated code manually or relax the `9/10` pass gate across both seeds (`101` and `202`).
