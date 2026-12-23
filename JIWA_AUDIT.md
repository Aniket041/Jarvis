# Jiwa review for JARVIS

19 December 2026 · [AryaBandhu/jiwa 0.6.0, revision 7f135fa](https://github.com/AryaBandhu/jiwa/tree/7f135faa02738ddbb3ac9608fcc5d3e376085f20)

**Use Jiwa for Windows interaction patterns and language tests.** Keep the JARVIS application and the [Freefall planner review](FREEFALL_AUDIT.md). Jiwa is a separate Electron application. Its [MIT license](https://github.com/AryaBandhu/jiwa/blob/7f135faa02738ddbb3ac9608fcc5d3e376085f20/LICENSE) credits Jiwa and Opensky. Preserve both notices and the license if adapting substantial code. This review imports no upstream implementation.

## Implementation update, 19 December 2026

The baseline observations below predate the first implementation. Confirmed plans now check foreground identity after app launches. Named UIA previews compare opaque runtime identities. The eight sampled Hindi and Marathi commands now pass the parser and mixed-language sequences support aur phir. The numbered HUD passed a synthetic Windows check. Chrome numbering and synthetic speech selection passed. Live spoken plans and microphone selection remain pending.

## Priorities

| Priority | Useful source in Jiwa | JARVIS change and proof needed |
|---|---|---|
| 1 · Launch verification | [open-check.js](https://github.com/AryaBandhu/jiwa/blob/7f135faa02738ddbb3ac9608fcc5d3e376085f20/app/open-check.js#L59) polls known foreground identities, skips the assistant and prior app, and supports cancellation. | [plans.py](jarvis/plans.py) accepts a launch-request message as step success. Keep that message truthful, but require independently observed app identity before any dependent GUI step. For Background, verify the intended process and window without requiring focus. Test slow startup, an already open instance, wrong app, cancellation and unknown identity. Never relaunch just because the evidence is missing. |
| 2 · Stable control selection | [Windows UI Automation](https://github.com/AryaBandhu/jiwa/blob/7f135faa02738ddbb3ac9608fcc5d3e376085f20/app/controls/windows.js#L64) derives opaque identities from runtime IDs. [Numbers](https://github.com/AryaBandhu/jiwa/blob/7f135faa02738ddbb3ac9608fcc5d3e376085f20/app/controls/numbers.js#L122) displays up to 48 targets, expires a selection after 20 seconds and consumes it before approval. | Extend [the UIA reader](jarvis/freefall/uia_win.py) with private, observation-scoped identities. In the HUD, offer “Show numbers” and “Preview 3” in Dry-run only. Bind to window, process, control and display. Refuse replacement controls even if their names and coordinates match. Keep password fields excluded. |
| 3 · Workflow checks | [workflows.js](https://github.com/AryaBandhu/jiwa/blob/7f135faa02738ddbb3ac9608fcc5d3e376085f20/app/workflows.js#L120) distinguishes waiting from an immediate expectation, checks for cancellation and verifies the same window. | Between Freefall-style planner turns, wait for a unique expected control with a deadline. Require a verified transition before changing windows. Keep JARVIS's stricter reapproval after movement. Test late UI, duplicate labels, user takeover during a wait and no visible effect. See [upstream test cases](https://github.com/AryaBandhu/jiwa/blob/7f135faa02738ddbb3ac9608fcc5d3e376085f20/test/workflows.test.js). |
| 4 · Mixed language | [Command splitting](https://github.com/AryaBandhu/jiwa/blob/7f135faa02738ddbb3ac9608fcc5d3e376085f20/app/jiwa-commands.js#L132) protects dictated text and recognizes Hinglish sequence words. [Language data](https://github.com/AryaBandhu/jiwa/blob/7f135faa02738ddbb3ac9608fcc5d3e376085f20/app/phrases.json) includes Hindi and Marathi. | Add the three missing variants below and exercise “aur phir” between independently valid requests. Preserve literal dictation containing “and” or “aur”. Keep Marathi distinct from Hindi transliteration. |

## Local evidence

The cached snapshot at `.cache/jiwa-review` contained 296 tracked paths. This was a targeted source and test review. No Jiwa process, installer, dependency or upstream test was run. The 93 existing JARVIS tests in actions, multilingual, plans, screen and adapted Freefall suites passed.

- A direct check of `step_succeeded` for an open-app step returned true on the text “Launch requested for notepad.” alone. It did not launch an app.
- Passing each Hindi and Marathi calculator/browser shortcut from Jiwa's JSON to [app_command](jarvis/multilingual.py) matched 3 of 6 Hindi forms and 2 of 2 Marathi forms. The misses were **कैलकुलेटर खोलें**, **ब्राउज़र खोलें** and **ब्राउजर खोलो**. These are exact parser checks, not a speech accuracy benchmark.
- The [local vision implementation](https://github.com/AryaBandhu/jiwa/blob/7f135faa02738ddbb3ac9608fcc5d3e376085f20/app/local-vision.js) and its [tests](https://github.com/AryaBandhu/jiwa/blob/7f135faa02738ddbb3ac9608fcc5d3e376085f20/test/local-vision.test.js) offer cases for incomplete model output, malformed frames and timeouts. Keep JARVIS screen processing local and reject incomplete plans.

## Boundaries

Jiwa's [README](https://github.com/AryaBandhu/jiwa/blob/7f135faa02738ddbb3ac9608fcc5d3e376085f20/README.md#L92-L98) describes optional analytics, provider-dependent data sharing and automatic actions in hands-free mode. Exclude those policies. Keep explicit confirmation, local-only screen processing, Stop and user takeover. The [input guard](https://github.com/AryaBandhu/jiwa/blob/7f135faa02738ddbb3ac9608fcc5d3e376085f20/app/input-guard.js) has useful key-release tests to add before live mode. No source evidence establishes that Jiwa fixes the separate VirtualBox Calc preparation issue, provides full Marathi conversation, or satisfies the 11C recovery checks.
