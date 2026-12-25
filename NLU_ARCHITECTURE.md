# JARVIS NLU & Action Planning Architecture (Milestone 11D)

## Overview

Milestone 11D upgrades JARVIS from rigid command matching to a local-first, hybrid Natural Language Understanding (NLU) and structured action planning pipeline implemented in `jarvis/nlu/` and integrated into `jarvis/plans.py`, `jarvis/task_context.py`, `jarvis/actions.py`, and `jarvis/chat.py`.

## Module Structure

- `jarvis/nlu/__init__.py` — Public exports for NLU schemas, normalizer, entity registry, and recognizer.
- `jarvis/nlu/schema.py` — Canonical intents (`CANONICAL_INTENTS`), internal routing outcomes (`INTERNAL_OUTCOMES`), `EntityMatch`, `IntentResult`, and strict Python validation (`validate_llm_payload`, `validate_plan_payload`).
- `jarvis/nlu/normalizer.py` — Phase 11D.1 normalization (`normalize_input`) with NFKC Unicode normalization, conversational wrapper stripping, language detection (`en`, `hi`, `mr`, `mixed`), and preservation of quotes, URLs, filenames, negations, hypotheticals, meta-questions, and typing payloads.
- `jarvis/nlu/entities.py` — Phase 11D.2 `EntityRegistry` loading `aliases.json` and resolving applications, websites/URLs, folders, and shortcuts in strict order: exact match -> configured alias -> `difflib` fuzzy match, with Windows `app_catalog` installation verification.
- `jarvis/nlu/intents.py` — Phase 11D.3 deterministic pattern classifier and multi-step clause splitter (`classify_single_clause`, `split_sequence_clauses`, `INTENT_METADATA`).
- `jarvis/nlu/model_parser.py` — Phase 11D.4 optional local Qwen3 4B JSON parser via Ollama (`LocalModelParser`) with strict schema validation and graceful offline fallback.
- `jarvis/nlu/recognizer.py` — `NLURecognizer` orchestrating routing priority and `LatencyStats` (median and p95 per stage).
- `jarvis/nlu/aliases.json` — Configurable entity and alias registry for applications, websites, folders, and keyboard shortcuts.

## Supported Intents

### Canonical Intents (13)

1. `application.launch`
2. `application.close`
3. `application.switch`
4. `application.discover`
5. `browser.navigate`
6. `browser.search`
7. `keyboard.type`
8. `keyboard.shortcut`
9. `mouse.click`
10. `file.open`
11. `file.create`
12. `folder.open`
13. `system.query`

### Internal Routing Outcomes (6)

- `clarification.required`
- `conversation.general`
- `action.unsupported`
- `action.cancel`
- `action.confirm`
- `action.sequence`

## Recognition Priority

1. **Guard check**: Negated, quoted/meta, and hypothetical sentences are never executed (`conversation.general`).
2. **Deterministic recognition**: Exact control commands, single-clause patterns, and multi-step sequences.
3. **Entity and alias resolution**: Exact catalog match -> `aliases.json` -> installation verification via `jarvis.app_catalog.catalog()`.
4. **Context resolution**: Short-lived `TaskContext` (`last_verified_app`, `last_verified_browser`, `last_verified_website`, `last_selected_file`, `last_selected_folder`, `last_search_query`, isolated `typed` vs `voice` confirmations).
5. **Fuzzy matching**: `difflib` candidate matching with ambiguity detection (`clarification.required` when close candidates exist).
6. **Local LLM interpretation**: Optional Qwen3 4B JSON output when deterministic/entity/context/fuzzy layers do not match.
7. **Python schema validation**: Rejects invalid JSON, unknown intents, unexpected properties, shell/code markers, cycles, and plans exceeding `MAX_PLAN_STEPS` (5).
8. **Permission & availability check**: Annotates required permissions and execution availability.

## Permission Model & Safety Boundaries

- Recognition is strictly separated from execution.
- Multi-step plans (`ActionPlan`) default to `approval_required: true`, verify prerequisites, and halt dependent steps if an earlier step fails.
- Online browser navigation/search and model-proposed app launches require explicit `confirm action`.
- Live host keyboard/mouse input (`keyboard.type`, `keyboard.shortcut`, `mouse.click`) and `application.switch` / `file.create` remain disabled in direct chat and return clear preview-only/unsupported responses.
- Fuzzy-only matches never auto-execute sensitive actions, and aliases never assume an application is installed without catalog verification.
