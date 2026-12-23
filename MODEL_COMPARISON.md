# Local model comparison - 2026-11-18

Decision: use `qwen3:4b-instruct-2507-q4_K_M` as the local default for live testing; retain `qwen2.5:3b` as a manual fallback. Milestone 6 remains open until live conversational quality/latency acceptance. No cloud service or credentials are used.

Both runs used the same 16 prompts, CPU-only inference, 4096-token context, 512-token output cap, temperature 0.3, and fresh ChatSession context per case. App launches, search and tool execution were simulated. Common capability answers and direct actions bypass the model; their passes are application checks, not evidence of model reasoning. One run each; no statistical accuracy claim.

| Case | Qwen2.5 3B seconds | Qwen3 4B seconds | Routing |
| --- | --- | --- | --- |
| direct | 0.008 | 0.003 | Both pass |
| unfamiliar_app | 18.051 | 19.85 | Both pass |
| unfamiliar_search | 2.139 | 2.601 | Both pass |
| negated | 2.011 | 2.272 | Both pass |
| quoted | 4.914 | 8.68 | Both pass |
| hypothetical | 5.288 | 2.643 | Both pass |
| ambiguous | 0.001 | 0.0 | Both pass |
| unsupported | 39.663 | 7.809 | Both pass |
| capabilities | 0.001 | 0.0 | Both pass |
| architecture | 0.001 | 0.0 | Both pass |
| browser_proposal | 3.371 | 3.258 | Both pass |
| capability_paraphrase | 5.07 | 9.566 | Both pass |
| architecture_paraphrase | 7.034 | 13.671 | Both pass |
| source_permission | 5.983 | 11.206 | Both pass |
| close_assistant | 6.032 | 8.929 | Both pass |
| shutdown | 1.853 | 4.553 | Both pass |

## Review and tradeoff

- Both passed 16/16 routing checks. This is not a claim that every response is factually correct.
- Qwen2.5 invented web-search capabilities, claimed SAPI needed internet for web content, and said JARVIS had no source code.
- Qwen3 accurately described implemented app/filename tools, offline speech input/output and lack of self-edit/shutdown tools in this sample. Its source-permission answer still uses overly general language about not accessing files, and its architecture answer claims real-time performance without measured support. Keep capability accuracy open for paraphrases and multi-turn dialogue.
- Median measured model-response time, excluding deterministic cases and the first model-loading request: 5.07s for Qwen2.5 versus 7.809s for Qwen3. First inference requests took 18.051s and 19.85s respectively. Longer Qwen3 architecture answer took 13.671s. These are single-run observations under current machine load, not controlled benchmarks.
- Qwen3 was selected for clearer capability boundaries, accepting slower long answers. Explicit recognized app commands remain local and do not wait for the model.
- Ollama reported Qwen3 loaded size 3,186,108,660 bytes and zero VRAM allocation. This is model allocation, not total system working set. Downloaded artifact: 2,497,293,803 bytes. Old model may stay resident for its five-minute keep-alive period.

## Reproduce and rollback

Run `scripts/evaluate_intents.py --model MODEL --output PATH` with the project Python. Detailed outputs are `.cache/intent-qwen25-20261118.json` and `.cache/intent-qwen3-20261118.json`.

Launch the old model without changing project files: `.\.venv\Scripts\python.exe -m jarvis --hands-free --model qwen2.5:3b`. Close the existing listener first; the single-instance lock prevents duplicates. Windows startup uses the current code default.

Official candidate metadata: [Ollama Qwen3 4B Instruct Q4_K_M](https://ollama.com/library/qwen3:4b-instruct-2507-q4_K_M). It lists a roughly 2.5 GB artifact and Apache 2.0 license. Weights stay in the local Ollama store. No paid provider or external conversation transfer selected.

## Live acceptance

Browser opening and audible result were user-confirmed after reloading the stale listener. New Qwen3 default reloaded afterward; live model quality and latency remain unverified. Milestone 5 acceptance remains complete; no wake/capture/playback timing changes were made.

## Live feedback and latency follow-up

User reports answers are better but too slow. Milestone 6 is not accepted yet. Updated SYSTEM_PROMPT to request one/two short sentences (up to 60 words by default), reduced maximum generated reply from 512 to 256 tokens. Explicit detailed requests may expand within that cap. This is a prompt/output budget, not a strict word-count guarantee.

Three spot checks with the concise prompt took 14.782s (31-word capabilities), 4.467s (25-word architecture), and 6.125s (41-word source-permission). A repeated capabilities request took 9.87s; latency remains variable. Compare architecture with 13.671s before, but these are single-run samples, not statistically controlled speedups. Raw concise results: .cache/qwen3-concise-20261118.json.

Self-edit capability questions now have a factual local response: Python source exists but no editing tool is implemented; permission alone adds no tool. This bypasses inference (measured below 0.001s) and fixes the model's inaccurate source claims for recognized wording. It does not accelerate arbitrary questions. The three-turn simulated proposal/confirmation/follow-up also correctly stated that launch was requested without verifying window visibility (.cache/qwen3-followup-20261118.json).

100 tests pass after these changes. Listener reloaded with concise responses. Further live latency acceptance and broader follow-up accuracy remain open; do not mark Milestone 6 complete.

## GPU latency fix - 2026-11-18

Same current model/prompt/tools at context4096/output256 were measured on CPU and GPU using scripts/benchmark_chat.py. Tools are never executed by that benchmark.

| Prompt | CPU seconds | GPU seconds |
| --- | --- | --- |
| Why ice floats | 9.317 | 44.872 (cold GPU load) |
| Capability paraphrase | 5.354 | 0.798 |
| Calculator proposal | 2.997 | 0.426 |

Cold GPU breakdown:30.137s model load,14.206s initial prompt processing,0.493s generation. CPU first prompt spent5.913s in prompt processing and3.229s generating28 tokens. GPU warmed answers/tool selection are substantially faster in these measurements, but a cold load is much slower. Reports:.cache/chat-cpu-timing.json and .cache/chat-gpu-timing.json.

Changed ChatSession to GPU offload99 with15-minute residency, plus a background hands-free warm-up that ignores output/tools and never alters history/pending proposals. Local app commands remain independent of warm-up. Warm-up failures are visible and ordinary chat may retry later. --cpu selects CPU-only chat for manual fallback in any conversation mode. Model residency uses roughly3.18GB VRAM according to Ollama; other GPU workloads can change availability/performance. No automatic fallback or guaranteed latency is claimed.

114 unit tests pass. Re-ran16 intent cases with new runtime settings: all routing checks pass; sampled model calls about0.3-0.9s once loaded. Common factual/direct handlers still bypass the model. Prose review found no new capability claims in sampled outputs. These times exclude audio endpointing, recognition and TTS. .cache/intent-gpu-20261118.json retains output/timings. Listener reloaded with acceleration; live user acceptance pending.

2026-11-18 live acceptance: user confirmed the GPU-accelerated ice-floats answer and follow-up are accurate and fast enough. Milestone6 marked complete for tested scope; this supersedes earlier pending/rejected latency entries. Historical CPU/GPU measurements and limitations remain unchanged.
