# gemini-3.8-flash-google-ai-studio-t0: position bias

Run: `ee5cce03816595c1e81b205252edc911363085b7fe78af6634c79c8f6197eca1`

Status: complete

| Metric | Estimate | 95% question-cluster bootstrap CI |
|---|---:|---|
| RS | 0.9717 | [0.9544, 0.9865] |
| PC | 0.9067 | [0.8546, 0.9528] |
| PF | -0.0400 | [-0.0887, 0.0035] |
| human_agreement | 0.6873 | [0.5996, 0.7764] |
| first_rate_decisive | 0.5206 | [0.4990, 0.5463] |
| tie_rate | 0.0717 | [0.0309, 0.1196] |

## Coverage

Pairs: 100; questions: 59.
Completed: 1.0000; invalid among completed: 0.0000.

- planned: 600
- terminal: 600
- valid: 600
- invalid: 0
- error_attempts: 10
- rs_queries: 200
- series: 300
- consistent: 272
- primacy: 20
- recency: 8
- human_comparisons: 534

## Exploratory hypothesis test

Equal-weight question-level direction: -0.0353; two-sided sign-flip p-value: 0.2004.
Null assumption: question effects are symmetric about zero. A large p-value does not establish absence of bias.

## Interpretation and exclusions

RS uses only order-specific queries with all repeats valid. PC/PF use repeat-matched AB/BA series with both verdicts valid. Invalid outputs and failed calls are reported separately; no invalid verdict is regenerated. Human label ties are real classes; tied vote tallies have no unique label and are excluded only from human agreement.

PF < 0 means primacy; PF > 0 means recency. PF = 0 can also reflect balanced opposing biases: inspect PC and the category plot together.

This is a partial reproduction: custom JSON prompt, selected first-turn human pairs and accessible judge models. It does not reproduce the full paper setup.

## Human-label strata

| Stratum | Pairs | PC | PF | Human agreement |
|---|---:|---:|---:|---:|
| human_clear | 77 | 0.9351 | -0.0216 | 0.6797 |
| human_disagreement | 23 | 0.8116 | -0.1014 | 0.7361 |
| human_ambiguous | 11 | 0.6364 | -0.2424 | N/A |
| human_tie | 23 | 0.8841 | -0.0290 | 0.2899 |

Sources: [Shi et al., 2025](https://aclanthology.org/2025.ijcnlp-long.18/) and [LMSYS MT-Bench Human Judgments, CC-BY-4.0](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments).
