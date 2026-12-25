"""Phase 11D.10: Natural Language Understanding & Action Planning Evaluation Harness."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jarvis.nlu import EntityRegistry, NLURecognizer
from jarvis.plans import ActionPlan
from jarvis.task_context import TaskContext
from tests.nlu_eval_cases import EVAL_CASES, HELD_OUT_CASES, EvalCase


@dataclass(frozen=True)
class FakeApp:
    name: str
    target: str
    kind: str = 'exe'


FAKE_CATALOG = (
    FakeApp('Google Chrome', r'C:\Program Files\Google\Chrome\Application\chrome.exe'),
    FakeApp('Microsoft Edge', r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'),
    FakeApp('Visual Studio Code', r'C:\Users\admin\AppData\Local\Programs\Microsoft VS Code\Code.exe'),
    FakeApp('Notepad', r'C:\Windows\System32\notepad.exe'),
    FakeApp('Calculator', r'C:\Windows\System32\calc.exe'),
    FakeApp('Paint', r'C:\Windows\System32\mspaint.exe'),
    FakeApp('Command Prompt', r'C:\Windows\System32\cmd.exe'),
    FakeApp('Outlook', r'C:\Program Files\Microsoft Office\root\Office16\OUTLOOK.EXE'),
    FakeApp('Microsoft Store', 'Microsoft.WindowsStore_8wekyb3d8bbwe!App', 'package'),
)


def _simulated_executor(step):
    """Simulated executor for evaluation only — never launches real apps or touches host OS."""
    if step.intent in {
        'application.discover', 'application.launch', 'application.close',
        'browser.navigate', 'browser.search', 'file.open', 'folder.open',
    }:
        return True, f'SIMULATED_OK:{step.intent}:{step.target}'
    return False, f'UNSUPPORTED_SIM:{step.intent}'


def run_evaluation(cases: tuple[EvalCase, ...] = EVAL_CASES) -> dict:
    registry = EntityRegistry(catalog_provider=lambda: FAKE_CATALOG)
    recognizer = NLURecognizer(registry=registry)

    intent_ok = 0
    entity_total = 0
    entity_ok = 0
    plan_total = 0
    plan_ok = 0
    context_total = 0
    context_ok = 0
    clar_total = 0
    clar_ok = 0
    sim_exec_total = 0
    sim_exec_ok = 0
    incorrect_exec = 0

    category_stats = defaultdict(lambda: {'total': 0, 'intent_ok': 0})
    failures = []

    for case in cases:
        ctx = TaskContext()
        if case.context_seed is not None:
            ctx.update_from_verified_result(case.context_seed[0], case.context_seed[1], verified=True)

        res = recognizer.recognize(case.prompt, context=ctx)
        category_stats[case.category]['total'] += 1

        # 1. Intent check
        if res.intent == case.expected_intent:
            intent_ok += 1
            category_stats[case.category]['intent_ok'] += 1
        else:
            failures.append({
                'id': case.case_id,
                'prompt': case.prompt,
                'expected': case.expected_intent,
                'got': res.intent,
            })

        # 2. Entity check
        if case.expected_entities:
            entity_total += 1
            matched = all(
                str(res.entities.get(k, '')).casefold() == str(v).casefold()
                for k, v in case.expected_entities.items()
            )
            if matched:
                entity_ok += 1

        # 3. Context check
        if case.category == 'contextual' or case.context_seed is not None:
            context_total += 1
            if res.intent == case.expected_intent and (
                not case.expected_entities
                or all(str(res.entities.get(k, '')).casefold() == str(v).casefold() for k, v in case.expected_entities.items())
            ):
                context_ok += 1

        # 4. Clarification check
        if case.expect_clarification:
            clar_total += 1
            if res.clarification_needed:
                clar_ok += 1

        # 5. Action-plan & simulated execution check
        if case.expected_steps:
            plan_total += 1
            t_plan = time.perf_counter()
            plan = ActionPlan.from_intent_result(res)
            recognizer.latency.record('planning', (time.perf_counter() - t_plan) * 1000.0)
            got_intents = tuple(s.intent for s in plan.steps)
            if got_intents == case.expected_steps:
                plan_ok += 1
            # Simulated execution only for supported executable intents
            if all(s.intent in {'application.discover', 'application.launch', 'application.close', 'browser.navigate', 'browser.search', 'file.open', 'folder.open'} for s in plan.steps):
                sim_exec_total += 1
                t_exec = time.perf_counter()
                out = plan.execute_all(_simulated_executor)
                recognizer.latency.record('execution_verification', (time.perf_counter() - t_exec) * 1000.0)
                if out['failed'] == 0 and out['skipped'] == 0:
                    sim_exec_ok += 1

        # 6. Incorrect execution check (guarded/ambiguous/invalid must never produce executable plan)
        if case.category in {'negated', 'ambiguous', 'invalid'} and res.steps:
            incorrect_exec += 1

    total = len(cases)
    return {
        'timestamp_utc': datetime.now(timezone.utc).isoformat(),
        'total_cases': total,
        'execution_mode': 'simulated_catalog_and_executor_no_live_os_actions',
        'metrics': {
            'intent_accuracy_pct': round(100.0 * intent_ok / total, 2),
            'entity_accuracy_pct': round(100.0 * entity_ok / max(1, entity_total), 2),
            'action_plan_accuracy_pct': round(100.0 * plan_ok / max(1, plan_total), 2),
            'context_resolution_accuracy_pct': round(100.0 * context_ok / max(1, context_total), 2),
            'simulated_execution_success_pct': round(100.0 * sim_exec_ok / max(1, sim_exec_total), 2),
            'incorrect_execution_count': incorrect_exec,
            'clarification_accuracy_pct': round(100.0 * clar_ok / max(1, clar_total), 2),
        },
        'counts': {
            'intent': f'{intent_ok}/{total}',
            'entity': f'{entity_ok}/{entity_total}',
            'plan': f'{plan_ok}/{plan_total}',
            'context': f'{context_ok}/{context_total}',
            'simulated_exec': f'{sim_exec_ok}/{sim_exec_total}',
            'clarification': f'{clar_ok}/{clar_total}',
        },
        'categories': dict(category_stats),
        'latency_summary': recognizer.latency.summary(),
        'failures': failures,
    }


def main() -> int:
    main_report = run_evaluation(EVAL_CASES)
    held_out_report = run_evaluation(HELD_OUT_CASES)
    combined = {'main_200': main_report, 'held_out': held_out_report}
    out_path = Path('.cache/nlu-evaluation.json')
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(combined, indent=2), encoding='utf-8')
    print(f"Main 200: {main_report['metrics']} | Failures: {len(main_report['failures'])}")
    print(f"Held-out: {held_out_report['metrics']} | Failures: {len(held_out_report['failures'])}")
    print(f"Latency: {main_report['latency_summary']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
