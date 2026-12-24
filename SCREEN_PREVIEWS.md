# Windows preview checks

## Guest execution boundary, 23 December

The separate guest-only Notepad selection test checks the foreground window, process image, child identity, input time, display geometry, temporary text and selection offsets. Each message has a 250 ms bound. A timeout or mismatch stops the trial without retries. Only EM_SETSEL changes the selection. The test sends no global input and saves no file. A disposable EDIT and RICHEDIT50W test ran 1,800 trials across three sizes with ignored-message and movement cases. GDI and USER handle counts stayed at 13 and 8. No live guest acceptance is claimed.

Run `python scripts/check_guest_selection.py --cycles 100` on Windows to repeat. Run `python scripts/check_guest_handoff.py --deadlines` for real timing on fake guest reports. The 23 December checks took 0.55 seconds normally, 90.13 seconds for an absent launcher, 120.69 seconds for interruption and 145.76 seconds for a late successful report. No app launches or credentials are needed for these two checks.

Tested on Windows build 26300 with Python 3.13.15 on 18 December 2026. These checks use local disposable content. No clicks, keystrokes or wheel events are sent to applications. Buttons in the HUD control the test itself.

| Window | Verified | Limits |
| --- | --- | --- |
| JARVIS HUD and synthetic source | Button, named Notes field, scroll up and down, request edit, Stop and local voice loopback | Uses Tk geometry for the built-in fixture |
| Numbered HUD on synthetic source, 19 December | Three badges, single-use selection, confirmed dry run, unchanged READY source and expiry passed via scripts/check_screen_hud.py --numbers | Windows Application Control blocked _winrt. Ran with controls only. See updated checks below. |
| Numbered Chrome HUD, 19 December | scripts/check_screen_chrome.py selected Test status in a disposable profile and rejected movement in a separate simulation. Crowded badges were excluded. | No actual browser input. |
| Synthetic speech, 19 December | scripts/check_screen_hud.py --voice-numbers selected Show completed state from synthetic speech and left READY unchanged. | Microphone acceptance separate. |
| Windows HUD OCR fallback, 19 December | Tesseract 5.4.0 read READY, LOADING, COMPLETED and ERROR with Windows OCR blocked | English synthetic window only. The combined preview cancelled on detected input. |
| Chrome 159.0.8154.59 | Button, named field, scroll down, moved button rejection after resize, hidden and closed window rejection | Temporary profile and local page only |
| Win32 menu and dialog | check_window_controls.py passed Menu View, Dialog Cancel, Ctrl+F and Shift+Tab at 96 and 120 DPI. Protected the underlying window. | English labels. One stale control stopped a 96 DPI attempt. Fresh run passed. |
| HUD simulation modes | check_screen_hud.py --routes verified in-memory background messages, refusal of a modifier, drive event preview, mode switch cancellation and Stop. | Live input disabled. |
| Win32 multiline editor at 96 and 120 DPI | Draft field, button and scroll previews, rejection after moving the window | Native EDIT fixture. Rechecked with private UIA control tokens on 19 December. |
| VirtualBox guest Notepad, 19 December 2026 | Unique draft verified, typing and scrolling previews passed, file unchanged and guest reset | Manual guest launcher. App version unrecorded. No live input. |
| Win32 grid at 96 and 120 DPI | Target B2 among nine labeled fields, button and scroll previews, rejection after moving the window | Individual EDIT controls. This fixture does not exercise spreadsheet formats or formulas. |
| Read-only WPF grid, 120 DPI | scripts/check_grid_uia.py verified grid identity, B2 value 42 and simulated selection at 100%, 125% and 150% layout scales. Movement and value 43 rejected. | One OS display scale. LibreOffice UIA support still needs a guest run. |
| LibreOffice Calc 26.8.3 in guest | 19 December 2026 guest run passed DVD extraction, unique workbook identification, scroll simulation, byte comparison and isolated reset | Window-level only. No cell selection or formula verification. |

Run from the project root on Windows. Close each check before running another. The HUD test uses the local model and in-memory audio. Keep the pointer still during its automatic confirmations.

```powershell
.\.venv\Scripts\python.exe scripts\check_screen_documents.py
.\.venv\Scripts\python.exe scripts\check_screen_chrome.py
.\.venv\Scripts\python.exe scripts\check_screen_hud.py
.\.venv\Scripts\python.exe scripts\check_screen_hud.py --takeover
```

The manual takeover check passed on 18 December 2026. The confirmed preview was cancelled and the source stayed READY. To repeat it, click **Preview steps (no actions)** and **Confirm simulation**, then move the mouse. The test holds preview completion so the HUD can detect new input. Success closes the test window and prints the result. The first click has a four-minute window. Confirmation expires after 30 seconds.

Automated tests vary reported DPI from 96 to 120, 144 and 192. On a single Windows display set to 125%, the native editor and grid tests passed in DPI-unaware mode (96 DPI) and per-monitor v2 mode (120 DPI). The test changes the fixture thread context only. A live switch of system settings and moving between physical displays remain untested. A changed input timestamp cannot distinguish physical and software-generated events. Live input remains disabled in this HUD. Applications outside the existing capture picker cannot be targeted through the HUD.

## 24 December 2026 - Preview boundaries

Say "Preview plan, scroll down then scroll up" to draft a sequence, edit it and use Preview steps. Each simulation requires confirmation. Skipped captures invalidate pending plans even if the view later looks identical. The latest frame replaces older pending frames. Title-bar menu descendants are excluded from UIA proposals. A page-forward request requires a unique Next page button. Forwarding messages remains excluded.

## 24 December - Calc B2 diagnostics

The original guest check reached the correct Calc workbook and simulated scrolling. Cell identity remained unverified after the generic provider failure. The bounded UI Automation query now distinguishes timeout (30 seconds), missing grid, ambiguous grid, scan limit, missing value or item patterns, changed identity and malformed responses. No raw cell text is exported. The Windows WPF test rejects zero or two grids, a value other than 42 and stale geometry. It is a fixture, not live Calc evidence.

## Calc legacy accessibility check, 24 December

The second live run reported no UI Automation grid and reset safely. For that result only, the guest Calc probe can use a read-only MSAA and IAccessible2 table query scoped to the test window. The interface must return the same visible cell at row 1, column 1 (zero-based), named B2, with value 42. A timeout, provider ambiguity or mismatch blocks the preview. The host HUD remains simulation-only. See the [LibreOffice Windows bridge](https://docs.libreoffice.org/winaccessibility.html), [table interface](https://github.com/LinuxA11y/IAccessible2/blob/master/api/AccessibleTable2.idl) and [text interface](https://github.com/LinuxA11y/IAccessible2/blob/master/api/AccessibleText.idl).
