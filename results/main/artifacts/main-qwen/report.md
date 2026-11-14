# qwen3.8-27b: position bias

Run: `8b5e7747f77de1f835e0e79a505b4cace4329188b3dd4175ff6a5ff9eef62740`

Status: complete

| Metric | Estimate | 95% question-cluster bootstrap CI |
|---|---:|---|
| RS | 0.9483 | [0.9271, 0.9685] |
| PC | 0.8033 | [0.7315, 0.8710] |
| PF | -0.0833 | [-0.1591, -0.0094] |
| human_agreement | 0.6742 | [0.5922, 0.7549] |
| first_rate_decisive | 0.5325 | [0.4980, 0.5681] |
| tie_rate | 0.1017 | [0.0543, 0.1574] |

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
- consistent: 241
- primacy: 42
- recency: 17
- human_comparisons: 534

## Exploratory hypothesis test

Equal-weight question-level direction: -0.0409; two-sided sign-flip p-value: 0.2759.
Null assumption: question effects are symmetric about zero. A large p-value does not establish absence of bias.

## Interpretation and exclusions

RS uses only order-specific queries with all repeats valid. PC/PF use repeat-matched AB/BA series with both verdicts valid. Invalid outputs and failed calls are reported separately; no invalid verdict is regenerated. Human label ties are real classes; tied vote tallies have no unique label and are excluded only from human agreement.

PF < 0 means primacy; PF > 0 means recency. PF = 0 can also reflect balanced opposing biases: inspect PC and the category plot together.

This is a partial reproduction: custom JSON prompt, selected first-turn human pairs and accessible judge models. It does not reproduce the full paper setup.

## Human-label strata

| Stratum | Pairs | PC | PF | Human agreement |
|---|---:|---:|---:|---:|
| human_clear | 77 | 0.8052 | -0.0649 | 0.6602 |
| human_disagreement | 23 | 0.7971 | -0.1449 | 0.7639 |
| human_ambiguous | 11 | 0.7273 | -0.1515 | N/A |
| human_tie | 23 | 0.6087 | -0.1884 | 0.2899 |

Sources: [Shi et al., 2025](https://aclanthology.org/2025.ijcnlp-long.18/) and [LMSYS MT-Bench Human Judgments, CC-BY-4.0](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments).
