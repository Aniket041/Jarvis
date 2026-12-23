# JARVIS screen technology selection

19 December 2026 · Windows · Milestone 11B

| Component | Choice for JARVIS | Reason |
| --- | --- | --- |
| Window capture | Windows PrintWindow and bulk BGRA conversion | Keeps capture scoped to the selected window and removes the Python pixel loop. |
| Change detection | [Freefall](FREEFALL_AUDIT.md) brightness grid with NumPy sampling | Skip stable frames and refresh every two seconds. |
| Controls | Windows UI Automation with [Jiwa](JIWA_AUDIT.md) style numbered previews | Recheck window and control identity. OCR labels alone cannot authorize input. |
| Screen text | Windows OCR when available, native English Tesseract when blocked | Works offline on this PC under the existing policy. If both fail, show controls only. |
| Repeated images | One in-memory Tesseract result per capture session | Match RGB digest, dimensions, origin and DPI. Refresh the frame timestamp and read controls again on each interpretation. |
| Planning and execution | Local Ollama, JARVIS confirmations, input cancellation and isolated VM tests | Keep screen actions in preview or simulation while validating the planner. |

## Measurements

Run `./.venv/Scripts/python.exe scripts/benchmark_screen.py` from the project root with the English Tesseract installation described in README. The script opens its own synthetic window. It measures the current implementation. Baseline numbers below came from the same script before the conversion and sampling changes.

| Window | Median capture before → after | Median stable frame check before → after |
| --- | ---: | ---: |
| 800 × 450 | 200.53 → 13.02 ms | 17.14 → 1.67 ms |
| 1280 × 720 | 554.39 → 32.25 ms | 20.44 → 1.74 ms |

Seven repetitions per size after warmup. Capture includes conversion. Polling, OCR, controls and speech are separate. These timings do not predict end-to-end response time.

Eight English fixtures covered four states in light and dark themes. Each checked the state, heading, invoice number, amount and button label. Tesseract modes 3, 6 and 11 each passed 40/40. Median times in the optimized run were 309, 270 and 277 ms respectively, including PNG encoding and process launch. Keep sparse-text mode 11 for scattered controls. The small test set and timing variation do not establish a general accuracy or speed winner.

Windows Application Control blocked the Python Windows OCR binding. Hindi and Marathi OCR, real Chrome layouts, Rust capture, Electron capture, WASM OCR and local vision were outside this benchmark. The upstream projects were reviewed as source only. Compare alternatives on the same fixtures and real approved windows before switching.
