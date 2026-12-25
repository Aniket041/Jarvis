# JARVIS

A personal assistant for this Windows computer, inspired by the fictional JARVIS. We will build it incrementally, starting with typed conversations, then voice and selected computer actions.

## Chrome search

Say or type **Open Chrome and search YouTube** to search Google for YouTube.
For videos, try **Open Chrome and search YouTube for Python tutorials**.
Review the provider and topic, then choose **Confirm action** or **Cancel**.
Confirmation sends the query online through installed Chrome. JARVIS uses a
search URL and does not read the results or take over your keyboard or mouse.

### Natural Language Understanding & Action Planning (11D)

JARVIS includes a local-first NLU and structured planning pipeline (`jarvis/nlu/`)
supporting English, Hindi/Hinglish, and Marathi phrasing, spelling tolerance,
configurable aliases (`jarvis/nlu/aliases.json`), short-lived task context,
and multi-step `ActionPlan` previews (`Open crome and search YouTube`). See
[NLU Architecture](NLU_ARCHITECTURE.md) and [NLU Evaluation](NLU_EVALUATION.md).

## Windows desktop

Double-click **JARVIS** on the Desktop or select it from the Start menu.
These shortcuts run `.\.venv\Scripts\pythonw.exe -m jarvis --desktop` from
the project folder. Keep the checkout and virtual environment in place.
Chat uses local Ollama. A new desktop session opens with the microphone off.
Opening the shortcut again reveals the current overlay and preserves its listening state.

- Drag the header or orb to move it. Minus collapses to the orb. Click the orb to expand.
- The microphone starts a voice turn. **Wake words** enables standby. A green dot on the orb means voice is on. Typing from standby turns off voice. Typed and spoken requests have separate confirmation histories.
- The capsule displays microphone levels during capture. Click it to expand. Its X stops listening. The panel X quits the overlay.
- **Sample report** previews three local steps. Review before confirming. Pause takes effect between steps and Stop cannot undo completed work.
- The separate packaged EXE still contains the classic interface. Use the shortcuts for the overlay.

To rebuild the local Windows desktop bundle, run
`.\.venv\Scripts\python.exe scripts\build_desktop.py` from the project root.
Build dependencies go in `.cache/desktop-build/tools`. The output is
`.cache/desktop-build/dist/JARVIS`. Keep the executable and its `_internal`
folder together. The bundle uses this PC's existing project data and workspace.
Windows Application Control blocked the unsigned executable on this machine.
The installed shortcuts use the working source entry point. The packaged
build still needs trusted signing or administrator review and a successful
`JARVIS.exe --self-test` before switching launchers.

## Active plan, 25 December 2026

For a local preview in text or desktop chat, use this example.

`/db suggest students.room rooms.id campus A student may have no room. Many students can share a room. The room must exist before the student is inserted.`

Use synthetic examples without private information. The description goes
to local Qwen3 4B. Review the proposed /db design command before using it.
A missing or conflicting deadline can prevent a suggestion. Use /db design
directly when the model is unavailable. See the [10B timing results](benchmarks/m10b/TIMING.md).

In typed or desktop chat, try `/db check orders.customer_id customers.id tenant_id index`.
Supply the child column, parent column, shared tenant column and proposed link
(`bare`, `index` or `scoped`). The default is a bare link with `tenant_id`.
JARVIS builds synthetic SQLite tables in memory and tests a composite key
if the original design accepts a cross-tenant link. This checks a template
using integer IDs. It never opens a project database or executes pasted SQL.
See [verification results](benchmarks/m10b/GUARDED.md) for the separate migration experiments.

Use `/db design trips.region,driver drivers.region,id fleet optional many deferred`
to preview a tested SQLite template in text or desktop chat. List one to three
matching integer columns on each side, then the shared tenant column.
Choose `required` or `optional` for the whole link, `many` or `unique` for
whether children can share a parent, and `immediate` or `deferred` for checks
at insertion or transaction commit. The example allows an unassigned driver
and requires any assigned driver to exist in the same fleet by commit.
This creates only in-memory test tables. Self references, partially filled
keys and cascading actions are outside the template. See the
[relationship trials](benchmarks/m10b/RELATIONSHIPS.md).

### Persistent projects (12A)

In desktop chat, click **Projects** for commands, or type `/project` in text chat. Try these requests in order.

    Create a project called Inventory Management System
    Add project requirement Track incoming stock
    Add project task Design database
    Save project note Start with SQLite

After reopening JARVIS, say "Continue our inventory project" or type `/project resume` to restore the last selection. Use the full name if a short name matches multiple projects. Each open session keeps its own selection. A fresh session can read the last summary with `/project status` and must select a project before editing.

Use `/project list`, `/project tasks`, `/project requirements` and `/project history` with optional page numbers. Use `/project done ID` or `/project reopen ID` with the displayed numeric ID. `/project folder` displays the local folder. Switching projects clears the conversation context and pending chat proposals. Resetting chat preserves project records.

Project folders and the SQLite database live under ignored `data/workspace/`. Records are local plaintext, including history. Keep secrets out of them. Tasks are checklists. Resuming never starts programs or executes saved instructions. Chat transcripts and permissions are not restored. No model or network call is required by project commands.

### Workspace memory, permissions and background jobs (12B-12E)

Select a project first. Type these commands in desktop or text chat. Project records are local plaintext. Use only information appropriate to store under this Windows account.

- **Memory**. Use `/project memory decision Use SQLite`, `/project memory fix TEXT`, `/project memory save TEXT` or `/project memory last` for the latest eligible conversation turn. Use `/project memory list`, `find WORDS`, `edit ID TEXT` or `delete ID` after the same `/project memory` prefix. Deletion removes that record from search and storage. Separate notes, history and exported files remain.
- **Recall**. Type `/project allow recall 30` for 30 minutes of automatic retrieval. Local chat can receive up to three full-text matches and two matching notes or requirements from the latest 100, limited to 400 characters each. Retrieved turns cannot call tools and stay out of chat history. Type `/project deny recall` to stop. No automatic transcript archive.
- **Permissions**. Use `/project permissions` and `/project audit`. Per-project grants persist until expiry (1-1440 minutes) or revocation. Recall and jobs default off. Existing checklist and note edits default on. Use `/project deny edit` to lock edits and `/project allow edit 30` to reopen them temporarily. Memory deletion remains available. These controls do not grant OS access or replace code, VM or shutdown approvals.
- **Jobs**. Type `/project job plan brief` for a checklist snapshot (100 tasks and 64 KiB maximum), or replace `brief` with `region` or `item` for the sample sales workflow. Review the proposed job. Type `/project allow jobs 15`, then `/project job approve ID` using its number. Use `/project job list` or `/project job status ID`. Outputs live in `job-ID` under `/project folder`. Use `/project job pause ID`, `resume ID` or `cancel ID` at step boundaries. Existing files are preserved. Revoking jobs pauses active work.
- **Recovery**. Workers run only while JARVIS is open. A job has a two-minute execution window per approval. After interruption, select the project and pause any unfinished running job or wait for expiry. Resume explicitly to reauthorize. A resumed job verifies checkpoints and refuses conflicting output.
- **Resources**. `/project resources` shows the local routes and free memory and storage. Jobs wait below 512 MiB available RAM or 64 MiB free disk. The VM retains its separate checks. Chat and code keep the existing model by default. Text and desktop sessions accept an optional `--coding-model` for an installed local Qwen2.5 Coder 3B or 7B tag. A separate route requires 3072 or 6144 MiB available respectively and requests unloading after use. These are admission estimates. There is no automatic model download or paid fallback.

### Coding development checks

Run `./.venv/Scripts/python.exe scripts/check_structured_10a.py publish plugins` with local Ollama and the existing WSL container runner. Use `--model qwen3:4b-instruct-2507-q4_K_M` to compare the installed Qwen3 model. Generated modules are checked against the starter and tested in disposable offline containers. Receipts in `.cache/m10/structured-10a-*` cover retired exercises only.

### Screen plan previews

In the screen HUD, say "Preview plan, scroll down then scroll up" to fill an editable draft. Check the text, click **Preview steps** and confirm each simulation separately. No mouse or keyboard input is sent to the host. If the target changes or frames are skipped, start a fresh preview. For Hindi, Hinglish and Marathi navigation, use typed goals in the draft. Speech recognition for these commands is still experimental.

### Local sample report

Select **Sample report** in desktop chat, or say or type "Create a sample sales report by region". To change the grouping, use **By item** or "Group by item instead". Review the proposed folder. Use **One step** ("Next report step") or **Run remaining** ("Confirm report"). A proposal expires after two minutes. "Pause report", "Resume report", "Report status" and "Stop report" work between turns. The desktop Stop button also requests cancellation during a run, checked before further file publication. Already published files stay in place.

The exercise reads only the bundled six-order page. It creates sales.fods, report.md and three verification receipts under data/sample-reports/region or data/sample-reports/item. To recover after interruption, request the same group and confirm again. JARVIS rechecks existing results and refuses to overwrite changed files. It processes the files directly. No spreadsheet installation, microphone or network is needed for desktop testing.

Run `python scripts/check_sample_report.py` with the project environment. Add `--browser` for the optional Chrome rendering check. Run `python scripts/check_report_desktop.py` for a disposable desktop control test. Run `python scripts/check_report_voice.py` for an in-memory synthetic English speech test.

### Coding mode

In text or desktop chat, type /code mode to check coding status or /code mode offline to save Offline in data/code-mode. A restart always starts offline. Hybrid is unavailable in normal sessions. Switching off cancels pending trial work and discards late replies, but cannot retract a submitted request.

Chat and project edits use local Ollama. Hybrid routing is test-only with a mock and a fixed synthetic exercise. See the [provider comparison](PROVIDER_REVIEW.md) for trial restrictions. The mock uses synthetic credits with zero spending allowed by default. The full test suite includes [SQLite portfolio](benchmarks/m10b/README.md) checks. Run python -m benchmarks.m10b.playbook for offline advisory guidance using synthetic symptoms. See the [10B review](benchmarks/m10b/REVIEW.md) and [offline specialist comparison](benchmarks/m10b/COMPARISON.md) for limits and replay commands. Run python -m benchmarks.m10b.benchmark separately for the temporary SQLite load and restore drill. Add --queued for the FIFO comparison or run python -m benchmarks.m10b.migration for the index rollback drill. Run python -m benchmarks.m10b.backfill for the disposable migration crash drill. Run python -m benchmarks.paired_add with local qwen2.5-coder:7b and the prepared WSL container runtime for the [coding smoke test](PROVIDER_REVIEW.md). New and reopened code proposals warn about obvious unhashable arguments to functools caches and local reads before a first assignment. The latter check uses CPython 3.13 instructions and skips uncertain cases after a possible assignment. Warnings are advisory in project review. The optional --check-locals benchmark rejects newly detected reads before execution. Use --exclude-rejected in the expression repair benchmark to keep the retry away from edits that introduced a local read error. This option includes --check-locals. The benchmark does not apply edits to the project. See the [10A readiness review and parser checks](benchmarks/m10/READINESS.md) for offline replay commands. The SGF comparison includes a separate parser control. Run scripts/check_sgf_value.py on the retired baseline to test value decoding and cursor advancement in isolation. Add --compact for numeric escape instructions. Use scripts/check_sgf_parts.py with the same baseline for separate scanner and decoder checks. Use --explicit for bare exceptions and whitespace examples. Add --escape-pairs to --reuse-scan PATH for an iterator decoder. Use --retry-decoder PATH on its failed receipt if both newline and tab checks failed. The readiness review documents scanner reuse, bounded decoder retry and replay commands. Run scripts/check_sgf_property.py BASELINE READER to check a single property. The optional --standalone flag measures this component separately. See the readiness review for retry and replay examples. Run scripts/check_sgf_node.py BASELINE READER PROPERTY_RECEIPT with the matching --retry-order receipt when applicable to replay dependencies and test one node. Use scripts/check_sgf_tree.py with the same arguments and a node receipt to test sequences. Add --sequence PATH for branching trees. The readiness review includes a complete replay command. Use scripts/check_sgf_integrated.py with the tree replay arguments to run the original SGF suite and eight additional checks using the assistant-written adapter. Use scripts/check_sgf_adapter.py with the same arguments for a single 120-second local generation attempt. Add --adapter-replay PATH to verify a saved response without generation. Use --body-only for a separate trial that supplies the parse signature. With --retry-cursor PATH the harness reproduces the failed body and deducts its generation time from 120 seconds. Use --repair-handler PATH for a separate diagnostic trial on the saved cursor retry. Add --small-handler to use local Qwen Coder 3B with an optional --retry-handler PATH within 120 seconds. The separate --reviewed-handler control uses an assistant-written fix. See [10A qualification](benchmarks/m10/QUALIFICATION.md) for the fresh evaluation protocol. The optional --diagnose-apostrophes replay records a separate JSON correction for rejected output. The [tree navigation transfer trial](benchmarks/m10/POV_TRANSFER.md) uses --structured --signatures to provide source-derived signatures without task-specific algorithm guidance. Run --structured --navigation-only for a separate POV trial limited to two method bodies. Add --split-navigation to generate each method separately under the shared time limit and test the combined change. The replay option --assistant-control checks a separate implementation. For a root-only experiment run scripts/check_pov_root.py with the retired baseline directory. Add --check-fields to reject unsupported direct self attributes, or combine it with --replay RECEIPT to diagnose saved answers without generating code. Use --split-map for a separate two-stage trial that requires correct maps and unchanged input on all 156 trees before rebuilding. Run scripts/check_pov_path.py with the successful split-map receipt to verify the root and test path navigation within the remaining generation budget. See the [path trial](benchmarks/m10/POV_TRANSFER.md) for replay commands. Use --standalone to request reroot(root, target) and nest the validated function inside from_pov. Replay uses the mode recorded in the saved trial. Replay verifies recorded field rejections and can report a run with no executed candidates separately from test scores. The [whole-function Dominoes trial](benchmarks/m10/DOMINO_FUNCTION.md) measures full replacements and checks solvable and impossible cases separately. Use --guided-path for a separate hinted trial and --assistant-control during replay to compare an independently written fix. Add --link-feedback to the development trial to show the retry one mismatched pair from supplemental checks. This excludes the run from fresh qualification. Combine --link-feedback with --loop-retry to request only the search loop when a broken link is found. Unchanged retries are rejected before isolated execution. Add --header-only to the loop trial to hide the failed body and keep the loop header and diagnostic guidance. Without a broken link this mode skips the loop retry. Header-only retries restrict direct function calls and reject common mutating method calls on remaining. The optional --helper-hint gives that retry the exact recursive call and instructions to preserve both lists. Treat this as a guided development result. Use --trim-duplicate with --header-only to accept a final literal return None already present after the loop. Replay a previously rejected response separately with --test-trim. The [targeted expression repair experiment](benchmarks/m10/EXPRESSION_REPAIR.md) tests local edits against retired failures in isolation. See the [retired bookstore repair check](benchmarks/m10/BOOKSTORE.md) for structured repair and separate assistant verification commands. The [hybrid AI plan](HYBRID_PLAN.md) keeps a fully offline mode as a release requirement. No cloud provider, billing or data transfer has been enabled. See the [internal review register](REVIEWS.md) for scope and decisions. The current plan and handoff supersede older planning notes.

## Start of every workday or session

1. Read this `README.md` first.
2. Read `PROGRESS.md`, especially the latest handoff and next action.
3. Read `TODO.md` for the current checklist; consult `ROADMAP.md` for milestone context.
4. Check the actual project state and any recorded blockers before changing anything.
5. Resume the unfinished task from the last handoff. Adjust today's checklist if needed.

## End of day (EOD)

- Update the checkboxes in `TODO.md` to reflect verified results.
- Append a dated entry to `PROGRESS.md` with completed work, checks performed, unfinished work, blockers, and the exact next action.
- Refresh the current handoff at the top of `PROGRESS.md`.
- Update milestone status in `ROADMAP.md` when its completion criteria are met.
- Leave enough detail that the next session can continue without relying on chat history. Record partial work before stopping unexpectedly, too.

Use dates and times in Asia/Kolkata. These files are updated during work sessions; no automatic daily scheduler is configured.

### Stop before usage runs out

When an available usage warning or remaining budget indicates a limit is approaching, stop for the day at a safe point and reserve capacity to save all work and update the project documents. Record partial work, verification results, and the exact next step in `PROGRESS.md`; align `TODO.md` and update this README and `ROADMAP.md` wherever affected. Do not start another substantial task. Keep progress checkpoints after meaningful steps, too: remaining account usage is not always visible, so unexpected cutoffs cannot be guaranteed against.

## First version

- Typed conversations with a local AI model.
- Push-to-talk input and spoken replies.
- Explicitly supported actions, initially opening selected applications and searching an approved folder.
- Clear feedback when an action fails.

Later milestones add chosen preferences, a simple desktop interface, and reliability improvements. Milestone 5 now has an experimental hands-free mode and configurable Windows sign-in startup. Milestone 5 acceptance passed on 2026-11-17 for the tested setup, including live wake/follow-up, noise, playback/device recovery and fresh sign-in checks. Automatic sign-in listening is enabled at the user request. The listener operates while the computer is awake and the user is signed in, with visible status and pause/stop controls. Sensitive actions such as sending messages or deleting files require explicit confirmation. Never store passwords, API keys, or other secrets in these documents.

## Installed application control (2026-11-18)

JARVIS now discovers installed desktop and packaged Windows apps instead of restricting app control to three names. In this Windows account the scan found 107 registered entries. Clear open/close commands run locally without a model call:

- Say **Open Chrome**, **Open Visual Studio Code**, **Open Paint**, or **Open Outlook**.
- Say **Close Chrome** or **Close Paint** to request normal closure of matching visible windows.
- Say **List apps** to display available names; voice reads a short acknowledgment instead of the entire list.
- Say **Refresh apps** after an installation, or use `/apps refresh`.
- Text/desktop/voice prompts support `/apps`, `/open APP`, and `/close APP`.

Ambiguous names ask for the full app name; unknown apps are not guessed. Normal closing allows an app's save dialog and does not force-stop processes. Closing a window may leave background services running. JARVIS reports close requested, not an unverified successful exit. Elevated/inaccessible windows may not be controllable.

Discovery uses Start Menu executable shortcuts without embedded arguments, registered App Paths, and packaged app IDs. It excludes script hosts, uninstaller entries, paths/arguments supplied as commands and argument-bearing shortcuts. Portable or unregistered apps may not appear. This is installed-app launch/window closure, not permission to read app data, execute arbitrary scripts, operate trading automation, or control everything inside an application. Closing JARVIS itself by voice remains separate future work.

The catalog is cached in memory and refreshed explicitly. Local action results are recorded in bounded session history and clear older pending proposals. Model-proposed open/close actions still require confirm action/cancel.

## Current environment

Milestone 9 checkpoint (2026-11-19): WSL 3.0.5 supports explicit /code test in disposable Linux containers. Fixed pass/fail, memory, output, timeout, boundary and child-cancellation fixtures passed, as did a selected-test/apply/rollback fixture. This is a limited standard-library workflow, not Windows or full-project verification. See EXECUTION_ISOLATION.md for limits and unfinished acceptance.

Inspected on 2026-11-15:

| Component | Observed state |
| --- | --- |
| Operating system | Windows 11 Home Single Language, 64-bit |
| CPU | Intel Core i5-12450H, 8 cores / 12 logical processors |
| RAM | Approximately 11.7 GB usable |
| Graphics | NVIDIA GeForce RTX 3050 Laptop GPU and Intel UHD Graphics |
| C: free storage | Approximately 69.8 GB at inspection |
| Python | 3.13.15 |
| Node.js | 22.23.2 |
| Other tools | Git and Ollama detected |

Follow-up inspection confirmed 4 GB of NVIDIA GPU memory and Ollama 0.40.16 serving `qwen2.5:3b` locally. The local HTTP API responds even though the initial CLI inspection stalled.

## Project status and setup

**Milestone 1 is complete as of 2026-11-15.** Typed chat works. Milestone 2 is complete: the user confirmed recording stops, transcription matches, and replies are audible. Milestone 3 is complete: live spoken README search is user-confirmed on 2026-11-16; Milestone 4 is complete: saved preferences, restart persistence, live chat, and desktop responsiveness are verified. Dependencies are installed in an isolated Python 3.13 `.venv`. App commands and filename search are implemented. Notepad and Calculator opening are user-confirmed; live spoken README search and its audible result are user-confirmed.

### Launch JARVIS

Open a terminal in `C:\Git Projects\Jarvis`, make sure Ollama is running, and enter:

```powershell
.\.venv\Scripts\python.exe -m jarvis
```

Type a message at `You>` and wait for the reply. The first reply can take longer while the model loads.

| Command | Effect |
| --- | --- |
| `/help` | Show available commands |
| `/reset` | Clear conversation context and start fresh |
| `exit`, `quit`, or `/exit` | End the session |
| Ctrl+C | End the session, including while waiting for a reply |

An alternate installed model can be selected with `--model MODEL_NAME`. Missing models, connection failures, timeouts, and empty replies produce messages instead of ending the chat; retry your message after resolving the issue. If Ollama is unavailable, open the Ollama app or run `ollama serve` in a separate terminal.

Conversation context stays in this process's memory and is not written to a chat-history file by JARVIS. The app retains up to six recent complete turns within a 6,000-character history budget; older turns are dropped. Each input is limited to 2,000 characters. Character budgets approximate context use; very long or non-English text may still exceed the model's effective context. The model uses a 4,096-token context and a maximum 256-token reply. Ollama keeps the model loaded for up to 15 minutes after the last request.

Type `/open notepad` or `/open calculator` at either the text or voice prompt to launch an allowed app. Other app names and arguments are rejected. These commands run locally without asking the AI model. In voice mode, say "open Notepad" or "open Calculator"; optional "Jarvis" and "please" are supported. These requests bypass the AI and speak the action result. Other direct open requests receive supported-app guidance. Model output never executes as commands. A launch-request message does not verify that a window appeared. Filename search is available as described below.

### Hands-free mode (Milestone 5 accepted 2026-11-17)

When Windows sign-in listening is enabled, the launcher requests wake standby in the floating orb. A wake phrase opens the listening capsule. Say **Close Jarvis** to return to standby or **Quit completely** to exit. For the original hands-free controls with device and sensitivity selection, exit the overlay and run the following command.

```powershell
.\.venv\Scripts\python.exe -m jarvis --hands-free
```

Listening starts automatically. To change microphones, choose Pause, select a microphone, then Start listening. Use `--hands-free --paused` to start with the microphone off. When standby shows the available wake phrases, say **Hey Jarvis** or **Jarvis** if the optional plain wake model is enabled. Wait for the spoken acknowledgment and **Awake** before saying **open Notepad**, **open Calculator**, or **find file README**. A command attached to the wake phrase may be clipped.

The microphone must remain active to detect the wake phrase. During standby, a local openWakeWord detector processes audio without Whisper transcription or command dispatch. After detection, JARVIS captures one command, closes the microphone, transcribes and answers, then opens a fresh 20-second follow-up window without requiring another wake phrase. After 20 seconds with no captured request it returns to standby. Captures reaching ten seconds are discarded without transcription or action; use a shorter command. No raw audio is saved. False activations and missed wakes are still possible and require live-room testing.

The classic hands-free controls include a sensitivity selector and an input meter. Choose Low for noisy command capture. Processing and speech already underway may finish after mute.

The dedicated detector and its three ONNX assets are installed on this computer. For a new setup, install requirements and run:

```powershell
.\.venv\Scripts\python.exe scripts\prepare_wakeword.py
```

The script verifies release-pinned assets against hashes recorded from official HTTPS downloads. openWakeWord is pinned to commit `368c03716d1e92591906a84949bc477f3a834455` for Windows-compatible dependency metadata. See [third-party notices](THIRD_PARTY.md) and [live checks](MILESTONE5_CHECKS.md).

Startup management (enabled at user request on 2026-11-16; fresh sign-in confirmed 2026-11-17):

```powershell
.\.venv\Scripts\python.exe -m jarvis --startup status
# Enable listening at Windows sign-in:
.\.venv\Scripts\python.exe -m jarvis --startup enable
# Disable future sign-in launches:
.\.venv\Scripts\python.exe -m jarvis --startup disable
```

Enabling startup registers this project's absolute pythonw/launcher paths under the current user's Windows Run key, opens the hands-free controls at sign-in, and **activates the microphone** then. No administrator access is required. Disabling startup does not stop an existing listener; use its Stop button. `--hands-free --listen` also explicitly starts listening immediately. Use `--input-device N` with hands-free mode to select a microphone manually; the sign-in launcher uses the default device/model. A project-level lock prevents duplicate hands-free instances. Close any separate push-to-talk session before starting it.

### Quiet desktop and saved preferences

Launch the desktop in a normal PowerShell terminal:

```powershell
.\.venv\Scripts\python.exe -m jarvis --desktop
```

Use the menu for Preferences and Reset chat. Typed requests run one at a time on a worker thread. The classic desktop remains available with `--desktop --classic`.

Use these explicit commands in desktop, text mode, or at the voice mode's typed prompt:

| Command | Effect |
| --- | --- |
| `/remember name=Alex` | Save or replace your preferred name |
| `/remember language=English` | Save your preferred reply language |
| `/remember response_style=brief` | Save your preferred reply style |
| `/memory` | View saved preferences |
| `/forget name` | Remove one preference |
| `/forget all` | Remove all preferences |
| `/reset` | Clear conversation history, keeping preferences |

Only name, language, and response_style are supported, with values up to 200 characters. Preferences are stored locally in `data/preferences.sqlite3` (ignored by Git) and supplied to the local model on subsequent messages. Normal conversation and spoken requests do not save preferences automatically. Conversation transcripts remain in memory. After forgetting a preference, use `/reset` to clear references from earlier conversation; deleting preferences is not secure disk erasure. Preferences do not change the app allowlist or approved search folder. Reply language is a model preference; speech recognition still uses English.

### Filename search

The approved folder is `C:\Git Projects\Jarvis`. Type `/find README` at either prompt, or in voice mode say **find file README**. Matching is case-insensitive and uses part of a filename, including its extension. Spoken search accepts a comma after file and treats the exact spoken phrase read me as README; typed searches stay literal. Results show paths relative to the approved folder. This feature lists names only; it does not read contents, open files, or send results to the AI model.

Search includes subfolders, skips dot-prefixed files/folders (including `.venv`, `.cache`, and `.git`), `__pycache__`, symbolic links, and Windows reparse points such as junctions. Paths and wildcards are rejected. Each search is limited to 20 results, 10,000 entries, and a two-second traversal budget checked between entries; individual filesystem calls can take longer. Incomplete searches are reported. Changing the approved root requires a code/configuration change; a query cannot select another folder.

Restart JARVIS after this update before trying `/find README` or speaking **find file README**.

### Voice mode

After project code changes, type `exit` in JARVIS and restart it from `C:\Git Projects\Jarvis`; a running Python process does not reload changes automatically. If `/open notepad` produces the generic recording instructions, restart with the project environment shown below. The current startup message includes `Say 'open Notepad' or 'open Calculator' to launch an app.`

Finish downloading and verifying the local English speech model:

```powershell
.\.venv\Scripts\python.exe scripts\prepare_voice.py
```

Then launch voice mode in an interactive Windows terminal:

```powershell
.\.venv\Scripts\python.exe -m jarvis --voice
```

Press Enter to start recording, speak, and press Enter again to stop. Recording also stops automatically after 30 seconds. The microphone closes before transcription or speech playback. JARVIS displays the transcript, gets a local AI reply, and reads it aloud through Windows SAPI5. Type `/reset`, `/help`, or `exit` at the prompt; Ctrl+C quits and closes recording/speech resources. Spoken app-opening and filename-search requests are handled locally; other transcripts go to the conversation model.

This first voice version supports English. Audio stays in memory rather than a recording file. Voice mode requires an interactive Windows terminal; piped input is rejected. The default microphone must support mono 16 kHz capture. To inspect/select another input:

```powershell
.\.venv\Scripts\python.exe -m jarvis --list-audio-devices
.\.venv\Scripts\python.exe -m jarvis --voice --input-device 1
```

Replace `1` with an input index from your device list. If recording fails, check Windows microphone permissions and that the selected device is connected. Silence, capture errors, transcription failures, and unavailable speech output produce recoverable messages. If speech output fails, the text reply remains visible.

The [Systran base.en model](https://huggingface.co/Systran/faster-whisper-base.en) is loaded with faster-whisper on CPU int8. The setup script pins revision `3d3d5dee26484f91867d81cb899cfcf72b96be6c` and verifies each file against official SHA256 or Git blob hashes. It uses Windows `curl.exe` and reuses verified files. Model files live in `.cache/models/base.en` and are ignored by Git. Normal voice use requires no model-download connection once setup succeeds.

All four speech-model files are present and hash-verified. CPU int8 loading previously succeeded; current Windows policy blocks CTranslate2, so the Windows fallback is used. A native recognizer crash was resolved by updating the Microsoft Visual C++ x64 runtime from 14.36 to 14.52.37029 using Microsoft's signed installer. On another Windows machine, install the [supported Microsoft Visual C++ x64 runtime](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) if loading crashes rather than showing a Python error.

You can test speech output separately without loading the model or opening the microphone:

```powershell
.\.venv\Scripts\python.exe -m jarvis --test-speaker
```

The user confirmed hearing the speaker test. Generated audio was transcribed through the same 16 kHz array path used by microphone capture. The user subsequently confirmed live transcript accuracy, Enter-to-stop recording, and an audible reply. Failure handling is covered by automated tests with mocked hardware. Voice mode does not speak a greeting on startup; it speaks after a captured message produces a reply.

### Silent hands-free verification

Current two-stage pipeline (eight synthetic checks, no microphone or playback):

```powershell
.\.venv\Scripts\python.exe scripts\check_voice_pipeline.py
```

Report: `.cache/voice-pipeline/results.json`. Includes real wake detection, active command recognition, mocked app launches, and real bounded README search.

Legacy check:

```powershell
.\.venv\Scripts\python.exe scripts\check_handsfree.py
```

This legacy phrase-routing check does not test the new acoustic wake detector. It generates eight SAPI test utterances directly into `.cache/handsfree-check`, then runs real segmentation/transcription with app launches and search dispatch mocked. It does not open the microphone, play speech, launch apps, or contact Ollama. The results and timing report is `.cache/handsfree-check/results.json`. Run in a normal local terminal; the restricted sandbox can block SAPI file synthesis. Synthetic voice results are separate from the pending live microphone tests.

### Test the chat prototype

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

123 automated tests cover allowlisted app dispatch and launch failures, plus typed chat plus voice orchestration, bounded recording, silence/invalid input, capture errors, interruption cleanup, incomplete models, transcription errors, and speech-output failures. Voice tests use mocked hardware/model responses; they do not establish real transcription or audible playback quality. A real typed two-turn conversation and the missing-model error path were previously verified with local Ollama.

### Selected dependencies

| Component | Technology |
| --- | --- |
| Local AI | Ollama `qwen3:4b-instruct-2507-q4_K_M`, GPU accelerated; use --cpu for CPU-only chat |
| Wake detection | Local openWakeWord Hey Jarvis ONNX model |
| Speech recognition | faster-whisper CPU int8, with Windows offline English fallback when Application Control blocks it |
| Audio input/output | sounddevice and NumPy |
| Offline speech output | Direct Windows SAPI5 through pywin32, synchronous plain-text speech |
| Windows integration | pywin32 and Python standard-library functions |
| Memory storage | SQLite, included with Python |
| Initial desktop UI | Tkinter, included with this Python installation |

Direct dependencies are listed in `requirements.in`; `requirements.txt` pins the installed packages, including transitive dependencies, from the verified Windows Python 3.13 environment. No Node.js dependencies are needed for this Python desktop project.

### Setup and verification (PowerShell)

Run from `C:\Git Projects\Jarvis`:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe scripts\check_environment.py --inference
```

On subsequent runs, keep the existing environment; there is no need to recreate it. `scripts\setup.ps1` also installs the selected dependencies and runs the basic checks. Calling the environment's Python directly avoids needing to activate it or change PowerShell execution policy.

Ollama must be running locally on `http://127.0.0.1:11434`. If the selected model is missing on a new machine, install Ollama and run `ollama pull qwen3:4b-instruct-2507-q4_K_M` before the inference check.

The health check imports dependencies, checks SQLite and Tcl, inspects audio devices and Windows speech voices, and verifies Ollama model availability. `--inference` additionally requests a real local model reply. It does not record microphone audio or open application windows. Speech-recognition model weights and end-to-end voice testing are separate setup tasks for the voice milestone. Run the check in a normal local terminal: restricted agent sandboxes can prevent Tcl from initializing even when it is installed correctly.

Verified on 2026-11-15: `pip check` reported no broken requirements, and all 12 environment checks passed, including package imports, SQLite 3.50.4, Tcl 8.6.15, input/output device availability and default audio formats, two Windows speech voices, and a real local `qwen2.5:3b` response ("I am ready.") through the installed Ollama Python client. Audio device enumeration can include multiple entries for the same physical device. Subsequent voice checks are recorded above and in PROGRESS.md.

### Download recovery and local package cache

Direct downloads from the official package host repeatedly stalled. The successful installation used wheels downloaded from the Tsinghua PyPI mirror; every wheel's SHA256 matched the digest published by official PyPI before installation. `scripts/verify_wheels.py` performs this check. The verification record is in `.cache/wheels/verification.json` (local only).

The original verified wheels remain in `.cache/wheels`. This cache does not contain all new wake-detector dependencies or its pinned source archive, so it cannot reinstall the complete current requirements offline. Use the regular requirements installation command above.

The mirror was used only for this download; no global pip or network settings were changed. Keep the normal PyPI setup commands above for new environments. The local cache is ignored by Git.

Package references: [Ollama](https://pypi.org/project/ollama/), [faster-whisper](https://pypi.org/project/faster-whisper/), [sounddevice](https://pypi.org/project/sounddevice/), and [pyttsx3](https://pypi.org/project/pyttsx3/).

## Project documents

- [Roadmap](ROADMAP.md): milestones and completion criteria.
- [Milestone 5 checks](MILESTONE5_CHECKS.md): verified results, live test plan, and prototype limits.
- [Daily tasks](TODO.md): current actionable checklist.
- [Progress and handoff](PROGRESS.md): work history and where to resume.
- [Agent instructions](AGENTS.md): session workflow for coding assistants.

The initial schedule assumes 1–2 hours per working day. This is a planning assumption, not a confirmed commitment; working-day targets can change after testing.

## Windows speech fallback (2026-11-16)

Windows Application Control blocks the CTranslate2 speech extension on this machine. VoiceEngine now falls back automatically to the installed Windows offline English recognizer for this specific error. No security settings change. The wake detector still uses openWakeWord; only command transcription changes. Windows recognition receives a WAV in memory over stdin, runs without a visible console, and does not save recordings or directly open the microphone. It returns one phrase per capture; allow up to 40 seconds before a timeout error.

Real-user synthetic checks recognized Open Notepad, Open Calculator, and What time is it. A narrow README search grammar now recognizes Find file read me in synthetic tests; live filename search and noisy-room performance remain pending. Use typed /find README when needed. 69 automated tests pass. JARVIS was restarted with automatic listening; the user confirmed live wake detection, Notepad launch, and audible reply. Broader checks remain pending. Startup stays enabled. The blocked Whisper binary itself is unchanged.

Current chat reliability (2026-11-16): JARVIS requests CPU inference (`num_gpu=0`); GPU-backed health inference timed out. CPU health inference and real two-turn conversation pass. This affects only JARVIS requests, not global Ollama settings. All 13 environment checks pass.

2026-11-17 readiness update: Awake appears after the command microphone opens. The log retains a Hey Jarvis detected message; current conversation mode uses a 20-second idle timeout. Whisper loaded successfully in today's real-user health check; the earlier Windows block is not currently reproduced, and the Windows fallback remains available. No security settings were changed.

2026-11-17 acknowledgment: JARVIS says Yes? after acoustic wake detection with the microphone closed, waits briefly for playback to finish, then opens command capture. Pause during acknowledgment prevents capture. The sign-in launcher records only its latest start/exit/failure status in `data/startup-status.json` (UTC timestamp, PID, state, exception type; no conversation/audio). Windows Run registration triggers at sign-in, not unlocking or waking an existing session. Actual sign-in reliability is still under investigation.

2026-11-17 noise safeguards: wake detection requires two consecutive positive 80 ms frames. Repeated or prefix-repeated sentences of five or more words are rejected for retry; deliberately repeated dictation can also be rejected. These guards reduce specific unintended-request paths but do not guarantee correct recognition or distinguish your voice from other speakers.

2026-11-17 speech repair: runtime speech now uses direct synchronous Windows SAPI instead of the pyttsx3 event loop, which skipped the second utterance in a reproduced test. User confirmed both consecutive repaired speaker tests are audible. Live repeated wake/command cycles remain to be checked.

Spoken commands also accept Can you open Calculator?, Could you please open Notepad?, Would you open Calculator, please?, and Could you find file read me?. These route locally through the same allowlist/search boundaries. Negated requests do not launch apps.

Spoken app requests additionally accept Open calculator for me, Can you open calculator for me please?, and You open Calculator. Only bounded leading/trailing conversational words are removed; app names and arguments still pass through the same allowlist.

## Continuous conversation and next development phase

Say the wake phrase once, wait for the spoken acknowledgment and Awake, then speak. After each reply and its short playback tail, another 20-second listening window opens. Follow-up commands need no wake phrase during that window. The live check passed with a 15-second pause. Say End conversation, Go to sleep, or Stop listening to return to wake standby. Pause / mute turns microphone capture off. Unclear or ten-second overlong audio also ends the active window. No recording during recognition, processing or speech; interruption during reply playback is not supported. Model response latency is separate from this listening window.

Milestones 1-4 are complete; Milestone 5 reliability checks remain open. The next priority is intent-based tool use: connect a suitable reasoning model to validated existing tools, describe capabilities accurately, and report actual results. The current small local model plus phrase parser still misses conversational lead-ins. Source-code editing, voice Close JARVIS and PC shutdown are not implemented. Future scope and completion criteria are in [ROADMAP.md](ROADMAP.md); cloud provider/model, costs and credentials are undecided. References to GPT Astra describe the user's desired capability level, not a configured model or promised equivalence.

## Intent-based tools - Milestone 6 in progress

JARVIS now supplies its existing app/search tools to the local chat model. Direct supported requests, including One more thing. Can you open Notepad for me?, run through the existing handler. For unfamiliar phrasing, the model may propose one validated tool; JARVIS states the exact target and asks you to say **confirm action** or **cancel**. Nothing executes at proposal time. Confirmation expires after two minutes, is single-use, and is cleared by reset or another chat turn. Direct voice commands handled outside chat do not consume a pending proposal; always check the stated target before confirming.

Only Notepad/Calculator and bounded project filename search are exposed. Tool results report launch requested or actual errors, not assumed window visibility. Unsupported tools/arguments are rejected. No shell, source editing, shutdown or cloud integration was added. Capability descriptions now include actual tools; the small local model can still misstate technical details. 91 tests pass; local model proposal/cancellation verified. User confirmed conversational lead-in, unfamiliar-wording proposals, confirmation/cancellation and capability/result reporting work. Broader model evaluation remains open.

### Intent evaluation and capability checks (2026-11-17)

Run `.\.venv\Scripts\python.exe scripts\evaluate_intents.py` to evaluate ten synthetic prompts against the installed local model. Use `--model NAME` for another already installed model. The script simulates action endpoints, does not open the microphone or play audio, and writes `.cache/intent-evaluation.json`. Routing pass counts do not establish general reasoning or factual accuracy; review prose separately. See [evaluation notes](INTENT_EVALUATION.md).

Common questions such as **What can you do?** and **What is your tech stack?** now return implementation facts without model latency. **Open it** asks which supported app. Recognized negated, hypothetical and explanation forms cannot queue tools; mixed requests may need to be restated as a separate positive command. These conservative English checks are not a complete intent classifier. Other model prose may still be inaccurate. Restart a running JARVIS instance to load these changes.

### Open Microsoft Edge (2026-11-17)

Say **Open browser**, **Open Microsoft Edge**, or **Open Edge** after waking JARVIS, or type `/open browser` in text/desktop mode or at the voice prompt. Browser explicitly means Microsoft Edge, not the Windows default browser. Edge must be installed in a standard system or per-user Microsoft/Edge/Application location. Missing installations and launch failures are reported; launch requested does not prove a window appeared.

The shared app registry, model tool schema and capability descriptions now include Microsoft Edge alongside Notepad and Calculator. This launches the browser only; URLs, extra arguments, page reading and browser automation are not supported. Unfamiliar model-proposed launches still require confirm action. Restart the running JARVIS window to load this change. 99 automated tests pass; live spoken Edge launch remains to be verified.

### Milestone 5 accepted - 2026-11-17

User-confirmed checks now cover a timed 15-second follow-up, repeated audible acknowledgments/replies, usual-room background noise, no playback self-trigger, Pause/Stop and microphone reconnection, and exactly one listener after fresh sign-in. All 99 tests, eight synthetic voice cases and 13 environment checks passed. See [acceptance evidence and limits](MILESTONE5_CHECKS.md).

For a repeatable standalone standby resource sample, pause/close the normal listener and run `.\.venv\Scripts\python.exe scripts\check_standby.py`. This activates the microphone for 30 seconds, performs only wake detection, and saves numeric metrics to `.cache/standby-resources.json`; no audio, transcription, speech or actions. It excludes desktop UI and Ollama resources. Current acceptance is for this tested setup, not guaranteed recognition in every room. Further model understanding and task execution remain Milestone 6 onward.

### Selected local model - 2026-11-18

Qwen3 4B Instruct is now the default after a same-corpus comparison with Qwen2.5 3B. It gave clearer capability answers in this sample, with slower long replies. Both passed 16 routing checks; this is not proof of general reasoning accuracy. See [measurements and limits](MODEL_COMPARISON.md). Model evaluation and chats remain local.

The hands-free startup log lists supported apps and the selected model, so stale sessions are easier to recognize. Browser opening and its audible reply were confirmed after reload. The new model is loaded in a restarted listener; live conversation acceptance is pending. To manually use the old model, close the listener and run `.\.venv\Scripts\python.exe -m jarvis --hands-free --model qwen2.5:3b`. Windows sign-in uses the current code default.

2026-11-18 latency follow-up: user found Qwen3 more accurate but too slow. Ordinary generated replies now request one/two short sentences, with a 256-token output cap. General replies still take several seconds on CPU; this is not instant-response acceptance. Questions about rewriting JARVIS's own source receive a factual local reply immediately. The listener has been reloaded; 100 tests pass. See MODEL_COMPARISON.md for measured timings and remaining limits.

2026-11-18 installed-app live check: user confirmed spoken Open Paint and Close Paint work with audible replies. This verifies that sequence, not every discovered application.

### Faster chat - 2026-11-18

The current Qwen3 model now uses the NVIDIA GPU. Hands-free mode warms it in the background and displays **Chat model ready** when finished; local app commands remain available while it loads. The measured cold GPU request took about45 seconds, but subsequent model requests in the evaluation took about0.3-0.9 seconds. Speech recognition/playback are additional. The model stays loaded for15 minutes after use and occupied about3.18GB VRAM in the check. These are measurements, not guaranteed timings.

For CPU-only fallback, close the current listener and run `.\.venv\Scripts\python.exe -m jarvis --hands-free --cpu`. The flag also works for text/desktop/voice modes. No automatic fallback is implemented. The health checker now tests the same accelerated default. For reproducible synthetic timing with no tool execution: `scripts/benchmark_chat.py --gpu 0 --output .cache/cpu.json` or `--gpu 99 --output .cache/gpu.json` using the project Python. See MODEL_COMPARISON.md.

### Milestone 6 accepted - 2026-11-18

User confirmed the GPU-accelerated conversation and follow-up are accurate and fast enough. Together with installed-app open/close and confirmed tool checks, Milestone6 is complete for tested scope. Last results:114 tests and16 intent routing checks pass. Milestone7 will add deterministic calculations and explicit task context/multi-step execution. Existing latency, discovery and model-accuracy limitations still apply.

### Deterministic arithmetic - Milestone 7 first step (2026-11-18)

Say or type **What is four plus four?**, **Calculate 0.1 + 0.2**, **Calculate (12 + 8) / 4**, or **Calculate 15 percent of 200**. Supported operations are addition, subtraction, multiplication, division, parentheses, signed decimals and simple percent-of expressions. Basic number words zero through twenty are recognized locally; other wording may require digits or a model-generated tool request. Opening the Calculator application is separate from this tool.

Clear arithmetic executes locally. Unfamiliar wording can use the model's structured calculate tool; this read-only operation needs no confirmation, and its result is returned directly without model rewriting. App/search/close proposals retain their confirmation behavior. No eval, function calls, variables, powers, scripts or arbitrary Python execution are supported.

Limits:200 input characters,64 syntax nodes,24 digits per literal, magnitude at most10^24 per intermediate result and28-digit decimal precision. Inexact results are marked approximately. Division by zero and unsupported expressions return an error. Recent results enter conversation history, but deterministic reference resolution and multi-step planning are not yet implemented.

123 tests pass. Real local checks returned0.3 for0.1+0.2,5 for(12+8)/4,15 for a model-routed follow-up, and a division-by-zero error. The listener has been reloaded; live voice arithmetic acceptance remains pending.

2026-11-18 arithmetic live acceptance: user confirmed4+4=8 and15 percent of200=30, both displayed and audible. Milestone7 remains in progress for explicit task context and multi-step execution.

## Contextual follow-ups (2026-11-18)

After a successful local app launch, say **Close it**. After a calculation, say **Multiply that result by three**, **Divide it by two**, **Add two to that**, or **Subtract four from it**. These resolve locally from the immediately preceding local result; model prose cannot create an app target. Missing, expired or wrong-kind references ask for clarification. An intervening request, failed action, reset, hands-free idle/end, pause or exit clears the reference. References also expire after two minutes; the existing 20-second voice follow-up window still applies. Closing remains a normal close request with save prompts handled by you. Explicit bounded plans are described below.

## Bounded multi-step plans (2026-11-18)

Say **Open Notepad then open Calculator**. JARVIS previews the entire plan without executing it. Say **Confirm action** for each step or **Cancel** to discard remaining steps. Separate up to three steps with **then**, **and then**, **aur phir**, **और फिर**, **आणि मग** or **ani mag**. Use explicit **open APP**, **close APP**, **find file NAME**, or **calculate EXPRESSION** forms. Name each target explicitly. Supported Hindi, Hinglish and Marathi app commands can also be steps. Try **Notepad kholo aur phir calculator khol do** or **नोटपॅड उघडा आणि मग कॅल्क्युलेटर उघडा**. Check the preview before confirming because voice recognition can miss app names.

For a microphone check, run `python scripts/preview_spoken_plan.py` with the project interpreter. Select Hindi / Hinglish or Marathi, click **Record**, wait for **Listening**, say the displayed phrase and click **Finish**. Recording stops after ten seconds at most. Compare the two transcripts and plan previews. The first uses your current settings and the second uses a temporary language hint. The check keeps audio in memory, saves no preferences and cannot execute a plan. If your saved language already matches the hint, both passes use the same setting.

The preview shows recording length, peak and RMS levels. To compare against optional Whisper large-v3-turbo, prepare it once with `python scripts/prepare_voice.py --turbo` (about 1.62 GB on disk), then run `python scripts/preview_spoken_plan.py --turbo`. This compares current settings against Turbo with a language hint. The normal listener is unchanged. The preview releases its Turbo reference after each comparison. Close older preview windows to release previously loaded models. Use `python scripts/check_spoken_plan.py --turbo` for a synthetic check.

With the project interpreter, `python scripts/check_spoken_plan.py` checks local synthetic Hindi and Marathi audio without launching apps or using the microphone. It uses temporary language hints and returns a failure if either transcript misses the plan. The separate `--focus` option automatically confirms a fixed text plan, opens Notepad and Calculator, checks their foreground windows and leaves them open. It never executes a speech transcript.

JARVIS validates the whole plan and rechecks each step before running it. After a launch request, the plan waits up to three seconds for two consecutive foreground observations of the same matching window and process. This can verify an existing window. A slow or background launch may still succeed after the plan stops, so check before retrying. Standalone launches and close requests still report only the request.

Failure, incomplete search, an unrelated request, pause, end conversation, idle timeout or reset discards pending steps. Earlier actions remain in effect and are never retried automatically. Each confirmation expires after two minutes. The shorter 20-second voice idle timeout still applies. Cancellation cannot interrupt an OS call or speech already underway.

## Additional Jarvis wake model and live test history

The detector now supports both the existing Hey Jarvis model and an optional separate plain Jarvis ONNX model. It does not turn similar-sounding arbitrary words into wake phrases or lower the existing threshold. Each model can activate on two consecutive frames at0.50; plain Jarvis additionally accepts one frame at0.60 for brief utterances. Hey Jarvis still requires two frames. The waiting status shows loaded phrases.

To enable plain Jarvis, download the ONNX model after signing in at https://openwakeword.com/library/422 and save it as `.cache/models/wakeword/jarvis.onnx`, then restart JARVIS. The user-supplied model was installed on2026-11-18 and passed a synthetic acoustic check; live validation is pending. Its page lists personal/non-commercial terms; see THIRD_PARTY.md. Both Jarvis and Hey Jarvis are now loaded. Do not confuse transcribed command-prefix handling with acoustic detection. After installation, test both phrases, pronunciation variations, room noise and playback before accepting this change.

2026-11-18 validation: both wake phrases triggered on synthetic Windows speech; silence and three unrelated phrases did not. This small check does not establish real-room false-wake or accent performance. Listener restarted for live testing.

2026-11-18 correction: user clarified only Hey Jarvis works; the earlier brief working response did not establish plain Jarvis acceptance. Broader noise/playback and pronunciation testing for the added model remains pending.

Temporary diagnostics: in standby, detected sound without a wake produces a Wake check notice at most once per five seconds, showing each model peak and current detection rules. Scores are diagnostics, not calibrated probabilities. No raw audio is saved or transcribed for these notices. Plain Jarvis remains unverified with the user voice.

2026-11-18 tuning: user reported Jarvis peak0.61 without wake. Added single-frame0.60 alternative only for Jarvis.145 tests pass; saved synthetic wake/negative phrases and30seconds of synthetic Gaussian noise pass. Live repeatability and real-room false wakes remain unverified; weaker0.10?0.17 attempts may still miss.

## Desktop appearance (2026-11-19)

The original navy and teal controls are available with `--desktop --classic` and `--hands-free --paused`. The purple overlay uses PySide6 Essentials and Qt Quick.

### Purple particle-orb design

The shared text/voice UI now uses a dark violet theme and a procedural purple particle orb inspired by the user reference. The orb is stationary while paused/ready and animates during active states; its motion reflects status, not measured speech or model activity. All graphics use Tk Canvas without new packages. Quiet review remains --hands-free --paused.

## Planned advanced capabilities

[Milestone 11](ROADMAP.md#milestone-11---real-time-computer-understanding-and-control) targets Windows-first, local screen assistance. Guide answers typed and spoken questions. Dry-run previews steps without executing them. Background and Drive sessions are pending.

### Windows sandbox monitor

Run `.\.venv\Scripts\python.exe -m jarvis.sandbox_monitor` from the project root. Keep one Sandbox monitor - App checks window open. It checks the dedicated Jarvis-Runner-Validation clone every five seconds while idle. The VM needs 4,096 MB plus a 512 MB host reserve. If only RAM is low, use **Wait to review** for up to ten minutes. The monitor checks readiness twice at least five seconds apart before showing the local approval dialog. It holds no guest password during this wait. **Cancel wait** stops it. **Review and run simulation** remains available for immediate review. After approval the monitor waits up to 60 seconds and starts automatically only if all checks pass. Stop cancels the wait. During a run the runner handles VirtualBox checks and the monitor displays host memory and stage updates. It leaves the voice assistant on the host. The default simulation checks the button planner. Select **Test Notepad** and **Show VirtualBox window** before approving. Sign in as JarvisTest inside the disposable VM as soon as Windows is ready. Double-click **Check Notepad.cmd** on the guest desktop once it appears. The guest controller waits up to 145 seconds for the desktop report, including app startup and checks. The launcher opens a disposable draft and simulates typing and scrolling. The controller checks standard guest installation paths for Excel and Calc. Leave the VM open for automatic reset. The test requires a unique visible editor with the expected content. It checks the draft again before snapshot reset. Guest Control can start a process without a usable desktop. A process launch alone does not count as a pass. The monitor does not redirect existing host commands into the VM.

For an optional **Live guest test only**, select only the Notepad selection checkbox and **Show VirtualBox window**. Read the action in **Review guest selection** and approve once locally. In the VM, double-click **Check Selection.cmd** and leave the mouse and keyboard idle. This test selects the six letters JARVIS in its own new temporary draft, checks the selection, restores the caret and verifies unchanged content. Focus loss or guest input stops further changes, even restoration. Stop test or Emergency stop VM requests a reset. The normal preview remains separate. This feature still needs acceptance inside the disposable VM. It cannot operate on a user-selected document.

For the separate Calc test, cache [LibreOffice 26.8.3 for Windows x64](https://download.documentfoundation.org/libreoffice/stable/26.8.3/win/x86_64/LibreOffice_26.8.3_Win_x86-64.msi) under `.cache/windows-vm/inputs/` using its original filename. Verify the publisher signature before use. The Calc run uses the separate read-only `.cache/windows-vm/calc-runtime.iso`. For a fresh build, install `pycdlib==1.14.0` into `.cache/iso-tools` with pip --target and run `scripts/prepare_calc_media.py` with project Python. The builder checks both inputs and every resulting Windows file. It requires an unused output path. Build timestamps can change the DVD hash. Review the verified output and its digest before updating `CALC_MEDIA_HASH` in `jarvis/windows_runner.py`. The runner checks the pinned DVD before boot. The guest checks the MSI hash before extraction. Select **Test Calc 26.8.3 B2 workbook and scroll preview (11B)** with **Show VirtualBox window** and leave Notepad unchecked. Approve locally and sign into the VM as JarvisTest. Allow several minutes for extraction from the DVD. During extraction, the monitor reports elapsed time every 30 seconds. On installer error 1603, the guest checks its local installer log for a recognized error or failed action. Only fixed diagnostic labels go to the monitor. The raw log stays in the disposable VM until reset. The guest installer has a 480-second limit and the host stops an unfinished extraction after 490 seconds. During approved tests the monitor temporarily requests that Windows stay awake while idle. Manual sleep can interrupt a run. The separate **Test Calc sales export only (11C)** option checks the fictional sales report through a headless CSV export in the signed-in guest session with a 90-second timeout. For 11C double-click **Check Sales.cmd** inside the VM. Both Calc checks allow 90 seconds to start the launcher and 120 seconds to receive the result once launched. For 11B, double-click **Check Calc.cmd** on the guest desktop when it appears. The launcher opens a temporary read-only FODS workbook, previews scrolling, checks B2 through Windows UI Automation with a read-only MSAA/IAccessible2 fallback when no grid is exposed, and verifies the original file before reset. No host installation or network in the VM is required.

When the clone is powered off, isolation checks pass and host memory is sufficient (4096 MB plus a 512 MB reserve), select **Review and run simulation**. Approve only if the test clone can be reset. Review the display mode, one-run scope and bundle fingerprint. Enter the JarvisTest password in the local dialog only. Cancelling discards the prepared bundle. The monitor logs the decision and SHA-256 digest. The runner checks its media and snapshot, restores the baseline, starts Windows with the approved display mode, runs the fixture as a standard user and restores the snapshot again. Leave **Show VirtualBox window** checked to watch startup, or clear it for headless mode. The fixture runs through Guest Control and simulates clicks in memory. Windows may stay at sign-in. Watch the monitor checkpoints and leave the VM window open until reset. **Stop test** requests cooperative cancellation. Once the VM starts, **Emergency stop VM** requests a forced power-off of the dedicated clone and a snapshot reset. Unsaved guest work is lost. Wait for reset confirmation and check any recovery alert. Allow the current VirtualBox operation and cleanup to finish. Closing during a run requests Stop. A recovery marker blocks further runs. Use the existing Windows runner recovery workflow after inspecting the clone.

The window shows guest state, configured CPUs and RAM, available host memory and test stages. During each approved run it samples the dedicated VirtualBox process every two seconds. CPU is a share of total host processor capacity. Resident RAM is the Windows process working set. The GPU reading is the busiest Windows GPU engine for this VM process. Unsupported or missing counters show unavailable. These readings measure host resources consumed by VirtualBox. Missing or ambiguous process identity leaves counters unavailable. The monitor records sampled peaks, approval decisions and run stages. Failure alerts stay visible until the next approved run. Stage history is appended to `.cache/execution/monitor.log`. No guest screen streaming or live GUI input is enabled here.

### Floating read-only screen HUD (2026-12-18)

**Windows control previews.** Choose Dry-run, Background preview or Drive preview in the HUD. All three simulate only. Background preview translates supported steps into window messages in memory. It refuses modifier shortcuts without switching modes. Drive preview shows input events in memory. Changing modes cancels a proposal. New single-step examples include `Shortcut Ctrl+F`, `Shortcut Tab`, `Shortcut Shift+Tab`, `Shortcut Ctrl+Home`, `Shortcut Ctrl+End`, `Menu View` and `Dialog Cancel`. Dialog previews require one identified overlay and a dismissal button. Run `python scripts/check_window_controls.py` and `python scripts/check_screen_hud.py --routes` for disposable Windows checks.

**Multi-step simulations.** Expand the HUD, start the synthetic target, wait for READY and enter `Plan click Show loading state then scroll down then click Show completed state`. Choose **Preview steps (no actions)** and confirm each simulation separately. The test window should remain READY. A plan covers one unchanged view. New input during planning or verification, Stop, changed controls or a moved window cancels the proposal. Use Cancel preview to discard remaining steps.

Exact button and scroll requests stay local without model calls. For a goal such as `Plan display an error`, local Qwen receives the subgoal and eligible button labels only. It can suggest one button number or decline. Duplicate steps, ambiguous or sensitive buttons and typing are excluded. Limits are six turns, three invalid responses and 120 seconds for the plan. Run `python scripts/check_local_planner.py` for the local model check and `python scripts/check_screen_hud.py --sequence` for the Windows fixture.

For a Milestone 11B simulation, expand the HUD, start the synthetic test window and wait for READY. Enter one request in the Guide box and click **Preview steps (no actions)**. Pressing Enter asks the Guide a question. Moving the selected window, resizing it or changing its reported DPI invalidates a pending preview. After confirmation, new mouse or keyboard input also cancels the pending preview. The HUD checks the Windows last-input timestamp without recording keys or pointer locations.

- Use `Click Show error state` to preview a click on a uniquely named button.
- Use `Type "Hello" into Notes` to preview text for a uniquely named field. Use up to 200 printable characters with no embedded double quotes. Use disposable text because the preview displays it.
- Use `Scroll down` or `Scroll up` to preview three wheel steps at the center of the selected window.

Review the window and request. Choose **Confirm simulation** within 30 seconds or **Cancel preview**. Editing the request cancels it. JARVIS checks the next fresh capture before simulating. The synthetic window stays READY and Notes remains empty. These previews use local rules and never send mouse or keyboard input. A menu, browser information bar, dialog, changed target or incomplete control list can block a preview.

Run this standalone Windows demo:

```powershell
.\.venv\Scripts\python.exe -m jarvis.screen_demo
```

It opens a compact, slightly translucent, always-on-top HUD at the upper right and a synthetic **JARVIS Screen Demo - Test Window**. The HUD uses JARVIS's purple particle orb, can be dragged by its header, and has **Expand**, **Start/Stop**, and **X** controls; Escape also closes it. Expand reveals the target picker, OCR state/text and screen preview. Collapse leaves capture running and keeps the quick Start/Stop control visible. The synthetic window is selected by default. To capture Chrome, expand the HUD, choose **Refresh Chrome windows**, select one listed window, then press **Start read-only capture** or collapse and press **Start**. Refresh lists visible Chrome window titles; pixels and OCR are collected only for the selected window after Start. The HUD shows a persistent capture-on indicator naming the target. Closing the synthetic test window stops capture. Hidden, minimized, stale or non-Chrome targets are rejected.

**Numbered button previews.** Expand the HUD, start capture and wait for the selected window preview. Choose **Show numbers** or use **Speak** and **Finish** to say "Show numbers". Within 20 seconds tap a purple badge, type "Preview 2" and press Enter, or use Speak and Finish to say "Preview number two". Check the proposed button, then choose **Confirm simulation** or **Cancel preview**. The HUD simulates a click after checking a fresh frame. It sends no input. Numbers are single-use, cover up to 48 eligible buttons and clear on context changes. The HUD skips both buttons when their badges would overlap. Use a named preview for those buttons. If all badges overlap, no numbers are assigned. Run `python scripts/check_screen_hud.py --voice-numbers` with the project interpreter to test two spoken commands using in-memory audio without microphone or speaker access. The normal hands-free listener does not select HUD buttons.

If Windows Application Control blocks the Python Windows OCR library, the HUD automatically tries local English Tesseract at `C:\Program Files\Tesseract-OCR\tesseract.exe` with `tessdata\eng.traineddata` in that installation. The selected frame goes through memory pipes with a five-second timeout. The HUD identifies the OCR engine. If Tesseract is missing or fails, control previews remain available without OCR until the next capture session. Hindi and Marathi OCR are unverified. Run `.\.venv\Scripts\python.exe scripts/check_screen_hud.py --ocr` to check the four synthetic states.

The HUD uses bulk pixel conversion and NumPy change detection. Within a capture session it reuses the last Tesseract text when pixels and geometry match. Each refresh still checks current controls. See [screen technology and benchmark instructions](SCREEN_BENCHMARK.md).

**Ask by voice.** Expand the HUD, start capture and wait for a screen observation. Click **Speak**, wait for **MIC ON**, ask your question and click **Finish**. The recording ends after 20 seconds at most. The HUD displays the transcript and speaks the local Guide answer. The synthetic window starts at READY. Try ?What is the current state on the screen??

**Stop** cancels the question, interrupts playback and stops capture. Collapsing cancels voice while keeping screen capture active. Changed OCR or control context invalidates the previous question. The screen Guide never forwards speech to app commands or system actions. Local speech recognition and playback use the existing voice installation. Recordings are held in memory. Transcription and inference already underway may finish after cancellation, with their results discarded.

The prototype uses Windows `PrintWindow` and Windows Media OCR locally, with languages already available to the signed-in Windows user. It permits capture only of its own synthetic test window or a visible Chrome window explicitly selected by the user. A sampled frame-change gate skips OCR on stable images and rechecks unchanged screens at least every two seconds; window capture and target identity/visibility checks continue on the existing one-second loop. For the synthetic window it recognizes explicit `STATE: LOADING`, `STATE: COMPLETED`, and `STATE: ERROR` labels. To ask the read-only Guide, start capture, wait for an OCR observation, type a question and choose **Ask local Guide**. When you ask a question or preview steps, the HUD sends your request, up to 1,000 characters of OCR text and up to 1,000 characters of available control details to local Ollama at `127.0.0.1`. Changed screen context invalidates older answers. Scroll within each text box to read long replies. It does not send screen images or audio, save frames or recognized text, click, type, or otherwise control the computer. Screen text is treated as untrusted input and the model call exposes no action tools. Stop clears the displayed screen context and discards late Guide answers; a local model request already in progress cannot be interrupted and may finish in the background. Windows capture/OCR workers likewise must return before exiting. If the selected window becomes hidden or unavailable, the demo reports the failure and clears its stale preview.

The user-provided screenshot on 2026-12-17 confirms one live Chrome New Tab capture with recognized text. `UNKNOWN` is expected unless the page contains a supported explicit `STATE:` marker. The user confirmed Stop and minimized-window handling; explicit marker classification and hidden/closed-window handling remain unverified. Use a disposable page, not a personal page, for those checks.

Milestone10 adds complex coding and execution, database design, and ethical hacking on owned or explicitly authorized systems. It builds on Milestone9's reviewed coding workflow and includes isolated execution, meaningful tests, database migration/restore validation and evidence-backed security findings. These are planned capabilities, not tools currently available to JARVIS. No bug-free guarantee is made. See ROADMAP.md for the three tracks and completion criteria.

Milestone10 expert target (2026-11-19): senior/staff-level coding, database architecture and expert authorized assessment. Qualification requires advanced portfolios, internal assistant reviews across all tracks, at least30 held-out tasks with90% full passes per track over two runs, mandatory integrity/scope/recovery gates, and an integrated capstone. These are planned evaluation targets, not achieved scores or guarantees. See ROADMAP.md for scope and security precision/recall requirements.

2026-11-19 acceptance: Milestone7 is complete for tested bounded plans/context/arithmetic. User confirmed plan execution and cancellation after the first step. Plain Jarvis also passed3/3 user wake attempts and2minutes of usual-noise standby without accidental wakes. Broader environment/pronunciation validation remains limited. Milestone8 (assistant exit and separately confirmed PC shutdown) is next and not yet implemented.

## Milestone8 lifecycle controls - live acceptance pending

In hands-free mode, say **Close Jarvis**, **Exit Jarvis** or **Quit Jarvis** to hear a closing reply and exit the assistant. **End conversation** still returns to standby. Reopen the assistant manually or at the next configured sign-in after exiting.

Say **Shut down my PC** to request a proposal, then **Confirm shutdown** within30seconds to start a60-second countdown. Generic Confirm action does not authorize shutdown. Say **Cancel shutdown**, click **Cancel shutdown**, use Pause or close JARVIS to cancel before dispatch; End conversation also cancels. Unrelated input invalidates an unconfirmed proposal; confirmed countdown remains visible and accepts cancellation. After voice idle20seconds, use the wake phrase again to speak cancellation, or use the button immediately. No model-generated request can invoke this controller. Controls are currently hands-free only.

The countdown is held in this running app, not scheduled in Windows. At expiry JARVIS calls the fixed Windows shutdown executable with /s /t0 and no /f. Windows may block shutdown for unsaved apps; a successful call is reported as requested, not verified power-off. Once dispatched, JARVIS cancellation is no longer available. Windows /t above0 implies forced close, so it is not used (https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/shutdown/). No real shutdown was executed during development; tests mock system execution.

2026-11-19 live lifecycle evidence: shutdown proposal/cancel and spoken Close Jarvis exit passed user testing. Assistant relaunched afterward. Confirmed countdown/cancellation and actual Windows power-off remain simulated-only; Milestone8 is not yet marked complete.

2026-11-19 Milestone8 control workflow accepted: exit/reopen/wake and proposal/cancel verified by user;8 simulated Tk countdown/cancellation/expiry checks pass via `scripts/check_lifecycle_ui.py` (no microphone, speech, model requests or OS execution). Actual Windows power-off remains untested. Milestone9 reviewed coding assistance is next.

## Milestone9 first slice: text-only code review

Restart text mode (`python -m jarvis`) or desktop mode (`python -m jarvis --desktop`) to load `/code`. This workflow is separate from conversational/voice tools and does not change running modules automatically.

- `/code propose jarvis/calculator.py | Describe the requested change` sends only the selected existing Python source and instruction to local Ollama. Supported paths: one file directly inside jarvis/ or tests/, up to64KB.
- Inspect the full diff and `.cache/code-proposals/ID/` snapshots. Proposing checks syntax without executing code. Use `/code test ID | tests/test_NAME.py` to run one existing selected test against the proposed jarvis module in a disposable container. Only those two files and an empty package initializer are copied; external packages and sibling-module imports are unavailable.
- Tests run asynchronously: `/code result ID` displays the result; `/code cancel-test` requests cancellation and cleanup. No source is applied by testing. Empty test suites fail. Tests can run only after reviewing an unapplied proposal; changed test inputs invalidate reports.
- `/code approve ID` applies the exact in-memory candidate only if source still matches its reviewed snapshot. `/code rollback ID` restores original bytes only if no newer edits exist. `/code discard ID` retires the session proposal but preserves review artifacts.

Proposal manifests, snapshots and recovery events persist across restarts. Use /code list and /code show ID; approval/rollback requires reviewing the diff in the current session. A requested test must pass with confirmed cleanup before approval, and its selected test file must be unchanged. Approval now requires a current passing selected test with confirmed cleanup; syntax-only approval is refused. No multi-file edits, dependency installation, automatic restart or autonomous self-improvement is implemented. Inspect generated changes carefully: passing a selected test does not establish overall correctness or safety.

### Persistent review and recovery

`/code list` shows saved proposals; `/code show ID` validates snapshots and displays the diff/state/journal. Approval and rollback persist through atomic versioned manifests with snapshot hashes. Interrupted apply/rollback records are reconciled against actual source bytes when shown: no automatic source rewrite occurs. Conflicting source requires manual recovery. Applied proposals cannot be discarded before rollback; artifacts remain after discard. Old proposals without manifests are listed as invalid and must be regenerated.

Hashes detect accidental artifact corruption, not a malicious local user who can rewrite both files and manifests. This workflow assumes one writer; concurrent external edits can still race filesystem checks. Reports bind candidate and test hashes plus the pinned guest image. Linux tests do not validate Windows APIs, microphone or UI behavior. A candidate can manipulate a test harness in its own guest; test results are evidence for review, not proof against deliberately deceptive code. Interrupted containers are ownership-checked and cleaned before the next run or with /code recover. An ambiguous interruption during creation fails closed for operator review. Interrupted tests must be rerun. See EXECUTION_ISOLATION.md.


Milestone9 acceptance and Windows evaluation setup prerequisites are tracked in MILESTONE9_CHECKS.md. Latest suite179 passing; Windows/full-project execution and user acceptance remain open.

Windows test guest setup (updated2026-11-25): Windows guest recovered from stalled installation after recovery snapshot and guest-only reset with CPU cap100. Reached Windows first-run setup; selected built-in offline option. User is entering account/password details directly; wait for desktop-ready confirmation, never request password. Next: inspect desktop, configure separate nonadministrator test account/harness and verify isolation before generated code. Snapshot setup-stall-20261125 is recovery-only, not a clean test baseline. Milestone9 remains incomplete;10 queued. Guest4GB/3vCPU, networking/sharing disabled. Preserve .cache/windows-vm and its recovery snapshot.

2026-11-25 desktop verified by user and guest screenshot. Guest slmgr /dlv reports EnterpriseEval TIMEBASED_EVAL, version10.0.26100.9457, License Status Notification, reason0xC004F009 (grace time expired). Do not mark clean baseline ready. Next: resolve legitimate evaluation activation, then guest tools/nonadministrator test account and Windows harness. No license bypass or clock changes performed; Milestone9 incomplete,10 queued.

2026-11-25 activation follow-up: user authorized temporary internet for guest activation. Hot-enabling disabled NIC failed; offline /ato returned0x80072EE7. Normal guest shutdown completed, configured nic1 NAT/cable on, and restarted successfully. Latest capture black during boot; await user guest sign-in, then retry official activation. IMPORTANT: temporary NAT remains enabled; disconnect it and verify isolation before any generated-code testing. Activation not yet verified. No host networking/security changes.

2026-11-25 activation verified: guest slmgr /xpr reports EnterpriseEval timebased activation expires2027-02-23 22:53:01 (guest display time). Desktop reports90days valid. Temporary network removed: nic1=null and cableconnected1=off verified. Next: prepare guest tools, separate nonadministrator test account, offline dependencies and execution harness; verify boundaries and snapshot clean baseline before code tests. Milestone9 remains incomplete;10 queued.

Offline Windows input preparation: run `.\.venv\Scripts\python.exe scripts\prepare_windows_test_bundle.py` to package direct jarvis/tests Python files and requirements under `.cache/windows-vm/inputs`. Existing same-input bundles are not overwritten. INPUT_MANIFEST.json records file hashes. This only packages inputs; it does not install dependencies, run tests or authorize candidate changes.

Run `python scripts/check_windows_baseline.py` to verify the dedicated powered-off Windows test VM configuration before lifecycle checks.

Windows runner under validation: /code test --windows ID | tests/test_NAME.py uses the dedicated disposable clone and prompts locally for the JarvisTest password. Each run resets the clone. /code recover --windows restores an interrupted run. Existing /code test uses Linux. Windows end-to-end acceptance is pending.

Windows selected-test execution and VM recovery passed live on 2026-12-01. Run scripts/check_windows_runner_recovery.py for boot cancellation and host-worker interruption checks. Run scripts/check_manual_review.py for interactive text approval and desktop rollback on a temporary project.
2026-12-01: Milestone 9 acceptance completed for single-file text review, isolated selected tests, explicit approval and rollback. See MILESTONE9_CHECKS.md for evidence.
Milestone 10 development benchmarks: run scripts/check_order_retry_benchmark.py with the project Python environment to check the two-module order retry fixture in isolated WSL containers. See benchmarks/m10/order_retry/README.md for the task and budgets.
Milestone 10A development checks: scripts/evaluate_order_repair.py exercises local-model line-array generation; scripts/check_order_performance.py compares linear and indexed receipt lookup under isolated replay workloads. /code proposals now request physical source lines and validate syntax before review.
Run scripts/check_service_recovery.py using the project Python environment to exercise cross-service restart and repeated inventory compensation in the isolated WSL guest.

### Offline multilingual voice preview

The hands-free listener reads the saved language at each wake. In Hindi and Hinglish it says “जी, बोलिए।” In Marathi it says “हो, बोला.” English and automatic mode use “Yes?” If the optional Indic voice engine fails at wake, JARVIS tries the Windows English voice. Wait for Awake before speaking. Restart an older listener once to load the update.

Run the project Python with scripts/prepare_voice.py --multilingual to download and verify the local Whisper base model. For Hindi and Marathi synthesis, extract the official eSpeak NG 1.52.0 Windows MSI with an administrative extraction to .cache/speech/offline so eSpeak NG/espeak-ng.exe and its adjacent espeak-ng-data folder are present. This PC has both components. Restart the listener to load the model. Keep the usual Jarvis/Hey Jarvis wake phrase. In desktop or text chat use /remember language=Hindi, Hinglish, Marathi or English to guide recognition. /forget language returns to automatic detection. Short mixed-language requests may be misidentified. Try Calculator khol do or Calculator उघडा. Native-language speech uses eSpeak NG for Devanagari replies; English replies use the default SAPI voice. Windows recognition fallback remains English only.
Milestone 10A storefront acceptance uses `scripts/run_storefront_acceptance.py` and the pinned checkout. Each run writes its own `.cache/m10/jarvis-storefront-*.log`. See [the review guide](benchmarks/m10/REVIEW.md) for the external Python assessment, portfolio checks and outstanding qualification criteria.

For offline coding development, see [the repair comparison](benchmarks/m10/REVIEW.md#repair-comparison-on-retired-exercises). The evaluator tests proposed repairs in disposable containers and keeps generated code in the project cache.

[Automated field diagnostics](benchmarks/m10/REVIEW.md#automated-field-diagnostics) compare model feedback with an experimental field rename on a disposable exercise.

See [lost edit recovery](benchmarks/m10/REVIEW.md#lost-edit-recovery) to compare assertion-based repair with regeneration from failed public examples.

[Tree regression checks](benchmarks/m10/REVIEW.md#per-test-regression-checks) compare individual test results and check that a child edit returns plain tree data.

[Selected method regeneration](benchmarks/m10/REVIEW.md#selected-method-regeneration) tests edits to specific method bodies and checks that the remaining source stays unchanged.

[Sibling state traces](benchmarks/m10/REVIEW.md#sibling-state-traces) show how the isolated tree repair experiment compares left and right edits.

[Prediction before generation](benchmarks/m10/REVIEW.md#prediction-before-generation) checks the expected outcomes of two edits before requesting a repair.

For [10A supplementary acceptance](benchmarks/m10/ACCEPTANCE.md), run the following commands from the project root with the WSL runner. The storefront build fetches Go dependencies. The order tests use the local pinned Python image.

```powershell
.\.venv\Scripts\python.exe scripts\run_storefront_acceptance.py
.\.venv\Scripts\python.exe scripts\check_order_acceptance.py
.\.venv\Scripts\python.exe scripts\check_order_performance.py
```

The concurrency command first reproduces a duplicate debit in the intentionally broken starter. It succeeds only if that failure is observed and the reviewed version passes.

[Intermediate predictions](benchmarks/m10/REVIEW.md#intermediate-predictions) compares installed models on a retired tree exercise before requesting a repair.

[Execution feedback transfer](benchmarks/m10/REVIEW.md#execution-feedback-transfer) compares local predictions with and without a previous example correction.

[Path computation comparison](benchmarks/m10/REVIEW.md#path-computation-comparison) evaluates structured local model inputs and deterministic tree edits in a development benchmark.

[Repeated tree edits](benchmarks/m10/REVIEW.md#repeated-tree-edits) tests path-assisted repairs in isolated containers. Run the generation and replay commands sequentially.

[Guided navigation repair](benchmarks/m10/REVIEW.md#guided-navigation-repair) diagnoses saved tree-exercise candidates and checks proposed changes in the isolated runner.

[Bookstore repair transfer](benchmarks/m10/REVIEW.md#bookstore-repair-transfer) tests general repair feedback on a different retired exercise under a shared generation budget.

### Windows observer integration checks

Run `python scripts/check_screen_hud.py` with the project interpreter for a temporary synthetic window, local OCR, a Qwen Coder 3B preview, simulated error and delayed reply, and a synthetic voice question with Windows speech rendered to memory. The Windows check requires the installed local speech model and Qwen Coder 3B. Run `python scripts/check_screen_chrome.py` to open a disposable Chrome profile on a local status page, hide its window and close it. Both checks require a visible Windows session. The Chrome check expects the standard Program Files installation.

The [10A evaluation review](benchmarks/m10/READINESS.md) includes the two completed local qualification runs. Use `python scripts/audit_10a.py` to inspect the frozen results.
