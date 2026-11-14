# Основной эксперимент

100 пар MT-Bench, 59 вопросов, два порядка ответов и три повтора.
Всего 1800 результатов: 1799 валидных, один обрезанный ответ Gemini.

- [Сводный отчёт](artifacts/main-overview.md) и [графики](artifacts/main-comparison.png).
- `data/` — основная выборка и 10 пилотных пар для анализа чувствительности.
- `runs/` — исходные запросы, вердикты, ошибки, настройки и снимки данных.
- `artifacts/` — метрики, интервалы, парные сравнения, CSV и графики.
- `main-report.py` — независимая проверка метрик и сборка сводного отчёта.
- `sha256.json` — контрольные суммы файлов комплекта, кроме самого списка.

После установки проекта пересчёт не требует ключа и не вызывает API:

```bash
judgebias analyze --run results/main/runs/main-qwen --output artifacts/recheck-qwen
judgebias analyze --run results/main/runs/main-deepseek --output artifacts/recheck-deepseek
judgebias analyze --run results/main/runs/main-gemini --output artifacts/recheck-gemini
```

Для повторной сборки общей таблицы и рисунка скопируйте содержимое этой папки
в рабочую папку и запустите там `python main-report.py` после установки проекта.
Скрипт перезаписывает производные файлы; исходный комплект сохраняйте неизменным.
Стоимость с учётом проб приведена справочно: их журналы не входят в комплект,
поэтому при пересборке учитывается стоимость только доступных запусков.

Gemini использует обязательный minimal reasoning, у остальных судей reasoning
отключён. Пилотные 10 пар входят в основную сотню; в сводке также приведены
результаты без них. После Holm по 12 сравнениям значимых различий не обнаружено.

Данные: [LMSYS MT-Bench Human Judgments](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments),
CC-BY-4.0. Ревизия и SHA-256 источника сохранены в JSON выборки.
Методика: [Shi et al., 2025](https://aclanthology.org/2025.ijcnlp-long.18/),
частичное воспроизведение с другим промптом и моделями.
