# Milestone 5 verification

## Current acceptance summary - COMPLETE 2026-11-17

Milestone 5 is complete for the tested Windows setup and room conditions. Completion combines user-reported live checks with automated/runtime evidence; it does not guarantee zero false activations in every environment.

| Acceptance check | Evidence |
| --- | --- |
| Wake, spoken acknowledgment, continuous conversation | User confirmed both apps and audible replies, including a timed 15-second follow-up without a new wake phrase. |
| Noise and repeated wake/playback | User confirmed two minutes of usual background noise without unintended activation, then three wake/README/end-conversation cycles with audible acknowledgments/results and no self-trigger. |
| Pause, Stop, microphone recovery | User confirmed Pause/resume, close/reopen and microphone disconnect/reconnect all passed. |
| Fresh sign-in | User confirmed exactly one window started listening automatically after a fresh Windows sign-in. Actual-user Run registration also verified enabled. Unlock/resume remains distinct from sign-in. |
| Automated regressions | 99 tests pass, covering standby gating, 15-second simulated follow-up, cancellation, closed microphone during speech, overflow and failures. |
| Current speech pipeline | All 8 synthetic cases pass with Whisper. Recognition: 0.679-0.816 seconds per command; excludes capture, model response and playback. |
| Environment | All 13 checks pass in the actual Windows user context, including Tcl, devices, SAPI, wake detector, Whisper and local AI inference. |
| Standby resource sample | scripts/check_standby.py: real microphone for 30.17 seconds, 371 frames, zero wake activations; CPU 9.17% of one core; working set 345.8-351.2 MiB. Speech model loaded; excludes UI, launcher and Ollama. |

Reports: `.cache/voice-pipeline/results.json` and `.cache/standby-resources.json`. The standalone standby check never transcribes, speaks or executes commands and saves no audio. The visible-window resource probe found no accessible window, so the separate pipeline measurement is not presented as full desktop resource usage. Sandbox Tcl/SAPI restrictions were resolved by verifying in the actual user context, without changing installation or security settings.

Remaining product limits: probabilistic wake detection, no speaker authentication, English recognition, no interruption while speaking, and no commands recorded during playback. This finite noise sample is not a long-duration reliability guarantee. Model reasoning and broader task execution remain Milestone 6 onward. Browser live acceptance is separate from this milestone.

The entries below are historical test records; their counts, backends and pending labels reflect their dates and are superseded by this summary when different.


Updated 2026-11-16. User confirmed live Hey Jarvis activation, Notepad opening, and an audible reply with the Windows fallback. Remaining live checks below are not yet complete.

## Verified

- 69 automated tests pass across chat, voice, actions, search, preferences, desktop routing, hands-free control logic, and startup management.
- Dependency check reports no broken requirements; openWakeWord and its dependencies were added and requirements.txt refreshed.
- Hands-free controls open and close in a hidden-window smoke check without starting the listener. Tk required execution outside the restricted sandbox, as for the existing desktop.
- Actual Windows file lock rejects a second hands-free instance and releases on exit.
- Startup enabled on 2026-11-16 at user request. Registry unit tests use mocks; actual next sign-in launch remains unverified.
- Simulated audio verifies silence does not grow the buffer, phrases end after silence, continuous sound is bounded and processing resumes, and overflow/cancellation closes the stream.
- Mocked wake gating verifies standby cannot transcribe, dispatch, or speak; command timeout returns to standby, duplicate requests are suppressed, pause during recognition prevents dispatch, and speech failure pauses listening.
- Existing user checks confirm Notepad, Calculator, typed filename search, desktop conversation, preference persistence/use, and UI responsiveness.

## Legacy synthetic-speech results (before dedicated wake detection)

`scripts/check_handsfree.py` writes SAPI output to WAV files (no speaker playback), resamples into the existing 16 kHz array path, runs the real segmenter and Whisper model, and mocks app/search actions. All eight final samples passed:

- Jarvis, open Notepad.
- Hey Jarvis, open Calculator.
- Jarvis, find file README.
- Open Notepad. (ignored without wake prefix)
- We talked about Jarvis yesterday. (ignored)
- The calculator is on my desk. (ignored)
- Jarvis, do not open Notepad. (no action dispatched)
- Jarvis, open command prompt. (unsupported-app response, no launch)

The first run misrecognized find file README as fine file read me. A short vocabulary prompt in VoiceEngine.transcribe corrected the synthetic case. Final transcription times ranged from 0.734 to 1.578 seconds on this computer, excluding synthesis, endpointing, and any model reply. The generated files and timing report are in `.cache/handsfree-check`. SAPI required execution outside the restricted sandbox. None of these checks used a microphone, speaker playback, real app launches, or user audio. Real-room false/missed activations remain unknown.

## Live checks still required

1. **Passed 2026-11-16:** User confirmed live hands-free **find file read me** displays README.md and speaks the result; Milestone 3 is complete.
2. Launch `python -m jarvis --hands-free` using the project environment. Confirm wake listening starts automatically; --paused must start with microphone off and Start listening / Pause / Stop behave as labelled.
3. Say **Jarvis, open Notepad**, **Jarvis, open Calculator**, and **Jarvis, find file README**, using Hey Jarvis first, waiting for Awake, then saying only the command. Verify exactly one action and one reply per request.
4. Test ordinary conversation, background noise, a non-leading mention of Jarvis, unsupported apps, and a repeated command. Record false/missed activations; do not infer accuracy from the automated tests.
5. Pause during listening and recognition; check that captured-but-undispatched requests do not run. Pause during an answer: in-flight model/speech work may finish, but the microphone must remain off. Stop/close should finish cleanup.
6. Confirm JARVIS does not react to its own reply, and that no request spoken during reply playback is queued for later execution.
7. Test microphone disconnection or access loss, silence, and noisy input. A failure should pause visibly rather than retry indefinitely.
8. Test chat with Ollama unavailable and then available again. App/search actions should remain independent of Ollama.
9. Measure idle CPU/RAM, recognition delay, and false activations in the actual room. Tune the dedicated wake detector only using measured results before enabling routine sign-in listening.
10. After live validation, enable sign-in startup and verify next Windows sign-in launches one visible listening window. Verify disable removes only this project's entry. Startup enablement activates the microphone on subsequent sign-in; it is enabled at the user request.

## Current wake detector limits

Standby runs openWakeWord locally, not Whisper. Wake detection is probabilistic, not speaker authentication; other people or media saying Hey Jarvis can activate it. Plain Jarvis is unsupported. Command sensitivity does not tune the wake threshold (0.5). No microphone recordings or speaker playback were performed during this implementation. Actual noisy-room accuracy, latency, and idle resource use remain unverified. Commands must follow the visual Awake status; seamless same-sentence capture is not implemented. Startup is enabled at user request.

## Windows speech fallback (2026-11-16)

Windows Application Control blocks the CTranslate2 speech extension on this machine. VoiceEngine now falls back automatically to the installed Windows offline English recognizer for this specific error. No security settings change. The wake detector still uses openWakeWord; only command transcription changes. Windows recognition receives a WAV in memory over stdin, runs without a visible console, and does not save recordings or directly open the microphone. It returns one phrase per capture; allow up to 40 seconds before a timeout error.

Real-user synthetic checks recognized Open Notepad, Open Calculator, and What time is it. A narrow README search grammar corrects the saved Find file read me sample. Live filename accuracy and noisy-room performance remain pending. Use typed /find README when needed. 69 automated tests pass. JARVIS was restarted with automatic listening; live user confirmation remains needed. Startup stays enabled. The blocked Whisper binary itself is unchanged.

## Current pipeline evidence

`scripts/check_voice_pipeline.py` passed all eight cases using real ONNX wake detection and Windows command recognition: Hey Jarvis, Open Notepad, Open Calculator, Find file read me, What time is it, Do not open Notepad, The calculator is on my desk, and Open command prompt. Only Hey Jarvis activated the detector. App launches were mocked; README search used the real project folder. Transcription took 2.041-2.741 seconds per synthetic command, including PowerShell startup. Report: `.cache/voice-pipeline/results.json`. This does not measure real-room accuracy or end-to-end live latency.

## Current service and resource checks

All 13 environment checks pass with CPU chat inference; actual two-turn ChatSession test passes in 3.37 seconds. GPU inference timed out, so JARVIS now uses num_gpu=0 per request. The listener resource sample over ten seconds was 246.2 MB combined working set and 12.97% of one core; room activity was not controlled. Actual sign-in test remains pending.

User confirmation 2026-11-16: Both work for live README filename search display and spoken result. This supersedes earlier pending live-search notes; broader noisy-room/sign-in checks remain open.

## 2026-11-17 readiness regression checks

71 unit tests pass, including command-stream readiness ordering and no Awake indication on device-open failure. All 13 environment checks pass; Whisper loads today in the real user context, without agent security changes. Startup entry remains enabled; actual sign-in behavior awaits user confirmation. Updated listener launched; new live readiness check pending.

2026-11-17 acknowledgment: 72 tests pass, including microphone closed during Yes playback and pause preventing subsequent capture. Updated listener reopened. User confirmation of audible Yes and actual sign-in launch remains pending; latest startup diagnostic is available in data/startup-status.json.

Startup clarification 2026-11-17: user unlocked/woke an existing session. This is not a test of the Run sign-in trigger. Fresh sign-in remains unverified; no unlock/resume relaunch is configured.

## 2026-11-17 unintended-request regression

User confirms screenshot long repeated requests were not their speech. Exact source unknown. 74 tests pass after adding ten-second capture discard before recognition/dispatch, repeated-sentence rejection (both screenshot examples), and two consecutive wake-positive frames. Eight current synthetic cases pass. Live noisy-room retry still required; stricter detection may miss wakes and repeated dictation may be rejected.

2026-11-17 repeated speech repair: pyttsx3 second-call silence reproduced and user-confirmed. Direct synchronous SAPI replaces runtime playback. 75 tests pass; user heard both repaired consecutive tests (3.11/3.87 seconds). Repeated live wake/command cycles still pending.

2026-11-17 polite command routing: 77 tests pass. Can/could/would you open requests and polite filename search dispatch locally; negation, unsupported apps and extra arguments remain rejected. Screenshot showed direct app launch requests and polite phrasing failing before fix; updated live confirmation pending.

2026-11-17 conversational app parsing: 79 tests pass. Exact Open calculator for me and You open Calculator requests now route locally; negative argument/negation/quotation cases still cannot launch. Updated listener reopened; live confirmation pending.

Milestone 6 integration checkpoint (2026-11-17): full suite now 91 tests. New tool-routing unit/proposal checks do not close outstanding voice/noise/sign-in acceptance checks. Live new intent/confirmation tests remain pending.

2026-11-17 user acceptance: Milestone 6 conversational lead-in, structured app/search proposals, confirm/cancel and capability/result reporting confirmed working. This does not close the separate Milestone 5 reliability checks.
