"""Exercise the local planner with disposable labels. No captures or user actions."""
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jarvis.freefall import ElementTable, KillSwitch
from jarvis.screen_demo import CaptureFrame, CaptureObservation
from jarvis.screen_plan import PlanError
from jarvis.screen_sequence import build_sequence

CASES = (
    ('View the loading indicator then show the completed state', ('Click Show loading state', 'Click Show completed state')),
    ('Display an error', ('Click Show error state',)),
    ('Open the printer settings', ()),
    ('Click Send', ()),
    ('Click Show error state then click Show error state', ()),
    ('Scroll down then click Show completed state', ('scroll down', 'Click Show completed state')),
)


def main():
    labels = ('Show loading state', 'Show completed state', 'Show error state', 'Send')
    table = ElementTable('fixture', 1, 800, 600, {
        i: dict(role='button', title=title, x=40, y=i*50, w=150, h=38)
        for i, title in enumerate(labels, 1)
    })
    observation = CaptureObservation(CaptureFrame(800, 600, b'', time.time()), '', 'READY', table)
    passed = 0
    for goal, expected in CASES:
        start = time.monotonic()
        try:
            plan = build_sequence(goal, 'fixture', observation, KillSwitch(), cancelled=lambda: False)
            ok = plan.steps == expected
            output = f'{plan.steps}, {plan.turns} turns, {plan.refusals} invalid'
        except PlanError as exc:
            output = str(exc)
            ok = not expected and output.startswith(('No clear match.', 'Sensitive actions', 'Repeated step'))
        passed += ok
        print('PASS' if ok else 'FAIL', goal, round(time.monotonic()-start, 2), output, flush=True)
    print(f'{passed}/{len(CASES)} matched. No steps were executed.')
    return int(passed != len(CASES))


if __name__ == '__main__':
    raise SystemExit(main())
