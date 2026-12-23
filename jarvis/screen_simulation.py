"""Offline simulation shared by the HUD and the disposable Windows runner."""
import asyncio
from dataclasses import dataclass

from .freefall import (
    DryRunBackend, Executor, Frame, KillSwitch, Rejected, SafetyGate,
    SessionClock, describe_command, parse_all, plan_background_messages,
)

PREVIEW_ROUTES = ('Dry-run', 'Background preview', 'Drive preview')


@dataclass(frozen=True)
class DryRunStep:
    raw: str
    verdict: str
    reason: str = ''
    events: tuple[str, ...] = ()


@dataclass(frozen=True)
class DryRunEvaluation:
    steps: tuple[DryRunStep, ...] = ()
    rejected: tuple[str, ...] = ()
    posted_events: tuple[str, ...] = ()
    route: str = 'Dry-run'

    def summary(self) -> str:
        lines = ['DRY-RUN PREVIEW - NOTHING EXECUTED']
        if self.route == 'Drive preview':
            lines.append('Drive preview uses simulated events. A live action would need foreground focus.')
        elif self.route == 'Background preview':
            lines.append('Background preview uses simulated window messages. No focus change.')
        for step in self.steps:
            label = 'would ask' if step.verdict == 'confirm' else step.verdict
            detail = f' ({step.reason})' if step.reason else ''
            events = f" -> {', '.join(step.events)}" if step.events else ''
            lines.append(f'- [{label}] {step.raw}{detail}{events}')
        for item in self.rejected:
            lines.append(f'- [rejected] {item}')
        if not self.steps and not self.rejected:
            lines.append('No executable UI commands found.')
        return '\n'.join(lines)


async def _evaluate_dry_run_async(
    commands_text: str,
    *,
    frame_width: int = 1280,
    frame_height: int = 720,
    context: str = '',
    platform: str = 'windows',
    route: str = 'Dry-run',
) -> DryRunEvaluation:
    if route not in PREVIEW_ROUTES:
        raise ValueError('Unknown simulation route.')
    parsed = parse_all(commands_text, width=frame_width, height=frame_height)
    gate = SafetyGate(live=False, platform=platform)
    backend = DryRunBackend()
    executor = Executor(backend, SessionClock(), KillSwitch(), live=False)
    frame = Frame(jpeg=b'', width=frame_width, height=frame_height, t=0.0)
    steps: list[DryRunStep] = []
    rejected: list[str] = []
    simulated = []

    for item in parsed:
        if isinstance(item, Rejected):
            rejected.append(f'{item.raw}: {item.reason}')
            continue
        verdict = await gate.check(item, frame=frame, context=context)
        if verdict.action == 'deny':
            steps.append(DryRunStep(raw=describe_command(item), verdict='deny', reason=verdict.reason))
            continue
        result = await executor.execute(item, frame)
        if result.error:
            rejected.append(f'{describe_command(item)}: {result.error}')
            continue
        if route == 'Background preview':
            try:
                messages = plan_background_messages(list(result.events))
            except ValueError:
                rejected.append('Unsupported background command. No other mode was attempted.')
                break
            if not messages:
                rejected.append('No supported background messages.')
                break
            events = tuple(f'{msg.kind} 0x{msg.msg:04x}' for msg in messages)
        else:
            events = tuple(ev.describe() for ev in result.events)
        simulated.extend(events)
        steps.append(
            DryRunStep(
                raw=describe_command(item),
                verdict=verdict.action,
                reason=verdict.reason,
                events=events,
            )
        )

    return DryRunEvaluation(
        steps=tuple(steps),
        rejected=tuple(rejected),
        posted_events=tuple(simulated) if route == 'Background preview' else tuple(ev.describe() for ev in backend.posted),
        route=route,
    )


def evaluate_dry_run_commands(
    commands_text: str,
    *,
    frame_width: int = 1280,
    frame_height: int = 720,
    context: str = '',
    platform: str = 'windows',
    route: str = 'Dry-run',
) -> DryRunEvaluation:
    """Validate and dry-run UI command lines using Freefall's adapted SafetyGate and DryRunBackend."""
    return asyncio.run(
        _evaluate_dry_run_async(
            commands_text,
            frame_width=frame_width,
            frame_height=frame_height,
            context=context,
            platform=platform,
            route=route,
        )
    )


