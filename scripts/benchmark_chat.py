"""Measure local model latency on synthetic prompts; never executes tools."""
import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ollama import Client
from jarvis.chat import DEFAULT_MODEL, SYSTEM_PROMPT
from jarvis.tools import TOOL_SPECS, capability_prompt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gpu', type=int, default=0)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    client = Client(host='http://127.0.0.1:11434', timeout=45)
    rows = []
    prompts = ['In one sentence, why does ice float on water?',
               'Briefly describe the computer tasks you can carry out right now.',
               'Bring up the calculator application for me.']
    for prompt in prompts:
        start = time.monotonic()
        try:
            r = client.chat(model=DEFAULT_MODEL, messages=[
                {'role': 'system', 'content': SYSTEM_PROMPT + capability_prompt()},
                {'role': 'user', 'content': prompt}], tools=TOOL_SPECS,
                options={'num_gpu': args.gpu, 'num_ctx': 4096, 'num_predict': 256, 'temperature': 0.3}, keep_alive='5m')
            row = dict(prompt=prompt, seconds=round(time.monotonic()-start, 3),
                       answer=r.message.content, tool_calls=[c.model_dump() for c in (r.message.tool_calls or [])],
                       load_seconds=round((r.load_duration or 0)/1e9, 3),
                       prompt_seconds=round((r.prompt_eval_duration or 0)/1e9, 3),
                       generation_seconds=round((r.eval_duration or 0)/1e9, 3),
                       tokens=r.eval_count)
        except Exception as exc:
            row = dict(prompt=prompt, seconds=round(time.monotonic()-start, 3), error=f'{type(exc).__name__}: {exc}')
        rows.append(row)
        print(json.dumps(row), flush=True)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(dict(model=DEFAULT_MODEL, gpu=args.gpu, results=rows), indent=2), encoding='utf-8')
        if 'error' in row:
            return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
