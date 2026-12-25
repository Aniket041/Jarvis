"""Phase 11D.4: Local Qwen3 4B JSON intent parser with strict Python schema validation."""

import json
import re
from typing import Any

from .schema import ALL_INTENTS, SchemaValidationError, validate_llm_payload

DEFAULT_NLU_MODEL = 'qwen3:4b-instruct-2507-q4_K_M'

_NLU_SYSTEM_PROMPT = (
    'You are the NLU parser for JARVIS. Classify the user instruction into JSON ONLY. '
    'Do not output prose, markdown fences, or shell commands. '
    f'Allowed intents: {", ".join(sorted(ALL_INTENTS))}. '
    'Allowed entity keys: app, application, target, website, url, query, file, folder, '
    'window, shortcut, control, text, browser, expression, reference, language. '
    'Output JSON schema: '
    '{"intent": str, "entities": {str: str}, "confidence": float, '
    '"clarification_needed": bool, "clarification_question": str|null}. '
    'For negated, quoted, or hypothetical sentences, use "conversation.general". '
    'If unclear or ambiguous, set "intent": "clarification.required", "clarification_needed": true.'
)

_JSON_BLOCK_RE = re.compile(r'\{.*\}', re.DOTALL)


def _extract_json_object(raw_text: str) -> Any:
    text = raw_text.strip()
    if text.startswith('```'):
        text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text, flags=re.I | re.DOTALL).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = _JSON_BLOCK_RE.search(text)
        if not match:
            raise SchemaValidationError('Model output did not contain valid JSON.')
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise SchemaValidationError(f'Invalid JSON from model: {exc}') from exc


class LocalModelParser:
    """Optional local Qwen3 4B fallback parser via Ollama."""

    def __init__(self, client: Any = None, model: str = DEFAULT_NLU_MODEL):
        self.client = client
        self.model = model

    def parse(self, text: str) -> tuple[dict[str, Any] | None, str | None]:
        """Return (validated_payload, error_reason). Returns (None, reason) on unavailable or invalid output."""
        if self.client is None:
            return None, 'ollama_unavailable'
        try:
            response = self.client.chat(
                model=self.model,
                messages=[
                    {'role': 'system', 'content': _NLU_SYSTEM_PROMPT},
                    {'role': 'user', 'content': text},
                ],
                format='json',
                options={'temperature': 0.0, 'num_ctx': 2048, 'num_predict': 220},
            )
            content = getattr(getattr(response, 'message', None), 'content', None)
            if not content and isinstance(response, dict):
                content = response.get('message', {}).get('content')
            if not isinstance(content, str) or not content.strip():
                return None, 'empty_model_reply'
            raw_obj = _extract_json_object(content)
            validated = validate_llm_payload(raw_obj)
            return validated, None
        except SchemaValidationError as exc:
            return None, f'schema_rejected: {exc}'
        except Exception as exc:
            return None, f'ollama_error: {type(exc).__name__}'
