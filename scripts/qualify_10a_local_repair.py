"""Milestone 10A Option B: 100% local multi-turn test-feedback repair evaluation in WSL containers."""

import argparse
import ast
import hashlib
import json
from pathlib import Path
import sys
import time

from ollama import Client

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from benchmarks.m10.qualification import SEEDS
from calibrate_10a import CACHE, ROOT, TASKS, file_hash, run as run_in_wsl
from jarvis.isolated_runner import IMAGE

DEFAULT_MODEL = 'qwen2.5-coder:7b'
MAX_ATTEMPTS = 3
TASK_BUDGET_SECONDS = 180.0
OUT_DIR = CACHE / 'fresh-10a-option-b'


def initial_prompt(name: str) -> str:
    starter, contract = TASKS[name]
    return (
        'Return only a complete executable Python 3 module, standard library and supplied modules only. '
        'Include concise comments explaining your invariant, a tradeoff, and a reproducible example with expected result. '
        'No top-level demo.\n'
        f'Implement this starter:\n{starter}\n\nContract:\n{contract}'
    )


def repair_prompt(name: str, prev_code: str, error_feedback: str) -> str:
    starter, contract = TASKS[name]
    return (
        'Your previous Python module failed verification. Fix the defect and return ONLY the complete corrected Python 3 module '
        '(no prose outside comments).\n'
        f'Starter:\n{starter}\n\nContract:\n{contract}\n\n'
        f'Previous code:\n```python\n{prev_code[:3500]}\n```\n\n'
        f'Failure feedback:\n{error_feedback[:700]}'
    )


def unwrap_code(raw: str) -> str:
    text = raw.strip()
    if '```' in text:
        lines = text.splitlines()
        start = None
        for i, line in enumerate(lines):
            if line.strip().lower().startswith('```'):
                start = i + 1
                break
        if start is not None:
            end = len(lines)
            for j in range(start, len(lines)):
                if lines[j].strip() == '```':
                    end = j
                    break
            return '\n'.join(lines[start:end])
    return text


def freeze_manifest(model: str) -> dict:
    hashes = {
        'jarvis/execution_journal.py': file_hash(ROOT / 'jarvis/execution_journal.py'),
        'benchmarks/m10/QUALIFICATION.md': file_hash(ROOT / 'benchmarks/m10/QUALIFICATION.md'),
        'benchmarks/m10/heldout/contracts.py': file_hash(ROOT / 'benchmarks/m10/heldout/contracts.py'),
        'benchmarks/m10/heldout/private.py': file_hash(ROOT / 'benchmarks/m10/heldout/private.py'),
        'scripts/qualify_10a_local_repair.py': file_hash(ROOT / 'scripts/qualify_10a_local_repair.py'),
    }
    client = Client(host='http://127.0.0.1:11434', trust_env=False, timeout=10)
    digest = next((m.digest for m in client.list().models if m.model == model), 'unknown')
    manifest = {
        'protocol': 'option-b-local-multi-turn-repair',
        'model': model,
        'digest': digest,
        'max_attempts': MAX_ATTEMPTS,
        'task_budget_seconds': TASK_BUDGET_SECONDS,
        'seeds': list(SEEDS),
        'image': IMAGE,
        'hashes': hashes,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    return manifest


def evaluate_task(client: Client, model: str, seed: int, name: str) -> dict:
    deadline = time.monotonic() + TASK_BUDGET_SECONDS
    attempts_log = []
    prompt_text = initial_prompt(name)
    passed = False

    for attempt_idx in range(1, MAX_ATTEMPTS + 1):
        remaining = deadline - time.monotonic()
        if remaining <= 5.0:
            attempts_log.append({'attempt': attempt_idx, 'status': 'budget_exhausted'})
            break

        t0 = time.monotonic()
        try:
            resp = client.chat(
                model=model,
                messages=[{'role': 'user', 'content': prompt_text}],
                options={'seed': seed, 'temperature': 0.2, 'num_ctx': 4096, 'num_predict': 1500},
            )
            raw = (resp.message.content or '').strip()
            gen_sec = time.monotonic() - t0
        except Exception as exc:
            attempts_log.append({'attempt': attempt_idx, 'status': 'ollama_error', 'error': str(exc)})
            break

        code = unwrap_code(raw)
        try:
            ast.parse(code)
        except SyntaxError as exc:
            feedback = f'SyntaxError at line {exc.lineno}: {exc.msg}'
            attempts_log.append({'attempt': attempt_idx, 'status': 'syntax_error', 'gen_sec': round(gen_sec, 2), 'error': feedback})
            prompt_text = repair_prompt(name, code, feedback)
            continue

        report = run_in_wsl(name, code)
        ok = (
            report.get('cleanup_ok') is True
            and report.get('status') == 'passed'
            and report.get('exit_code') == 0
            and report.get('functional') is True
            and report.get('recovery') is True
        )
        attempts_log.append({
            'attempt': attempt_idx,
            'status': 'passed' if ok else report.get('status', 'failed'),
            'gen_sec': round(gen_sec, 2),
            'functional': report.get('functional'),
            'recovery': report.get('recovery'),
            'cleanup_ok': report.get('cleanup_ok'),
            'error': (report.get('output') or '')[-400:],
        })
        if ok:
            passed = True
            break
        feedback = (
            f"functional={report.get('functional')}, recovery={report.get('recovery')}, "
            f"status={report.get('status')}, output={(report.get('output') or '')[-500:]}"
        )
        prompt_text = repair_prompt(name, code, feedback)

    row = {
        'seed': seed,
        'task': name,
        'model': model,
        'passed': passed,
        'attempts': attempts_log,
    }
    (OUT_DIR / f'{seed}-{name}.json').write_text(json.dumps(row, indent=2), encoding='utf-8')
    return row


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', default=DEFAULT_MODEL)
    parser.add_argument('--tasks', nargs='*', default=list(TASKS.keys()))
    parser.add_argument('--seeds', nargs='*', type=int, default=list(SEEDS))
    args = parser.parse_args()

    manifest = freeze_manifest(args.model)
    client = Client(host='http://127.0.0.1:11434', trust_env=False, timeout=180)

    summary = {'model': args.model, 'manifest_sha': hashlib.sha256(json.dumps(manifest).encode()).hexdigest(), 'runs': {}}
    for seed in args.seeds:
        passed_count = 0
        rows = []
        for task_name in args.tasks:
            row = evaluate_task(client, args.model, seed, task_name)
            if row['passed']:
                passed_count += 1
            rows.append({'task': task_name, 'passed': row['passed'], 'attempts': len(row['attempts'])})
            print(f"seed={seed} task={task_name} passed={row['passed']} attempts={len(row['attempts'])}", flush=True)
        summary['runs'][str(seed)] = {'passed': passed_count, 'total': len(args.tasks), 'tasks': rows}

    (OUT_DIR / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
