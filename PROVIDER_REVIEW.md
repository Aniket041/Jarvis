# Coding provider review, 14 December 2026

Decision for this personal assistant project: keep Ollama local. Use a static Gemini response fixture to test pricing and parsing only. No account was accessed, no key was read and no live provider was chosen. Google limits Gemini API use to professional or business development and excludes consumer use. Treat that restriction as a blocker for a personal deployment under the [Gemini terms](https://ai.google.dev/gemini-api/terms). Review intended use and eligibility separately before any live trial.

Standard USD per million text tokens, without caching, tools, taxes or discounts. The example uses 2,000 input and 1,000 billed output tokens. It does not predict actual token counts or coding success.

| Candidate | Input | Output | Example | Published region |
| --- | ---: | ---: | ---: | --- |
| [Gemini 3.1 Flash-Lite](https://ai.google.dev/gemini-api/docs/pricing#gemini-3.1-flash-lite) | $0.25 | $1.50 | $0.0020 | [India listed](https://ai.google.dev/gemini-api/docs/available-regions) |
| [Claude Haiku 4.5](https://platform.claude.com/docs/en/about-claude/pricing) | $1 | $5 | $0.0070 | [India listed](https://www.anthropic.com/supported-countries) |

Google's [paid terms](https://ai.google.dev/gemini-api/terms#paid-services) exclude prompt and response use for product improvement and allow temporary safety logs. Free access has different data terms. Anthropic's commercial API [excludes training by default](https://privacy.claude.com/en/articles/7996868-is-my-data-used-for-model-training) and [normally deletes API inputs and outputs within 30 days](https://privacy.claude.com/en/articles/7996866-how-long-do-you-store-my-organization-s-data), subject to exceptions. Regional listings do not establish account entitlement, data residency or permission for a specific deployment.

## Offline fixture

The lower published text price motivated the simulated example. [Model capabilities](https://ai.google.dev/gemini-api/docs/models/gemini-3.1-flash-lite) and the [generateContent reference](https://ai.google.dev/api/generate-content) informed the payload and usage parser. The fixture has no HTTP transport or [API key](https://ai.google.dev/gemini-api/docs/api-key). Only the fixed add exercise is accepted. Run `python -m unittest discover -s tests -p test_gemini_mock.py`.

One simulated ledger unit here represents one billionth of a US dollar. Reserve 512 input and 1,024 output tokens at 250 and 1,500 units per token respectively, totaling 1,664,000 units. The fixture includes 80 input, 25 visible and 5 thinking tokens for a simulated charge of 65,000 units. These are synthetic counts. No real token cap, billing, credentials, availability, model performance or retention behavior was tested. Preserve zero live spend and keep personal content local.

## Paired development check, 14 December 2026

Run python -m benchmarks.paired_add. Qwen2.5-Coder 7B on loopback Ollama (seed 101, temperature zero) generated an add function in 2.8146 seconds on the successful rerun. Its network-disabled container passed five integer cases including negative and large operands. The static Gemini response passed the same checks with 80 simulated input and 30 output tokens, 65,000 synthetic ledger units and zero actual charges. Its 0.0322 seconds measured local replay only. Neither result qualifies as a fresh expert task.

The first run could not access WSL from the workspace sandbox. Verified the empty runtime under the execution lease, archived the failed creation record and reran with WSL access. Both container cleanups succeeded. No host execution of generated code.
