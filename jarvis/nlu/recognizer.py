"""Phases 11D.3, 11D.4, 11D.8, 11D.9: Hybrid NLU recognizer with routing priority and latency tracking."""

from collections import defaultdict
import statistics
import time
from typing import Any

from .entities import EntityRegistry, get_default_registry
from .intents import (
    INTENT_METADATA,
    _build_result,
    classify_single_clause,
    split_sequence_clauses,
)
from .model_parser import LocalModelParser
from .normalizer import normalize_input
from .schema import EntityMatch, IntentResult


class LatencyStats:
    """Collects per-stage recognition latencies and computes median and p95."""

    def __init__(self) -> None:
        self._samples: dict[str, list[float]] = defaultdict(list)

    def record(self, category: str, elapsed_ms: float) -> None:
        self._samples[category].append(elapsed_ms)

    def summary(self) -> dict[str, dict[str, float]]:
        report: dict[str, dict[str, float]] = {}
        for cat, vals in sorted(self._samples.items()):
            if not vals:
                continue
            ordered = sorted(vals)
            p95_idx = min(len(ordered) - 1, max(0, int(0.95 * len(ordered)) - 1))
            report[cat] = {
                'count': len(ordered),
                'median_ms': round(statistics.median(ordered), 4),
                'p95_ms': round(ordered[p95_idx], 4),
            }
        return report


def _step_from_clause(step_id: int, clause_res: Any, registry: EntityRegistry, prev_app_step: int | None = None) -> dict[str, Any]:
    deps = [prev_app_step] if prev_app_step is not None else []
    intent = clause_res.intent
    entities = clause_res.entities
    target = (
        entities.get('application')
        or entities.get('website')
        or entities.get('url')
        or entities.get('file')
        or entities.get('folder')
        or entities.get('query')
        or entities.get('text')
        or entities.get('shortcut')
        or entities.get('control')
        or ''
    )
    verification = 'none'
    if intent == 'application.launch':
        verification = 'matching_window'
    elif intent in {'browser.navigate', 'browser.search'}:
        verification = 'expected_destination'
    elif intent == 'application.close':
        verification = 'process_closed'
    elif intent == 'file.open':
        verification = 'file_found'
    params = {k: str(v) for k, v in entities.items() if k != 'target'}
    return {
        'id': step_id,
        'intent': intent,
        'target': str(target),
        'parameters': params,
        'depends_on': deps,
        'verification': verification,
    }


class NLURecognizer:
    """Hybrid NLU engine following strict routing priority:
    1. Guard check (negation / hypothetical / meta)
    2. Deterministic recognition & multi-step parsing
    3. Entity & alias resolution
    4. Context resolution
    5. Fuzzy matching
    6. Local LLM interpretation (optional, when necessary)
    7. Python schema validation
    8. Permission & availability annotation
    """

    def __init__(
        self,
        registry: EntityRegistry | None = None,
        model_parser: LocalModelParser | None = None,
        allow_llm: bool = False,
    ) -> None:
        self.registry = registry or get_default_registry()
        self.model_parser = model_parser
        self.allow_llm = allow_llm
        self.latency = LatencyStats()

    def recognize(self, text: str, context: Any = None) -> IntentResult:
        t_start = time.perf_counter()
        norm = normalize_input(text)
        t_norm = (time.perf_counter() - t_start) * 1000.0

        # Empty / whitespace check
        if not norm.core:
            return _build_result(
                norm,
                'clarification.required',
                method='deterministic',
                confidence=1.0,
                clarification_needed=True,
                clarification_question='Please say or type what you would like me to do.',
                reason='empty_input',
            )

        # 1. Guard check: never execute negated, quoted/meta, or hypothetical requests.
        if norm.is_guarded:
            reason = (
                'negated_request' if norm.has_negation
                else 'hypothetical_request' if norm.is_hypothetical
                else 'meta_question'
            )
            res = _build_result(
                norm,
                'conversation.general',
                method='guard',
                confidence=0.98,
                reason=reason,
            )
            total_ms = (time.perf_counter() - t_start) * 1000.0
            self.latency.record('deterministic', total_ms)
            return IntentResult(**{**res.__dict__, 'latency_ms': {'normalize_ms': round(t_norm, 4), 'total_ms': round(total_ms, 4)}})

        # 2. Check multi-step sequence first if connectors are present
        t_det_start = time.perf_counter()
        clauses = split_sequence_clauses(norm.core)
        if len(clauses) > 1:
            seq_result = self._recognize_sequence(norm, clauses, context, t_start, t_norm)
            if seq_result is not None:
                return seq_result

        # 3. Single-clause deterministic + entity/alias + fuzzy recognition
        clause_res = classify_single_clause(norm.core, self.registry)
        t_det_ms = (time.perf_counter() - t_det_start) * 1000.0

        if clause_res is not None:
            resolved = self._finalize_clause(norm, clause_res, context, t_start, t_norm, t_det_ms)
            return resolved

        # 4. Local LLM fallback (when enabled and deterministic/entity/context/fuzzy did not match)
        t_llm_ms = 0.0
        if self.allow_llm and self.model_parser is not None:
            t_llm_start = time.perf_counter()
            payload, err = self.model_parser.parse(norm.normalized)
            t_llm_ms = (time.perf_counter() - t_llm_start) * 1000.0
            self.latency.record('llm', t_llm_ms)
            if payload is not None:
                intent = payload['intent']
                entities = dict(payload['entities'])
                # Re-verify any app entity against local catalog (never trust model blindly)
                app_name = entities.get('application') or entities.get('app')
                matches: tuple[EntityMatch, ...] = ()
                if app_name:
                    app_match = self.registry.resolve_application(app_name)
                    matches = (app_match,)
                    if app_match.value:
                        entities['application'] = app_match.value
                res = _build_result(
                    norm,
                    intent,
                    entities=entities,
                    entity_matches=matches,
                    method='llm',
                    confidence=payload['confidence'],
                    clarification_needed=payload['clarification_needed'],
                    clarification_question=payload['clarification_question'],
                    steps=tuple(payload.get('steps', ())),
                )
                total_ms = (time.perf_counter() - t_start) * 1000.0
                return IntentResult(**{**res.__dict__, 'latency_ms': {'normalize_ms': round(t_norm, 4), 'llm_ms': round(t_llm_ms, 4), 'total_ms': round(total_ms, 4)}})

        # 5. Graceful fallback when no intent matched and LLM unavailable or declined
        total_ms = (time.perf_counter() - t_start) * 1000.0
        self.latency.record('deterministic', total_ms)
        return IntentResult(
            original_text=norm.original,
            normalized_text=norm.core,
            intent='conversation.general',
            method='fallback',
            confidence=0.5,
            required_permissions=(),
            execution_available=True,
            latency_ms={'normalize_ms': round(t_norm, 4), 'deterministic_ms': round(t_det_ms, 4), 'llm_ms': round(t_llm_ms, 4), 'total_ms': round(total_ms, 4)},
            reason='unmatched_general_or_offline_fallback',
        )

    def _recognize_sequence(self, norm, clauses: list[str], context: Any, t_start: float, t_norm: float) -> IntentResult | None:
        parsed_clauses = []
        for cl in clauses:
            cr = classify_single_clause(cl, self.registry)
            if cr is None:
                return None
            parsed_clauses.append(cr)

        # Build structured steps with dependencies
        steps: list[dict[str, Any]] = []
        all_matches: list[EntityMatch] = []
        step_id = 1
        last_browser_step: int | None = None
        last_file_step: int | None = None
        last_website: str | None = None

        for idx, cr in enumerate(parsed_clauses):
            all_matches.extend(cr.entity_matches)
            # Inherit website from an earlier browser.navigate in the same sequence
            # when the search clause didn't explicitly name a website.
            if cr.intent == 'browser.navigate' and cr.entities.get('website'):
                last_website = cr.entities['website']
            elif cr.intent == 'browser.search' and last_website and not cr.entity_matches:
                cr.entities['website'] = last_website
            # Special case: "Find README and open it"
            if cr.intent == 'application.launch' and cr.entities.get('reference') in {'it', 'that', 'this'} and last_file_step is not None:
                prev_file = steps[last_file_step - 1]['target']
                steps.append({
                    'id': step_id,
                    'intent': 'file.open',
                    'target': prev_file,
                    'parameters': {'file': prev_file},
                    'depends_on': [last_file_step],
                    'verification': 'file_found',
                })
                step_id += 1
                continue

            # If launching a browser, add discovery -> launch steps when followed by browser action
            if cr.intent == 'application.launch' and cr.entity_matches and cr.entity_matches[0].canonical in {'google_chrome', 'microsoft_edge'}:
                app_canon = cr.entity_matches[0].canonical
                steps.append({
                    'id': step_id,
                    'intent': 'application.discover',
                    'target': app_canon,
                    'parameters': {'application': cr.entity_matches[0].value},
                    'depends_on': [],
                    'verification': 'none',
                })
                disc_id = step_id
                step_id += 1
                steps.append({
                    'id': step_id,
                    'intent': 'application.launch',
                    'target': app_canon,
                    'parameters': {'application': cr.entity_matches[0].value},
                    'depends_on': [disc_id],
                    'verification': 'matching_window',
                })
                last_browser_step = step_id
                step_id += 1
                continue

            if cr.intent in {'browser.navigate', 'browser.search'} and last_browser_step is not None:
                steps.append(_step_from_clause(step_id, cr, self.registry, prev_app_step=last_browser_step))
                step_id += 1
                continue

            step = _step_from_clause(step_id, cr, self.registry, prev_app_step=None)
            if cr.intent == 'file.open':
                last_file_step = step_id
            steps.append(step)
            step_id += 1

        total_ms = (time.perf_counter() - t_start) * 1000.0
        self.latency.record('deterministic', total_ms)
        return _build_result(
            norm,
            'action.sequence',
            entities={'steps_count': str(len(steps))},
            entity_matches=tuple(all_matches),
            method='deterministic',
            confidence=min((c.confidence for c in parsed_clauses), default=0.95),
            steps=tuple(steps),
            reason='multi_step_sequence',
        )

    def _finalize_clause(
        self,
        norm,
        cr,
        context: Any,
        t_start: float,
        t_norm: float,
        t_det_ms: float,
    ) -> IntentResult:
        entities = dict(cr.entities)
        clarification_needed = cr.clarification_needed
        clarification_question = cr.clarification_question
        intent = cr.intent
        method = cr.method
        confidence = cr.confidence
        context_refs = dict(cr.context_references or {})

        # Context resolution for follow-up pronouns
        if 'reference' in entities:
            resolved_target = None
            if context is not None and hasattr(context, 'resolve_target'):
                resolved_target = context.resolve_target(intent, entities['reference'])
            if resolved_target:
                entities['application'] = resolved_target
                context_refs['resolved_application'] = resolved_target
                method = 'context'
            else:
                intent = 'clarification.required'
                clarification_needed = True
                clarification_question = 'Which application do you mean? Please say its name.'
                method = 'context'

        # Check installed app status & suggestions for missing apps
        if intent in {'application.launch', 'application.close'} and cr.entity_matches:
            app_match = cr.entity_matches[0]
            if app_match.installed is False and app_match.resolution == 'none':
                suggestions = ', '.join(app_match.candidates) if app_match.candidates else 'none found'
                clarification_needed = True
                clarification_question = (
                    f"Could not find an installed app matching {app_match.raw!r}."
                    + (f" Did you mean: {suggestions}?" if app_match.candidates else " Say 'list apps' to see installed apps.")
                )
            elif app_match.installed is False and app_match.resolution in {'alias', 'fuzzy'}:
                # Alias exists in config, but app is not verified as installed in Windows catalog
                clarification_needed = True
                clarification_question = f"{app_match.value} does not appear to be installed on this computer."

        total_ms = (time.perf_counter() - t_start) * 1000.0
        bucket = 'fuzzy' if method == 'fuzzy' else 'deterministic'
        self.latency.record(bucket, total_ms)
        res = _build_result(
            norm,
            intent,
            entities=entities,
            entity_matches=cr.entity_matches,
            method=method,
            confidence=confidence,
            clarification_needed=clarification_needed,
            clarification_question=clarification_question,
            context_references=context_refs,
        )
        return IntentResult(**{
            **res.__dict__,
            'latency_ms': {
                'normalize_ms': round(t_norm, 4),
                'deterministic_ms': round(t_det_ms, 4),
                'total_ms': round(total_ms, 4),
            },
        })
