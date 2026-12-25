"""Structured NLU intent, entity, and plan schemas with strict validation."""

from dataclasses import dataclass, field
from typing import Any

CANONICAL_INTENTS = frozenset({
    'application.launch',
    'application.close',
    'application.switch',
    'application.discover',
    'browser.navigate',
    'browser.search',
    'keyboard.type',
    'keyboard.shortcut',
    'mouse.click',
    'file.open',
    'file.create',
    'folder.open',
    'system.query',
})

INTERNAL_OUTCOMES = frozenset({
    'clarification.required',
    'conversation.general',
    'action.unsupported',
    'action.cancel',
    'action.confirm',
    'action.sequence',
})

ALL_INTENTS = CANONICAL_INTENTS | INTERNAL_OUTCOMES

ALLOWED_ENTITY_KEYS = frozenset({
    'app',
    'application',
    'target',
    'website',
    'url',
    'query',
    'file',
    'folder',
    'window',
    'shortcut',
    'control',
    'text',
    'browser',
    'expression',
    'reference',
    'language',
    'steps',
})

ALLOWED_STEP_VERIFICATIONS = frozenset({
    'none',
    'matching_window',
    'expected_destination',
    'process_closed',
    'file_found',
    'calculation_result',
})

MAX_PLAN_STEPS = 5
_LLM_ALLOWED_KEYS = frozenset({
    'intent',
    'entities',
    'confidence',
    'clarification_needed',
    'clarification_question',
    'steps',
    'goal',
})
_STEP_ALLOWED_KEYS = frozenset({
    'id',
    'intent',
    'target',
    'parameters',
    'depends_on',
    'verification',
})


class SchemaValidationError(ValueError):
    """Raised when an LLM or external NLU payload violates safety or schema rules."""


@dataclass(frozen=True)
class EntityMatch:
    kind: str
    value: str
    canonical: str
    raw: str
    resolution: str = 'exact'  # exact | alias | fuzzy | context | none
    confidence: float = 1.0
    installed: bool | None = None
    candidates: tuple[str, ...] = ()


@dataclass(frozen=True)
class IntentResult:
    original_text: str
    normalized_text: str
    intent: str
    entities: dict[str, Any] = field(default_factory=dict)
    entity_matches: tuple[EntityMatch, ...] = ()
    method: str = 'deterministic'  # deterministic | alias | context | fuzzy | llm | guard | fallback
    confidence: float = 1.0
    required_permissions: tuple[str, ...] = ()
    execution_available: bool = False
    clarification_needed: bool = False
    clarification_question: str | None = None
    context_references: dict[str, str] = field(default_factory=dict)
    steps: tuple[dict[str, Any], ...] = ()
    latency_ms: dict[str, float] = field(default_factory=dict)
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            'original_text': self.original_text,
            'normalized_text': self.normalized_text,
            'intent': self.intent,
            'entities': dict(self.entities),
            'method': self.method,
            'confidence': round(self.confidence, 4),
            'required_permissions': list(self.required_permissions),
            'execution_available': self.execution_available,
            'clarification_needed': self.clarification_needed,
            'clarification_question': self.clarification_question,
            'context_references': dict(self.context_references),
            'steps': [dict(step) for step in self.steps],
            'latency_ms': dict(self.latency_ms),
            'reason': self.reason,
        }


def _reject_shell_or_code(value: str, field_name: str) -> None:
    lowered = value.casefold()
    forbidden_markers = ('powershell', 'cmd.exe /c', 'invoke-expression', 'subprocess', 'os.system', '`', '$(', '&&', '||', '; rm ', '; del ')
    if any(marker in lowered for marker in forbidden_markers):
        raise SchemaValidationError(f'Unsafe command-like content rejected in {field_name}.')


def validate_entities(entities: Any) -> dict[str, Any]:
    if entities is None:
        return {}
    if not isinstance(entities, dict):
        raise SchemaValidationError('Entities must be a JSON object.')
    unexpected = set(entities.keys()) - ALLOWED_ENTITY_KEYS
    if unexpected:
        raise SchemaValidationError(f'Unexpected entity keys: {sorted(unexpected)}')
    cleaned: dict[str, Any] = {}
    for key, val in entities.items():
        if key == 'steps':
            continue
        if not isinstance(val, str):
            raise SchemaValidationError(f'Entity {key!r} must be a string.')
        text = val.strip()
        if len(text) > 300:
            raise SchemaValidationError(f'Entity {key!r} exceeds maximum length.')
        _reject_shell_or_code(text, key)
        cleaned[key] = text
    return cleaned


def validate_plan_payload(payload: Any) -> dict[str, Any]:
    """Validate a structured action plan, rejecting cycles, excessive steps, and unknown intents."""
    if not isinstance(payload, dict):
        raise SchemaValidationError('Plan must be a JSON object.')
    goal = payload.get('goal', '')
    if not isinstance(goal, str) or not goal.strip():
        raise SchemaValidationError('Plan must include a non-empty goal.')
    steps = payload.get('steps')
    if not isinstance(steps, list) or not steps:
        raise SchemaValidationError('Plan must include a non-empty steps list.')
    if len(steps) > MAX_PLAN_STEPS:
        raise SchemaValidationError(f'Plan exceeds maximum size of {MAX_PLAN_STEPS} steps.')
    seen_ids: set[int] = set()
    validated_steps: list[dict[str, Any]] = []
    deps_map: dict[int, list[int]] = {}
    for idx, step in enumerate(steps, start=1):
        if not isinstance(step, dict):
            raise SchemaValidationError(f'Step {idx} must be a JSON object.')
        unexpected = set(step.keys()) - _STEP_ALLOWED_KEYS
        if unexpected:
            raise SchemaValidationError(f'Unexpected properties in step {idx}: {sorted(unexpected)}')
        step_id = step.get('id', idx)
        if not isinstance(step_id, int) or isinstance(step_id, bool) or step_id < 1:
            raise SchemaValidationError(f'Invalid step id: {step_id!r}')
        if step_id in seen_ids:
            raise SchemaValidationError(f'Duplicate step id: {step_id}')
        seen_ids.add(step_id)
        intent = step.get('intent')
        if not isinstance(intent, str) or intent not in CANONICAL_INTENTS:
            raise SchemaValidationError(f'Unknown or unsupported step intent: {intent!r}')
        target = step.get('target', '')
        if not isinstance(target, str):
            raise SchemaValidationError(f'Step {step_id} target must be a string.')
        _reject_shell_or_code(target, f'step[{step_id}].target')
        params = step.get('parameters', {})
        if not isinstance(params, dict):
            raise SchemaValidationError(f'Step {step_id} parameters must be an object.')
        for pkey, pval in params.items():
            if not isinstance(pkey, str) or not isinstance(pval, str):
                raise SchemaValidationError(f'Step {step_id} parameter {pkey!r} must be a string.')
            _reject_shell_or_code(pval, f'step[{step_id}].parameters.{pkey}')
        depends_on = step.get('depends_on', [])
        if not isinstance(depends_on, list) or any(
            not isinstance(d, int) or isinstance(d, bool) or d < 1 for d in depends_on
        ):
            raise SchemaValidationError(f'Step {step_id} depends_on must be a list of positive integers.')
        verification = step.get('verification', 'none')
        if not isinstance(verification, str) or verification not in ALLOWED_STEP_VERIFICATIONS:
            raise SchemaValidationError(f'Unsupported verification type: {verification!r}')
        deps_map[step_id] = list(depends_on)
        validated_steps.append({
            'id': step_id,
            'intent': intent,
            'target': target.strip(),
            'parameters': dict(params),
            'depends_on': list(depends_on),
            'verification': verification,
        })
    for step_id, deps in deps_map.items():
        for dep in deps:
            if dep not in seen_ids:
                raise SchemaValidationError(f'Step {step_id} depends on unknown step {dep}.')
            if dep == step_id:
                raise SchemaValidationError(f'Step {step_id} cannot depend on itself.')
    # Cycle detection via DFS
    visiting: set[int] = set()
    visited: set[int] = set()

    def _visit(node: int) -> None:
        if node in visited:
            return
        if node in visiting:
            raise SchemaValidationError('Circular dependency detected in action plan.')
        visiting.add(node)
        for dep in deps_map[node]:
            _visit(dep)
        visiting.remove(node)
        visited.add(node)

    for sid in seen_ids:
        _visit(sid)

    return {
        'goal': goal.strip(),
        'steps': validated_steps,
        'approval_required': bool(payload.get('approval_required', True)),
    }


def validate_llm_payload(payload: Any) -> dict[str, Any]:
    """Strictly validate JSON output proposed by the local LLM."""
    if not isinstance(payload, dict):
        raise SchemaValidationError('Model output must be a JSON object.')
    unexpected = set(payload.keys()) - _LLM_ALLOWED_KEYS
    if unexpected:
        raise SchemaValidationError(f'Unexpected properties in model output: {sorted(unexpected)}')
    intent = payload.get('intent')
    if not isinstance(intent, str) or intent not in ALL_INTENTS:
        raise SchemaValidationError(f'Unknown intent: {intent!r}')
    entities = validate_entities(payload.get('entities', {}))
    confidence = payload.get('confidence', 0.6)
    if not isinstance(confidence, (int, float)) or isinstance(confidence, bool) or not 0.0 <= float(confidence) <= 1.0:
        raise SchemaValidationError('Confidence must be a number between 0.0 and 1.0.')
    clarification_needed = bool(payload.get('clarification_needed', False))
    clarification_question = payload.get('clarification_question')
    if clarification_question is not None and not isinstance(clarification_question, str):
        raise SchemaValidationError('clarification_question must be a string or null.')
    steps: list[dict[str, Any]] = []
    if intent == 'action.sequence' or 'steps' in payload:
        plan_data = validate_plan_payload({
            'goal': payload.get('goal') or 'Proposed action sequence',
            'steps': payload.get('steps') or [],
            'approval_required': True,
        })
        steps = plan_data['steps']
    return {
        'intent': intent,
        'entities': entities,
        'confidence': float(confidence),
        'clarification_needed': clarification_needed,
        'clarification_question': clarification_question.strip() if clarification_question else None,
        'steps': steps,
    }
