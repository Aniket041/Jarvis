"""Offline generateContent fixture. No SDK, HTTP transport or credentials."""
from concurrent.futures import Future
import json

from jarvis.code_provider import CodeRequest, CodeRouter
from jarvis.trial_budget import BudgetError, Quote, TrialReply, TrialUnavailable


# Synthetic nanodollar units at standard text rates, 14 December 2026.
PRICE = Quote('mock:gemini-3.1-flash-lite', 512, 1024, 250, 1500)


def payload(request):
    if type(request) is not CodeRequest or request != CodeRouter.preview('add'):
        raise ValueError('Only the synthetic add fixture is permitted.')
    return {
        'contents': [{'role': 'user', 'parts': [
            {'text': request.instruction + ' Return source as physical lines.\n' + request.source}
        ]}],
        'generationConfig': {
            'candidateCount': 1, 'maxOutputTokens': PRICE.output_limit,
            'responseMimeType': 'application/json',
            'responseJsonSchema': {
                'type': 'object', 'required': ['source'], 'additionalProperties': False,
                'properties': {'source': {'type': 'array', 'items': {'type': 'string'}}}
            }
        }
    }


def decode(body):
    try:
        if 'error' in body:
            raise TrialUnavailable('Simulated provider error.')
        candidate, = body['candidates']
        part, = candidate['content']['parts']
        if candidate['finishReason'] != 'STOP' or set(part) != {'text'}:
            raise ValueError('Incomplete or unexpected output.')
        usage = body['usageMetadata']
        inputs = usage['promptTokenCount']
        visible = usage['candidatesTokenCount']
        thoughts = usage.get('thoughtsTokenCount', 0)
        total = usage['totalTokenCount']
        if (any(type(n) is not int or n < 0 for n in (inputs, visible, thoughts, total))
                or not inputs or not visible or total != inputs + visible + thoughts
                or usage.get('toolUsePromptTokenCount') or usage.get('cachedContentTokenCount')):
            raise ValueError('Unknown usage.')
        PRICE.cost(inputs, visible + thoughts)
        text = part['text']
        if not isinstance(text, str) or len(text) > 64000:
            raise ValueError('Invalid output size.')
        source = json.loads(text)
        if not isinstance(source, dict) or not isinstance(source.get('source'), list):
            raise ValueError('Expected an array of lines.')
        return TrialReply(text, inputs, visible + thoughts)
    except (KeyError, TypeError, ValueError) as exc:
        raise BudgetError('Unverified mock response. Retain full reservation.') from exc


class GeminiMock:
    def __init__(self, response):
        self.response = response
        self.requests = []

    def quote(self, request):
        payload(request)
        return PRICE

    def submit(self, request, quote):
        if quote != PRICE:
            raise BudgetError('Trial quote changed.')
        self.requests.append(payload(request))
        job = Future()
        try:
            job.set_result(decode(self.response))
        except (BudgetError, TrialUnavailable) as exc:
            job.set_exception(exc)
        return job
