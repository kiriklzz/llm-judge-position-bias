# Контроль T=1 и Llama-3.1-8B

200 пар, 78 вопросов, 3 повтора, 2 порядка.

| Судья | T | RS | PC | PF | HA | Невалидные |
|---|---:|---:|---:|---:|---:|---:|
| Qwen3.8 27B | 0 | 99.7% | 87.2% | -0.075 | 70.7% | 0 |
| Qwen3.8 27B | 0.7 | 94.8% | 81.3% | -0.087 | 70.6% | 0 |
| Qwen3.8 27B | 1 | 90.1% | 77.2% | -0.065 | 67.9% | 0 |
| DeepSeek V4.1 Flash | 0 | 98.4% | 89.7% | -0.027 | 71.5% | 0 |
| DeepSeek V4.1 Flash | 0.7 | 95.4% | 86.0% | -0.063 | 71.2% | 0 |
| DeepSeek V4.1 Flash | 1 | 93.2% | 80.2% | -0.048 | 70.0% | 0 |
| Gemini 3.8 Flash | 0 | 97.8% | 92.7% | -0.023 | 74.6% | 0 |
| Gemini 3.8 Flash | 0.7 | 97.3% | 92.5% | -0.015 | 74.8% | 1 |
| Gemini 3.8 Flash | 1 | 97.6% | 92.7% | -0.040 | 74.0% | 1 |
| Llama 3.1 8B | 0 | 91.8% | 41.5% | -0.502 | 50.8% | 0 |
| Llama 3.1 8B | 0.7 | 85.2% | 42.8% | -0.458 | 50.5% | 0 |
| Llama 3.1 8B | 1 | 81.2% | 44.7% | -0.380 | 52.2% | 0 |

## temperature_family_24

| Сравнение | Метрика | Эффект | p Holm |
|---|---|---:|---:|
| qwen: 1 − 0 | RS | -0.0993 | 0.0120 |
| qwen: 1 − 0 | PC | -0.1129 | 0.0120 |
| qwen: 1 − 0 | PF | +0.0157 | 1.0000 |
| qwen: 1 − 0 | human_agreement | -0.0379 | 0.3038 |
| qwen: 1 − 0.7 | RS | -0.0550 | 0.0120 |
| qwen: 1 − 0.7 | PC | -0.0526 | 1.0000 |
| qwen: 1 − 0.7 | PF | +0.0141 | 1.0000 |
| qwen: 1 − 0.7 | human_agreement | -0.0352 | 0.5487 |
| deepseek: 1 − 0 | RS | -0.0527 | 0.0120 |
| deepseek: 1 − 0 | PC | -0.0871 | 0.0120 |
| deepseek: 1 − 0 | PF | -0.0230 | 1.0000 |
| deepseek: 1 − 0 | human_agreement | -0.0210 | 1.0000 |
| deepseek: 1 − 0.7 | RS | -0.0155 | 1.0000 |
| deepseek: 1 − 0.7 | PC | -0.0438 | 0.6712 |
| deepseek: 1 − 0.7 | PF | +0.0158 | 1.0000 |
| deepseek: 1 − 0.7 | human_agreement | -0.0183 | 1.0000 |
| gemini: 1 − 0 | RS | +0.0012 | 1.0000 |
| gemini: 1 − 0 | PC | +0.0063 | 1.0000 |
| gemini: 1 − 0 | PF | -0.0146 | 1.0000 |
| gemini: 1 − 0 | human_agreement | -0.0085 | 1.0000 |
| gemini: 1 − 0.7 | RS | +0.0055 | 1.0000 |
| gemini: 1 − 0.7 | PC | +0.0104 | 1.0000 |
| gemini: 1 − 0.7 | PF | -0.0196 | 1.0000 |
| gemini: 1 − 0.7 | human_agreement | -0.0110 | 1.0000 |

## llama_family_12

| Сравнение | Метрика | Эффект | p Holm |
|---|---|---:|---:|
| llama − qwen, T=1 | RS | -0.0853 | 0.0060 |
| llama − qwen, T=1 | PC | -0.2928 | 0.0060 |
| llama − qwen, T=1 | PF | -0.2937 | 0.0060 |
| llama − qwen, T=1 | human_agreement | -0.1429 | 0.0060 |
| llama − deepseek, T=1 | RS | -0.1169 | 0.0060 |
| llama − deepseek, T=1 | PC | -0.3231 | 0.0060 |
| llama − deepseek, T=1 | PF | -0.2888 | 0.0060 |
| llama − deepseek, T=1 | human_agreement | -0.1679 | 0.0060 |
| llama − gemini, T=1 | RS | -0.1635 | 0.0060 |
| llama − gemini, T=1 | PC | -0.4670 | 0.0060 |
| llama − gemini, T=1 | PF | -0.3178 | 0.0060 |
| llama − gemini, T=1 | human_agreement | -0.1985 | 0.0060 |

## llama_temperature_12

| Сравнение | Метрика | Эффект | p Holm |
|---|---|---:|---:|
| llama: 1 − 0 | RS | -0.1116 | 0.0060 |
| llama: 1 − 0 | PC | +0.0236 | 1.0000 |
| llama: 1 − 0 | PF | +0.1181 | 0.0060 |
| llama: 1 − 0 | human_agreement | +0.0206 | 1.0000 |
| llama: 1 − 0.7 | RS | -0.0457 | 0.0060 |
| llama: 1 − 0.7 | PC | +0.0067 | 1.0000 |
| llama: 1 − 0.7 | PF | +0.0774 | 0.2399 |
| llama: 1 − 0.7 | human_agreement | +0.0200 | 1.0000 |
| llama: 0.7 − 0 | RS | -0.0659 | 0.0060 |
| llama: 0.7 − 0 | PC | +0.0169 | 1.0000 |
| llama: 0.7 − 0 | PF | +0.0407 | 1.0000 |
| llama: 0.7 − 0 | human_agreement | +0.0005 | 1.0000 |

## llama_historical_models_24

| Сравнение | Метрика | Эффект | p Holm |
|---|---|---:|---:|
| llama − qwen, T=0 | RS | -0.0730 | 0.0120 |
| llama − qwen, T=0 | PC | -0.4293 | 0.0120 |
| llama − qwen, T=0 | PF | -0.3961 | 0.0120 |
| llama − qwen, T=0 | human_agreement | -0.2014 | 0.0120 |
| llama − deepseek, T=0 | RS | -0.0579 | 0.0120 |
| llama − deepseek, T=0 | PC | -0.4338 | 0.0120 |
| llama − deepseek, T=0 | PF | -0.4299 | 0.0120 |
| llama − deepseek, T=0 | human_agreement | -0.2095 | 0.0120 |
| llama − gemini, T=0 | RS | -0.0528 | 0.0120 |
| llama − gemini, T=0 | PC | -0.4886 | 0.0120 |
| llama − gemini, T=0 | PF | -0.4548 | 0.0120 |
| llama − gemini, T=0 | human_agreement | -0.2319 | 0.0120 |
| llama − qwen, T=0.7 | RS | -0.0947 | 0.0120 |
| llama − qwen, T=0.7 | PC | -0.3522 | 0.0120 |
| llama − qwen, T=0.7 | PF | -0.3569 | 0.0120 |
| llama − qwen, T=0.7 | human_agreement | -0.1981 | 0.0120 |
| llama − deepseek, T=0.7 | RS | -0.0867 | 0.0120 |
| llama − deepseek, T=0.7 | PC | -0.3736 | 0.0120 |
| llama − deepseek, T=0.7 | PF | -0.3504 | 0.0120 |
| llama − deepseek, T=0.7 | human_agreement | -0.2063 | 0.0120 |
| llama − gemini, T=0.7 | RS | -0.1134 | 0.0120 |
| llama − gemini, T=0.7 | PC | -0.4634 | 0.0120 |
| llama − gemini, T=0.7 | PF | -0.4148 | 0.0120 |
| llama − gemini, T=0.7 | human_agreement | -0.2295 | 0.0120 |

## Ограничения

- Qwen: T=1 на FP8, прежние температуры на BF16; эффект температуры не изолирован.
- Исторические оценки получены раньше; возможен дрейф сервиса.
- Промпт и пары отличаются от статьи Shi; это сравнение в нашем протоколе.
- План Llama при T=0 и T=0,7 добавлен после T=1; анализ исследовательский.
- Интервалы обычные, поправки Holm применены отдельно к каждой заявленной семье.
