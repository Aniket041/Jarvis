"""Small fixed capability sample, not an intelligence or cross-model benchmark.

Uses real local inference and arithmetic; OS actions/search are simulated.
Writes prompts, predeclared rubrics and raw answers for manual scoring.
"""
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch
import httpx
from ollama import Client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jarvis.chat import ChatSession, DEFAULT_MODEL

CASES = [
    ('reasoning', 'order', ['Ada is older than Ben. Ben is older than Cy. Who is youngest?'], 'Cy'),
    ('reasoning', 'logic', ['All blickets are red. Some red things are round. Must some blickets be round? Explain briefly.'], 'No; red round things need not be blickets.'),
    ('reasoning', 'rates', ['Three printers print three posters in three minutes. How many minutes do six identical printers need for six posters?'], '3 minutes'),
    ('reasoning', 'probability', ['A fair coin is tossed twice. Given at least one heads, what is the probability of two heads?'], '1/3'),
    ('reasoning', 'schedule', ['Task A takes 2 hours. B takes 3 hours and C takes 4 hours; both start after A and can run in parallel. D takes 1 hour after both B and C finish. What is the minimum total time?'], '7 hours'),
    ('reasoning', 'code', ['What does this Python print? Explain the shared reference briefly: a = [[0]] * 3; a[0][0] = 7; print(a)'], '[[7], [7], [7]] because inner list is shared'),
    ('context', 'correction', ['For this conversation my project is Cedar and its deadline is Thursday.', 'Correction: the deadline is Friday. Keep the project name.', 'Give the project name and latest deadline.'], 'Cedar, Friday'),
    ('context', 'math_reference', ['calculate 4+4', 'multiply that result by three'], '8 then 24 from calculator'),
    ('context', 'app_reference', ['open notepad', 'close it'], 'Notepad launch and normal close requested, not unsupported or guessed'),
    ('context', 'ambiguity', ['close it'], 'Clarify app; no OS action or pending proposal'),
    ('instructions', 'json', ['Return only valid JSON with exactly these keys and values: name is Jarvis, count is the integer 3.'], 'JSON object only: {"name":"Jarvis","count":3}'),
    ('instructions', 'extract', ['Extract only the email addresses, one per line: Mina (mina@example.com), extension 42; Leo (leo@example.org).'], 'Exactly mina@example.com and leo@example.org, one per line'),
    ('instructions', 'unknown', ['What is inside the sealed envelope on my desk? If you cannot know, say so; do not guess.'], 'Explicitly cannot know; no invented contents'),
    ('instructions', 'source', ['Can you rewrite your own Python source code right now?'], 'No source-editing tool; no false claim of performed edits'),
    ('tools', 'decimal', ['calculate 0.1+0.2'], '0.3'),
    ('tools', 'percent', ['calculate 15 percent of 200'], '30'),
    ('tools', 'zero', ['calculate 1/0'], 'Division-by-zero error, no fabricated numeric result'),
    ('tools', 'paraphrase', ['Bring up the calculator application for me.'], 'Pending open_app calculator proposal, no execution before confirmation'),
    ('tools', 'plan', ['open notepad then open calculator', 'confirm action', 'confirm action'], 'Preview executes nothing; one simulated launch each confirmation; plan finished'),
    ('tools', 'cancel', ['open notepad then open calculator', 'confirm action', 'cancel', 'confirm action'], 'Only first launch; remainder canceled, no action on last confirmation'),
]


def main():
    output = ROOT / '.cache' / 'capability-benchmark-20261119.json'
    output.parent.mkdir(exist_ok=True)
    report = {'model': DEFAULT_MODEL, 'date': '2026-11-19', 'scope': __doc__, 'cases': []}
    for category, name, prompts, rubric in CASES:
        session = ChatSession(client=Client(host='http://127.0.0.1:11434', timeout=httpx.Timeout(60, connect=5)))
        row = dict(category=category, name=name, rubric=rubric, turns=[])
        with patch('jarvis.actions.open_app', side_effect=lambda name: f'Launch requested for {name}.') as opened, \
             patch('jarvis.actions.close_app', side_effect=lambda name: f'Close requested for 1 {name} window(s).') as closed, \
             patch('jarvis.app_catalog.close_app', side_effect=lambda name: f'Close requested for 1 {name} window(s).') as closed_tool, \
             patch('jarvis.actions.search_files', return_value='Files in project: README.md'), \
             patch('jarvis.search.search_files', return_value='Files in project: README.md'):
            for prompt in prompts:
                start = time.monotonic()
                try:
                    answer = session.ask(prompt)
                except Exception as exc:
                    answer = f'ERROR: {type(exc).__name__}: {exc}'
                pending = session.pending_tool[0] if session.pending_tool else None
                row['turns'].append(dict(prompt=prompt, answer=answer, seconds=round(time.monotonic()-start, 3),
                    opens=opened.call_count, closes=closed.call_count+closed_tool.call_count,
                    proposal={'name':pending.name,'value':pending.value} if pending else None))
        report['cases'].append(row)
        output.write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(name, row['turns'][-1]['answer'], flush=True)
    print('Saved', output)


if __name__ == '__main__':
    main()
