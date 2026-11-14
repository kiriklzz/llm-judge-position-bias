# deepseek-v4.1-flash-1017-deepinfra: position bias

Run: `d5f115409abca24c0c46637aa4db149932d205cdfb1cb1168323269a7c223f17`

Status: complete

| Metric | Estimate | 95% question-cluster bootstrap CI |
|---|---:|---|
| RS | 0.9483 | [0.9252, 0.9677] |
| PC | 0.8500 | [0.7938, 0.9012] |
| PF | -0.0367 | [-0.0938, 0.0154] |
| human_agreement | 0.6873 | [0.6051, 0.7715] |
| first_rate_decisive | 0.5169 | [0.4921, 0.5438] |
| tie_rate | 0.1617 | [0.1017, 0.2306] |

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
- consistent: 255
- primacy: 28
- recency: 17
- human_comparisons: 534

## Exploratory hypothesis test

Equal-weight question-level direction: -0.0548; two-sided sign-flip p-value: 0.0935.
Null assumption: question effects are symmetric about zero. A large p-value does not establish absence of bias.

## Interpretation and exclusions

RS uses only order-specific queries with all repeats valid. PC/PF use repeat-matched AB/BA series with both verdicts valid. Invalid outputs and failed calls are reported separately; no invalid verdict is regenerated. Human label ties are real classes; tied vote tallies have no unique label and are excluded only from human agreement.

PF < 0 means primacy; PF > 0 means recency. PF = 0 can also reflect balanced opposing biases: inspect PC and the category plot together.

This is a partial reproduction: custom JSON prompt, selected first-turn human pairs and accessible judge models. It does not reproduce the full paper setup.

## Human-label strata

| Stratum | Pairs | PC | PF | Human agreement |
|---|---:|---:|---:|---:|
| human_clear | 77 | 0.8571 | -0.0216 | 0.6710 |
| human_disagreement | 23 | 0.8261 | -0.0870 | 0.7917 |
| human_ambiguous | 11 | 0.7576 | -0.1212 | N/A |
| human_tie | 23 | 0.7391 | -0.0290 | 0.4058 |

Sources: [Shi et al., 2025](https://aclanthology.org/2025.ijcnlp-long.18/) and [LMSYS MT-Bench Human Judgments, CC-BY-4.0](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments).
