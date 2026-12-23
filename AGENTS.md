# JARVIS project instructions

## Required session startup

1. Read `README.md` first.
2. Read `PROGRESS.md` second, especially the current handoff and latest daily entry.
3. Read `TODO.md`; consult `ROADMAP.md` for milestone completion criteria.
4. Inspect the current files and relevant runtime state before resuming the recorded next action.

Continue unfinished work from the last handoff unless the user redirects the task. Do not assume prior chat context will be available. Do not mark tasks complete without evidence.

## Progress maintenance and EOD

- Keep `TODO.md` aligned with actual work.
- At EOD, or before ending a work session, append a dated entry to `PROGRESS.md` and refresh its current handoff.
- Include completed work, decisions, validation results, unfinished work, blockers, and the exact next action.
- Record partial implementation and relevant files so another session can resume safely.
- Update `ROADMAP.md` when milestone completion criteria are met.
- Update `README.md` when setup, launch commands, scope, or the project workflow changes.
- Use Asia/Kolkata dates for daily records.
- Never put credentials or secrets in project documentation.

Documentation updates happen during active work sessions; do not imply background scheduling or automatic EOD updates exist.

## Usage limits and safe stopping

- User preference: when a visible usage warning or remaining budget indicates the limit is approaching, stop work for the day before exhausting it. Reserve enough capacity to save the handoff; do not begin another substantial task.
- Finish only a small in-flight step if there is enough capacity; otherwise save partial work and explicitly record what is unverified. Do not claim incomplete tasks are finished.
- Before stopping, save project edits, update TODO.md and the current handoff and dated history in PROGRESS.md, and refresh README.md and ROADMAP.md wherever affected. Record changed files, checks/results, unfinished work, blockers, and the exact resume action. Tell the user that work has stopped for the day due to approaching usage limits.
- Checkpoint progress after meaningful steps during normal work as well, so an unexpected cutoff leaves a useful handoff.
- Usage information may not be exposed. Never invent a remaining quota or promise to predict every cutoff. Use available warnings/budget information when present.
