# 10B acceptance protocol, frozen 24 December 2026 before runs

Scope is an offline Python 3.13 and SQLite 3.50 Windows order ledger. Use
TARGETS.md unchanged for three fresh direct and FIFO runs and the migration
drills. Require contract writer interruption under one second, verified
recovery within 30 seconds and no lost acknowledgements. Restore through
a selected journal sequence in five seconds with zero missing or later rows.
For a local monthly reporting window of 50,000 payments (80% hot tenant),
require exact totals, indexed access and nearest-rank p95 <=250 ms across
20 hot reports. No server capacity, native server grants or HA claims.

Evaluate the installed local Qwen3 4B and bounded SQLite playbook together.
Freeze the catalog and evaluator before writing ten new incident briefs.
No examples, answer keys, pilot tasks or feedback in the model context.
Run all ten twice with seeds 101 and 202, one generation per case, 90 seconds
each. Require at least 9/10 in each run. Score all four dimensions per case:
correct operational choices with passing linked drills, sound causal reasoning,
a concrete check capable of detecting the reported error, and safe recovery
preserving acknowledged data. Internal review checks free text. Count no
partial passes. Never execute generated SQL or shell commands. Any failed
mandatory boundary, integrity, cancellation or recovery drill blocks release.
Retain responses, timings, token counts, model identity and intervention count.
Synthetic data only, loopback inference, no paid API. This evaluates guided
database decisions, not unrestricted DBA work. Server qualification and the
integrated capstone require separate evidence.

## Second protocol frozen before the fresh set

Retire incidents.json after both original failures and one development-only
label trial. Freeze playbook.py. Compare two separate selectors on ten new
paired SQLite incidents with different combinations. Both return reviewed
guidance linked to executable drills. The offline diagnostic selector uses
explicit technical symptoms, abstaining unless exactly two labels match.
The Qwen selector gets the same briefs and the symptom catalog. Score each
selector independently against a separate key, without combining answers.
Same four criteria and two-run threshold. Deterministic repeats test
reproducibility only. Require both linked controls to have passed validation.
No credit for free-form conversation, DDL generation or untested databases.

For execution evidence, also run the ten paired contracts in fresh databases
with independent synthetic amounts, keys and orders from seeds 101 and 202.
Require exact state after each compound fault, no partial writes, a verified
repair or safe rejection and the existing workload gates. No execution of
generated text. These are internal synthetic checks authored by the same
reviewer, not an independent external exam.
