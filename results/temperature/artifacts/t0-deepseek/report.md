# deepseek-v4.1-flash-1017-deepinfra-t0: position bias

Run: `1ed2f564c9ad60e67123780dc8799665c4f7155e15483f643f9f62b245e44692`

Status: complete

| Metric | Estimate | 95% question-cluster bootstrap CI |
|---|---:|---|
| RS | 0.9717 | [0.9565, 0.9849] |
| PC | 0.8867 | [0.8376, 0.9320] |
| PF | 0.0067 | [-0.0505, 0.0655] |
| human_agreement | 0.6910 | [0.6047, 0.7785] |
| first_rate_decisive | 0.5039 | [0.4793, 0.5296] |
| tie_rate | 0.1500 | [0.0855, 0.2222] |

## Coverage

Pairs: 100; questions: 59.
Completed: 1.0000; invalid among completed: 0.0000.

- planned: 600
- terminal: 600
- valid: 600
- invalid: 0
- error_attempts: 1
- rs_queries: 200
- series: 300
- consistent: 266
- primacy: 16
- recency: 18
- human_comparisons: 534

## Exploratory hypothesis test

Equal-weight question-level direction: -0.0058; two-sided sign-flip p-value: 0.8666.
Null assumption: question effects are symmetric about zero. A large p-value does not establish absence of bias.

## Interpretation and exclusions

RS uses only order-specific queries with all repeats valid. PC/PF use repeat-matched AB/BA series with both verdicts valid. Invalid outputs and failed calls are reported separately; no invalid verdict is regenerated. Human label ties are real classes; tied vote tallies have no unique label and are excluded only from human agreement.

PF < 0 means primacy; PF > 0 means recency. PF = 0 can also reflect balanced opposing biases: inspect PC and the category plot together.

This is a partial reproduction: custom JSON prompt, selected first-turn human pairs and accessible judge models. It does not reproduce the full paper setup.

## Human-label strata

| Stratum | Pairs | PC | PF | Human agreement |
|---|---:|---:|---:|---:|
| human_clear | 77 | 0.9134 | 0.0000 | 0.6732 |
| human_disagreement | 23 | 0.7971 | 0.0290 | 0.8056 |
| human_ambiguous | 11 | 0.7273 | -0.0909 | N/A |
| human_tie | 23 | 0.8116 | 0.0725 | 0.3913 |

Sources: [Shi et al., 2025](https://aclanthology.org/2025.ijcnlp-long.18/) and [LMSYS MT-Bench Human Judgments, CC-BY-4.0](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments).
