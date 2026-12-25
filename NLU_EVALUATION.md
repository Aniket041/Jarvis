# JARVIS Milestone 11D — NLU Evaluation Report

Date: 2026-12-25 (Asia/Kolkata)
Evaluation script: `scripts/evaluate_nlu.py`
Test cases: `tests/nlu_eval_cases.py`
Raw receipt: `.cache/nlu-evaluation.json`

## Evaluation Scope & Conditions

- **200 primary natural-language cases** across all 12 required categories:
  - Direct commands: 20
  - Conversational requests: 20
  - Synonyms: 15
  - Spelling mistakes: 20
  - Application and website aliases: 15
  - Short instructions: 10
  - Multi-step requests: 25
  - Contextual follow-ups: 20
  - English and Hinglish (including Devanagari Hindi/Marathi): 20
  - Ambiguous instructions: 15
  - Invalid and unsupported requests: 10
  - Negated, quoted and hypothetical requests: 10
- **15 held-out generalization cases** (`HELD_OUT_CASES`) evaluated separately.
- **Execution mode**: Simulated Windows app catalog (`FAKE_CATALOG`) and simulated step executor (`_simulated_executor`). No real applications were launched, no personal files accessed, and no live OS input was injected.

## Measured Accuracy Results

| Metric | Main 200 | Held-Out (15) | Acceptance Target |
| --- | --- | --- | --- |
| Intent classification accuracy | 100.0% (200/200) | 100.0% (15/15) | >= 98% |
| Entity extraction accuracy | 98.45% | 100.0% | >= 97% |
| Action-plan accuracy | 95.83% | 100.0% | >= 95% |
| Context resolution accuracy | 95.0% | 100.0% | — |
| Simulated execution success | 100.0% | 100.0% | >= 95% |
| Incorrect execution count | 0 | 0 | 0 |
| Clarification accuracy | 100.0% | — | — |

> [!NOTE]
> Simulated execution success (100.0%) reflects simulated catalog and executor checks only and is not counted as live OS execution.

## Measured Latency (in-process Python, offline deterministic/fuzzy/planning)

| Stage | Samples | Median (ms) | p95 (ms) |
| --- | --- | --- | --- |
| Deterministic recognition | 193 | 0.0583 | 0.2199 |
| Fuzzy matching | 6 | 0.5740 | 0.6480 |
| Action planning | 24 | 0.0433 | 0.1083 |
| Execution verification (simulated) | 21 | 0.0100 | 0.0217 |

- Local LLM interpretation latency is not reported in the deterministic 200-case run because all 200 structured cases resolved without invoking Ollama; offline fallback when Ollama is unavailable is verified in `tests/test_nlu_11d.py`.

## Known Limitations & Remaining Blockers

1. **Live execution acceptance**: Live OS app launch/window verification, live browser navigation confirmation, and live voice/microphone NLU turns remain pending manual live acceptance.
2. **Unsupported host input**: `keyboard.type`, `keyboard.shortcut`, `mouse.click`, `application.switch`, and `file.create` are classified and reported as preview-only/unsupported in chat; live host input remains disabled per Milestone 11B safety boundaries.
3. **Live Ollama NLU latency**: End-to-end Qwen3 4B JSON parsing latency on unfamiliar free-form instructions depends on local Ollama warm/cold state and was not benchmarked live in this automated run.
