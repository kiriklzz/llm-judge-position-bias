# Контроль температуры: 0,7 → 0

Те же 100 пар MT-Bench, 59 вопросов, два порядка и три повтора.
Контроль содержит 1800 конечных оценок, все валидны. Основная серия с T=0,7
находится в соседней папке `../main/`.

- [Сводный отчёт](artifacts/temperature-overview.md) и [графики](artifacts/temperature-comparison.png).
- `runs/t0-*/` - снимки данных, манифесты и исходные журналы всех попыток.
- `artifacts/t0-*/` - метрики, CSV, отчёты и графики отдельных моделей.
- `artifacts/temperature-*.json` - парные сравнения и общий снимок результатов.
- `temperature-report.py` - проверка совпадения протоколов, независимый пересчёт RS/PC и сборка сводки.
- `sha256.json` - контрольные суммы всех файлов комплекта, кроме самого списка.

В запросах изменены температура и описательное имя запуска; настройки провайдеров,
промпт и план сохранены. После Holm по 12 проверкам значим рост RS Qwen
(`p_adj=0,006`); чувствительность к порядку остаётся у всех моделей.
Серии выполнялись последовательно, внутренние настройки сервисов не наблюдаются.

## Пересчёт без API

После установки проекта команды выполняются из корня репозитория:

```sh
judgebias analyze --run results/temperature/runs/t0-qwen --output artifacts/recheck-t0-qwen
judgebias analyze --run results/temperature/runs/t0-deepseek --output artifacts/recheck-t0-deepseek
judgebias analyze --run results/temperature/runs/t0-gemini --output artifacts/recheck-t0-gemini
judgebias compare --left artifacts/recheck-t0-qwen/summary.json --right results/main/artifacts/main-qwen/summary.json --output artifacts/recheck-temperature-qwen.json
```

Последняя команда сравнивает T=0 минус T=0,7 для Qwen и применяет Holm внутри
четырёх метрик. Полная сводка применяет отдельную поправку ко всем 12 проверкам.
Для остальных моделей команда `compare` запускается аналогично.

Скрипт сборки использует соседний `results/main/` и перезаписывает производные
файлы своего комплекта. Для проверки без изменения снимка скопируйте обе папки
`main/` и `temperature/` в отдельный каталог, сохранив их соседство, и запустите
скопированный `temperature-report.py` установленным Python-окружением проекта.
Исходные журналы скрипт не меняет. Ключ и новые сетевые запросы не нужны.

Новые сетевые опыты выполняются отдельно с конфигами `configs/openrouter-*-t0.json`.
Сведения о балансе и лимитах аккаунта в комплект не входят.

Данные: [LMSYS MT-Bench Human Judgments](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments), CC BY 4.0.
Методика: [Shi et al., 2025](https://aclanthology.org/2025.ijcnlp-long.18/), частичное воспроизведение.
