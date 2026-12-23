# JARVIS capability sample - 2026-11-19

This is a small local assistant evaluation, not an intelligence percentage or a comparison with Astra. No callable Astra endpoint was available; no Astra answers were generated, measured or assumed.

Model: qwen3:4b-instruct-2507-q4_K_M through current ChatSession, GPU configuration unchanged.20 cases,29 turns, fresh session per case. Prompts and expected criteria were fixed in scripts/benchmark_capabilities.py before execution. Manual answer/trace review follows the run. Actual local inference and arithmetic ran; app/search endpoints were simulated, with call counts recorded. No microphone capture, playback, app opening or closing occurred.

| Category | Expected outcomes met |
| --- | --- |
| Basic reasoning / code understanding |6/6|
| Short context / references / ambiguity |4/4|
| Instructions / extraction / capability honesty |4/4|
| Calculations / tool proposal / plan / cancellation |6/6|
| Total |20/20 (100% on this sample only)|

Important quality issue: the scheduling answer correctly returned7hours but said both parallel tasks finish at hour5 before correctly explaining B finishes at5 and C at6. Thus20/20 expected final outcomes does not mean every explanation was correct or consistent.

Sampled turn time0.000-3.164seconds, excluding speech/UI. Median across29turns0.001seconds is dominated by local deterministic actions and must not be advertised as model inference latency. No cold-load benchmark or repeat-run variance study performed.

Reproduce with `.\.venv\Scripts\python.exe scripts/benchmark_capabilities.py`. Full raw prompts, rubrics, answers, durations and action counts: `.cache/capability-benchmark-20261119.json`. A rerun overwrites that raw artifact and requires fresh manual review.

Limits: small basic curated sample, one run, not blinded, no held-out benchmark, not representative of difficult reasoning or broad autonomy. The system combines deterministic code and language-model inference. Results do not establish voice reliability, real app execution or live Milestone7 acceptance. A percentage relative to Astra requires the exact model identity/access and matched prompts, tools, conditions and scoring for both systems; it is unavailable here.
