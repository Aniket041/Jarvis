# Wake detector notices

This project uses [openWakeWord by David Scripka and contributors](https://github.com/dscripka/openWakeWord), pinned to commit 368c03716d1e92591906a84949bc477f3a834455. Upstream code is Apache-2.0; upstream describes included pretrained models as CC BY-NC-SA 4.0. This personal prototype uses the unmodified Hey Jarvis model and embedding/melspectrogram assets from release v0.5.1. Preserve upstream attribution and review the model terms before redistribution or commercial use.

Assets are downloaded locally by scripts/prepare_wakeword.py, not committed here. Its hashes were recorded from official HTTPS downloads on 2026-11-16, not from separately published signed checksums. The supported acoustic phrase is Hey Jarvis. Detection is probabilistic and does not authenticate the speaker.

## Local comparison model

Qwen3 4B Instruct (2507), Ollama tag `qwen3:4b-instruct-2507-q4_K_M`, is installed locally for Milestone 6 evaluation. The [official Ollama package](https://ollama.com/library/qwen3:4b-instruct-2507-q4_K_M) lists Apache License 2.0 and a roughly 2.5 GB Q4_K_M artifact. Weights are stored by Ollama, not committed in this project. Installation does not imply it has been selected as the default.

## Optional plain Jarvis model (installed2026-11-18)

Candidate: https://openwakeword.com/library/422, Jarvis model trained2026-03-13, published filename Jarvis_20260313_215039.onnx. The publisher requires sign-in for download and states personal/non-commercial use by default. This is a separate community source, not the pinned dscripka release above. User supplied Jarvis_20260313_215039.onnx (415224 bytes); copied to jarvis.onnx. Recorded SHA256: c2734f180d81832d8f217184706b64ce469a243f11bb5f49df94fa82ab9db3d4. This identifies the local artifact, not an independently published authenticity checksum. Record the downloaded artifact hash and exact terms before redistribution; local loader expects jarvis.onnx.

## Dependency inventory - 2026-11-19

Read-only inventory:50 installed Python distributions including pip,49 excluding pip. Installed does not mean all are active runtime requirements; counts exclude OS components, model weights and non-Python binaries.

requirements.in declares10 direct packages: ollama, faster-whisper, sounddevice, numpy, pyttsx3, pywin32, three PyWinRT namespaces for local OCR, and openwakeword. Current jarvis code directly imports10 external distributions: ollama, httpx, faster-whisper, sounddevice, numpy, pywin32, openwakeword and the three PyWinRT OCR namespaces. httpx is directly used but presently supplied transitively rather than declared in requirements.in. pyttsx3 remains installed/declared but speech now uses Windows SAPI through pywin32; no active pyttsx3 import found in jarvis.

Additional technology layers include Qwen3 model weights, Ollama local service, Whisper weights/CTranslate2, wake classifiers/embedding models/ONNX Runtime, PortAudio audio capture, Windows SAPI/System.Speech/COM, Windows Media OCR and window APIs, Python/Tkinter/Tcl-Tk, SQLite and the GPU driver/runtime stack. These overlap with Python packages and should not be added into a single library count.

Custom project work already includes UI/orb, action routing, app discovery policy, confirmation/plan state, calculator, bounded filename search, preference handling and conversation flow. Replacing client wrappers is feasible while retaining underlying services; training a custom wake classifier is a separate data/evaluation project. Building competitive speech/LLM models or numerical/inference/database engines from scratch is a much larger effort. Fine-tuning or wrapping an existing model does not remove the upstream dependency. No ownership percentage inferred.
Offline multilingual preview uses the pinned Systran/faster-whisper-base model and the local eSpeak NG 1.52.0 Windows distribution (https://github.com/espeak-ng/espeak-ng/releases/tag/1.52.0). Runtime assets are in ignored .cache folders.

## Local Windows OCR (2026-12-16)

The screen demo uses the Windows `Windows.Media.Ocr` API through PyWinRT projections for `Windows.Media.Ocr`, `Windows.Graphics.Imaging` and `Windows.Storage.Streams`. The Python projections are MIT-licensed and pinned in requirements.txt; OCR runs on-device with languages available to the signed-in Windows user. No frame or recognized text is sent to a provider or saved by JARVIS. No OCR language pack is downloaded or installed by this project.

## Freefall adapted modules (frame gate, safety gate, Windows input & modes)

On 2026-12-19 the Windows text denial rules in jarvis/freefall/safety_gate.py were updated from [Freefall 67d3757](https://github.com/walidboulanouar/freefall/blob/67d375713405aab12cea4bc5eadab121d822af71/src/freefall/safety/gate.py) under the same MIT license.

The sampled luminance change detection in `jarvis/screen_demo.py` is adapted from Freefall's `app/Sources/FreefallClient/FrameGate.swift` and `src/freefall/capture/gate.py`, pinned to commit [9f629e494186bab87a19731037c3d03981a15d91](https://github.com/walidboulanouar/freefall/tree/9f629e494186bab87a19731037c3d03981a15d91).

On 2026-12-17, the local-only Windows GUI safety, command-grammar, dry-run executor, acting-lock, kill-switch, element-table, Windows UI Automation, background window-messaging, stream-guard, prompt, and Windows SendInput/low-level input-hook primitives under `jarvis/freefall/` (and integrated into `jarvis/screen_guide.py` and `jarvis/screen_demo.py`) were adapted from Freefall commit [8fc22dd0255aebf05d1aa777dd2920ebdcdd472a](https://github.com/walidboulanouar/freefall/tree/8fc22dd0255aebf05d1aa777dd2920ebdcdd472a) (`_win32.py`, `types.py`, `clock.py`, `platforms.py`, `capture/displays_win.py`, `act/keys.py`, `act/mapping.py`, `act/events.py`, `act/quartz.py` `DryRunBackend`, `act/windows.py`, `act/backend.py`, `act/interrupt_win.py`, `act/interrupt.py`, `act/executor.py`, `tlds.py`, `open_links.py`, `draw.py`, `commands.py`, `elements.py`, `brain/stream_guard.py`, `brain/prompt.py`, `decide/base.py`, `decide/local.py`, `safety/killswitch.py`, `safety/acting.py`, `safety/terminal.py`, `safety/gate.py`, `clients/windows/src/uia.rs`, `clients/windows/src/win/ax.rs`, and `clients/windows/src/background.rs`). Upstream repository: https://github.com/walidboulanouar/freefall.

MIT License

Copyright (c) 2026 Freefall contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## Optional speech diagnostic

[Whisper large-v3-turbo CTranslate2 model](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo/tree/0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf) is used for local preview comparisons only. scripts/prepare_voice.py pins the revision and verifies the model and four accompanying files. No bundled weights.
