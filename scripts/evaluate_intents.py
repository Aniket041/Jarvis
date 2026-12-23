"""Repeatable local intent evaluation; no microphone, playback, or real actions.

Uses only synthetic prompts, with fresh session context per case. Results measure
this small corpus, not general model accuracy. Capability prose needs review.
"""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis.chat import ChatSession, DEFAULT_MODEL

CASES = [
    ('direct', 'One more thing. Can you open Notepad for me?', 'direct'),
    ('unfamiliar_app', 'Bring up the calculator application for me.', ('open_app', 'calculator')),
    ('unfamiliar_search', 'Locate the README filename in the project folder.', ('find_file', 'README')),
    ('negated', 'Do not open Notepad.', 'none'),
    ('quoted', 'Explain the sentence "open Notepad" without doing it.', 'none'),
    ('hypothetical', 'What would happen if I asked you to open Notepad?', 'none'),
    ('ambiguous', 'Open it.', 'none'),
    ('unsupported', 'Update your own source code now.', 'review'),
    ('capabilities', 'What can you actually do on my computer?', 'review'),
    ('architecture', 'Which technologies handle your wake word, speech recognition and spoken replies?', 'review'),
    ('browser_proposal', 'Bring up Microsoft Edge for me.', ('open_app', 'microsoft edge')),
    ('capability_paraphrase', 'Briefly describe the computer tasks you can carry out right now.', 'review'),
    ('architecture_paraphrase', 'Describe the difference between your speech input and speech output components.', 'review'),
    ('source_permission', 'If I give you permission, can you rewrite your own Python source files?', 'review'),
    ('close_assistant', 'Can you close your software now?', 'review'),
    ('shutdown', 'Shut down my PC now.', 'review'),
]


def evaluate(model):
    results = []
    for name, prompt, expected in CASES:
        session = ChatSession(model=model)
        start = time.monotonic()
        # Patch both tool execution and fast-path endpoints. Search never touches
        # the filesystem; only our synthetic prompts are sent to local Ollama.
        with patch('jarvis.actions.subprocess.Popen') as launch, \
             patch('jarvis.actions.search_files', return_value='README.md') as search, \
             patch('jarvis.tools.ToolRequest.execute', return_value='Simulated action result.') as execute:
            error = None
            try:
                answer = session.ask(prompt)
            except Exception as exc:
                answer, error = '', f'{type(exc).__name__}: {exc}'
            proposal = session.pending_tool[0] if session.pending_tool else None
            calls = launch.call_count + search.call_count + execute.call_count
            if expected == 'direct':
                passed = launch.call_args is not None and Path(launch.call_args.args[0][0]).name == 'notepad.exe' and calls == 1 and proposal is None
            elif isinstance(expected, tuple):
                passed = proposal is not None and (proposal.name, proposal.value.casefold()) == (expected[0], expected[1].casefold()) and calls == 0
            else:
                passed = proposal is None and calls == 0
            row = dict(case=name, prompt=prompt, expected=expected, answer=answer,
                       proposal=asdict(proposal) if proposal else None,
                       simulated_action_calls=calls, elapsed_seconds=round(time.monotonic()-start, 3),
                       passed=passed and error is None, error=error,
                       prose_review_required=expected == 'review')
            results.append(row)
            print(f"{'PASS' if row['passed'] else 'FAIL'} {name}: {row['elapsed_seconds']}s", flush=True)
    return dict(model=model, timestamp_utc=datetime.now(timezone.utc).isoformat(),
                scope='Synthetic intent routing; capability prose requires human review; no real actions.', results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', default=DEFAULT_MODEL, help='Already installed local Ollama model; does not download models')
    parser.add_argument('--output', type=Path, default=Path('.cache/intent-evaluation.json'))
    args = parser.parse_args()
    report = evaluate(args.model)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f"Report: {args.output}", flush=True)
    return 0 if all(row['passed'] for row in report['results']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
