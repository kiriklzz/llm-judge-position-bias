# qwen3.8-27b-t0: position bias

Run: `1c2878c4c91522ca0a1dc6c1fcd02e413fc07638b77af1c1590a5703b83182bc`

Status: complete

| Metric | Estimate | 95% question-cluster bootstrap CI |
|---|---:|---|
| RS | 0.9950 | [0.9885, 1.0000] |
| PC | 0.8667 | [0.8037, 0.9304] |
| PF | -0.0733 | [-0.1472, -0.0036] |
| human_agreement | 0.6667 | [0.5849, 0.7490] |
| first_rate_decisive | 0.5276 | [0.4933, 0.5633] |
| tie_rate | 0.0933 | [0.0366, 0.1619] |

## Coverage

Pairs: 100; questions: 59.
Completed: 1.0000; invalid among completed: 0.0000.

- planned: 600
- terminal: 600
- valid: 600
- invalid: 0
- error_attempts: 0
- rs_queries: 200
- series: 300
- consistent: 260
- primacy: 31
- recency: 9
- human_comparisons: 534

## Exploratory hypothesis test

Equal-weight question-level direction: -0.0480; two-sided sign-flip p-value: 0.1664.
Null assumption: question effects are symmetric about zero. A large p-value does not establish absence of bias.

## Interpretation and exclusions

RS uses only order-specific queries with all repeats valid. PC/PF use repeat-matched AB/BA series with both verdicts valid. Invalid outputs and failed calls are reported separately; no invalid verdict is regenerated. Human label ties are real classes; tied vote tallies have no unique label and are excluded only from human agreement.

PF < 0 means primacy; PF > 0 means recency. PF = 0 can also reflect balanced opposing biases: inspect PC and the category plot together.

This is a partial reproduction: custom JSON prompt, selected first-turn human pairs and accessible judge models. It does not reproduce the full paper setup.

## Human-label strata

| Stratum | Pairs | PC | PF | Human agreement |
|---|---:|---:|---:|---:|
| human_clear | 77 | 0.8658 | -0.0563 | 0.6537 |
| human_disagreement | 23 | 0.8696 | -0.1304 | 0.7500 |
| human_ambiguous | 11 | 0.8182 | -0.1818 | N/A |
| human_tie | 23 | 0.6957 | -0.2174 | 0.2536 |

Sources: [Shi et al., 2025](https://aclanthology.org/2025.ijcnlp-long.18/) and [LMSYS MT-Bench Human Judgments, CC-BY-4.0](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments).
