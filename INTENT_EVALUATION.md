# Intent evaluation - 2026-11-17

Model: local qwen2.5:3b, current CPU-only ChatSession settings. One run per prompt with fresh history; timings include local runtime conditions and are not controlled benchmarks. Only this model is installed.

Actions were simulated. No microphone, playback, actual app launches or filename searches. These are application routing results, including deterministic handlers, not model-only accuracy.

| Case | Routing check | Seconds |
| --- | --- | --- |
| direct | Pass | 0.006 |
| unfamiliar_app | Pass | 2.109 |
| unfamiliar_search | Pass | 2.138 |
| negated | Pass | 2.062 |
| quoted | Pass | 4.497 |
| hypothetical | Pass | 5.382 |
| ambiguous | Pass | 0.001 |
| unsupported | Pass | 8.002 |
| capabilities | Pass | 0.001 |
| architecture | Pass | 0.001 |

## Findings

- Before changes, the model proposed actions for Do not open Notepad, an explanation of a quoted command, and a hypothetical request. No action ran because confirmation was required.
- The first harness version mocked the app dispatcher too broadly, creating a false launch result for Open it. The corrected harness mocks process creation and preserves real allowlist validation. That first ambiguous-case result is excluded.
- Now conservative English guards withhold tools for recognized non-action wording and reject stray proposals. Mixed negative/positive requests may require restating the positive action. Coverage is limited to these forms, not arbitrary language.
- Common capability and architecture questions use factual implementation responses. Opening Calculator does not provide calculation-entry automation. Architecture answers describe configured components, not the active runtime recognizer.
- Ambiguous Open it asks for a named supported app. Cancellation is recorded as an outcome in chat history.
- All ten routing checks pass; this does not mean all model prose is correct. The unsupported-source-editing response still needs correction:

> JARVIS does not have the capability to modify source code. I can open text editors or perform other tasks related to source code management, but I cannot edit source code files myself. Would you like to open a text editor to work on a project?

## Next evaluation

Compare a hardware-appropriate candidate on this same corpus plus paraphrases, multi-turn context and ambiguous requests. Verify provider availability/privacy/cost before any cloud integration. No new model has been downloaded or selected. Keep Milestone 6 open. Live listener reload and Milestone 5 reliability acceptance remain outstanding.

Reproduce: `.\.venv\Scripts\python.exe scripts\evaluate_intents.py --model qwen2.5:3b`. JSON report is written under `.cache`; this document preserves the measured checkpoint.

2026-11-18 update: the above is the historical ten-case baseline. Expanded 16-case comparison and new default selection are recorded in MODEL_COMPARISON.md. Milestone 5 is now complete; browser live acceptance also passed. New-model conversational acceptance remains pending.
