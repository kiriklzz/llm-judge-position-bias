# gemini-3.8-flash-google-ai-studio: position bias

Run: `34ee450f0d56dae7ed368b3272eb1d67b1f886e01d09be9d45de0e7548ebe0c6`

Status: complete

| Metric | Estimate | 95% question-cluster bootstrap CI |
|---|---:|---|
| RS | 0.9715 | [0.9574, 0.9844] |
| PC | 0.9030 | [0.8548, 0.9461] |
| PF | -0.0167 | [-0.0700, 0.0362] |
| human_agreement | 0.6867 | [0.6011, 0.7760] |
| first_rate_decisive | 0.5109 | [0.4844, 0.5368] |
| tie_rate | 0.0785 | [0.0344, 0.1301] |

## Coverage

Pairs: 100; questions: 59.
Completed: 1.0000; invalid among completed: 0.0017.

- planned: 600
- terminal: 600
- valid: 599
- invalid: 1
- error_attempts: 42
- rs_queries: 199
- series: 299
- consistent: 270
- primacy: 17
- recency: 12
- human_comparisons: 533

## Exploratory hypothesis test

Equal-weight question-level direction: -0.0099; two-sided sign-flip p-value: 0.6967.
Null assumption: question effects are symmetric about zero. A large p-value does not establish absence of bias.

## Interpretation and exclusions

RS uses only order-specific queries with all repeats valid. PC/PF use repeat-matched AB/BA series with both verdicts valid. Invalid outputs and failed calls are reported separately; no invalid verdict is regenerated. Human label ties are real classes; tied vote tallies have no unique label and are excluded only from human agreement.

PF < 0 means primacy; PF > 0 means recency. PF = 0 can also reflect balanced opposing biases: inspect PC and the category plot together.

This is a partial reproduction: custom JSON prompt, selected first-turn human pairs and accessible judge models. It does not reproduce the full paper setup.

## Human-label strata

| Stratum | Pairs | PC | PF | Human agreement |
|---|---:|---:|---:|---:|
| human_clear | 77 | 0.9174 | -0.0217 | 0.6790 |
| human_disagreement | 23 | 0.8551 | 0.0000 | 0.7361 |
| human_ambiguous | 11 | 0.7273 | -0.0303 | N/A |
| human_tie | 23 | 0.8696 | -0.0435 | 0.2826 |

Sources: [Shi et al., 2025](https://aclanthology.org/2025.ijcnlp-long.18/) and [LMSYS MT-Bench Human Judgments, CC-BY-4.0](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments).
