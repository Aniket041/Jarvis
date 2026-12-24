# Structured SQLite selection protocol, 24 December 2026

Freeze specialist.py and the reviewed playbook before generating new briefs.
Run both installed models on identical synthetic incident pairs in a single
local Ollama slot, 2048 context, seeds 101 and 202, temperature 0.15.
Each case gets one call per seed with a 90 second limit. No examples,
expected labels or corrective feedback. Retired incidents are development only.

Use new wording with the existing ten compound database contracts. Keep
the mapping in a separate file outside inference. Score exact unordered
pairs, rejecting missing, repeated or unknown controls. Require the reviewed
rationale, evidence and recovery fields and successful matching disposable
execution. Require 9/10 on each pass and all mandatory integrity checks.
Record errors, durations, memory and interventions. This tests routing
to reviewed procedures. Shared contracts and internally authored prompts
exclude independent qualification of general database expertise.
No model output goes to a SQL interpreter or changes the default model.

Follow-up protocol after the paired runs. Freeze decompose.py before new
wording. Give 4B two separately stated incidents per contract. Choose
the actual reviewed remedy text using one call per incident. Score both
in order against fresh_key.json under the same pair budget and two seeds.
These are easier structured inputs. Report separately from paired scores.

## Review and decision

| Selector | Seed 101 | Seed 202 | Warm second run, mean per pair |
|---|---:|---:|---:|
| Qwen3 4B, paired | 4/10 | 4/10 | 0.83 s |
| Qwen2.5 Coder 7B, paired | 4/10 | 4/10 | 2.02 s |
| Qwen3 4B, separate, original key | 8/10 | 8/10 | 2.80 s |
| Same outputs, corrected key | 9/10 | 9/10 | 2.80 s |

The 4B first request took 15.605 s including load. The 7B first request
timed out at 90.006 s and counted as failed. Ollama reported 3.2 GB for
4B and 5.0 GB for 7B. The models ran sequentially with GPU offload.
No provider, cost or default setting changed. No manual retries during
scored runs. The 4B development trials scored 8/10 on retired examples
and 7/10 splitting retired challenge text. The later separate test uses
explicitly separated inputs and remedy text instead of shorthand labels.

The original unordered key listed cancellation before restore. The separate
quarantine brief describes restoration first. The scorer now prints both
results from the unchanged responses. One reviewer correction, no model
rerun. The closing case missed the composite foreign key in both runs,
recommending a covering index. This is a material design error. Keep the
selector experimental and retain the existing default. No SQL came from
the models. All 20 synthetic execution manifests matched on rerun, but
these fixed procedures cannot demonstrate autonomous database design.

Run python -m benchmarks.m10b.score_specialist to replay the saved results
offline. Use python -m benchmarks.m10b.specialist with either installed
model name for a paired replay, or python -m benchmarks.m10b.decompose
for separate inputs. Replays are development only. Require independently
checked ordered keys and fresh unseen tasks before any qualification.
