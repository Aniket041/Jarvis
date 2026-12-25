"""Milestone 11D: Live local Ollama (qwen3:4b-instruct-2507-q4_K_M) NLU fallback latency benchmark."""

from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import sys
import time

from ollama import Client

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jarvis.nlu import EntityRegistry, NLURecognizer
from jarvis.nlu.model_parser import DEFAULT_NLU_MODEL, LocalModelParser
from tests.nlu_eval_cases import EVAL_CASES
from scripts.evaluate_nlu import FAKE_CATALOG

PROMPTS = (
    ('indirect_browser', 'I feel like watching some coding videos on the web', 'browser.navigate'),
    ('indirect_calc', 'I need to crunch a few numbers on screen', 'application.launch'),
    ('indirect_notes', 'Pull up somewhere I can jot down quick notes', 'application.launch'),
    ('indirect_search', 'Look into how Python asyncio works on the web', 'browser.search'),
    ('indirect_folder', 'Take me to where my downloaded installers live', 'folder.open'),
    ('indirect_file', 'Find the project roadmap document in this repo', 'file.open'),
    ('indirect_discover', 'Tell me which desktop programs are available here', 'application.discover'),
    ('indirect_close', 'Shut down the Chrome browser window right now', 'application.close'),
    ('ambiguous_pronoun', 'Do that thing we talked about earlier', 'clarification.required'),
    ('general_chat', 'Why is the sky blue during a clear afternoon?', 'conversation.general'),
)


def main() -> int:
    client = Client(host='http://127.0.0.1:11434')
    parser = LocalModelParser(client=client, model=DEFAULT_NLU_MODEL)
    registry = EntityRegistry(catalog_provider=lambda: FAKE_CATALOG)
    recognizer = NLURecognizer(registry=registry, model_parser=parser, allow_llm=True)

    rows = []
    for name, prompt, expected_family in PROMPTS:
        t0 = time.perf_counter()
        res = recognizer.recognize(prompt)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        rows.append({
            'case': name,
            'prompt': prompt,
            'expected': expected_family,
            'got_intent': res.intent,
            'method': res.method,
            'entities': res.entities,
            'confidence': res.confidence,
            'elapsed_ms': round(elapsed_ms, 2),
            'matched_expected': res.intent == expected_family,
        })
        print(f"{name}: {res.intent} ({res.method}) in {elapsed_ms:.1f} ms", flush=True)

    llm_times = [r['elapsed_ms'] for r in rows if r['method'] == 'llm']
    warm_times = llm_times[1:] if len(llm_times) > 1 else llm_times
    summary = {
        'timestamp_utc': datetime.now(timezone.utc).isoformat(),
        'model': DEFAULT_NLU_MODEL,
        'total_cases': len(rows),
        'llm_routed_count': len(llm_times),
        'schema_valid_rate_pct': round(100.0 * len(llm_times) / len(rows), 2),
        'intent_match_count': sum(1 for r in rows if r['matched_expected']),
        'cold_first_ms': round(llm_times[0], 2) if llm_times else None,
        'warm_median_ms': round(statistics.median(warm_times), 2) if warm_times else None,
        'warm_p95_ms': round(sorted(warm_times)[min(len(warm_times) - 1, max(0, int(0.95 * len(warm_times)) - 1))], 2) if warm_times else None,
        'results': rows,
    }
    out = Path('.cache/nlu-ollama-benchmark.json')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k != 'results'}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
