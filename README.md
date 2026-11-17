# Позиционная предвзятость LLM-судей

Прототип проверяет, меняет ли LLM выбор лучшего ответа после перестановки
ответов местами. Используются реальные пары и человеческие оценки из
[MT-Bench Human Judgments](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments)
(CC-BY-4.0). Метрики RS, PC и PF взяты из
[Shi et al., 2025](https://aclanthology.org/2025.ijcnlp-long.18/).

Эксперимент завершён на 200 парах и 78 вопросах: 2 порядка × 3 повтора ×
3 модели × 2 температуры = 7200 оценок. Конфиги OpenRouter: Qwen3.8 27B,
DeepSeek V4.1 Flash 1017 и Gemini 3.8 Flash. У Gemini используется `minimal`
reasoning; у остальных он отключён.

После первых 100 пар добавлены ещё 100 без повторов. План добора зафиксирован
до новых запросов; решение о расширении принято после просмотра исходных
результатов. Поэтому анализ исследовательский. Новые пары частично относятся
к уже встречавшимся вопросам.

При T=0,7 Gemini значимо устойчивее к перестановке, чем Qwen и DeepSeek,
после поправки Holm на 12 сравнений. Значимого преимущества по согласию
с людьми не установлено. При T=0 значимо выросли RS и PC Qwen и RS DeepSeek,
но зависимость от порядка сохранилась у всех судей. Значимого улучшения
согласия с людьми нет. Каждая семья из 12 проверок корректируется отдельно.

Исходные [основная серия](results/main/README.md) и
[контроль температуры](results/temperature/README.md) сохранены без изменений.
[Расширение до 200 пар](results/extension-200/overview.md) содержит результаты
общей выборки и отдельно новых 100 пар. В комплекте находятся данные, план,
манифесты и сырые журналы; исходные идентификаторы запусков сохранены.
Пересчёт без API и ключа:

```bash
python scripts/analyze_extension.py --snapshot results/extension-200 --output artifacts/recheck-extension
```

Материалы для защиты:

- [Отчёт PDF](report/report.pdf) и [исходник LaTeX](report/main.tex).
- [Презентация PDF](presentation/slides.pdf), [текст выступления](presentation/speaker-notes.pdf)
  и [исходник для Overleaf](presentation/main.tex).

Презентация: 13 слайдов со сквозной нумерацией.

Документы собираются **XeLaTeX**, основной файл в каждой папке - `main.tex`.
Для отдельного текста выступления используется `presentation/notes.tex`.
В Overleaf загружается ZIP с содержимым нужной папки, чтобы `main.tex` был в корне.
Шрифты и графики включены. Таблицы отчёта обновляются командой
`python3 report/build_tables.py`, графики - `python3 presentation/build_figures.py`.

Оформление отчёта адаптировано из
[SPbPU-student-thesis-template](https://github.com/ParkhomenkoV/SPbPU-student-thesis-template)
(Владимир Пархоменко, Павел Дробинцев, Александр Щукин; CC BY 4.0).
Сохранены memoir и исходный размер 14 bp; преамбула сокращена, титульный лист
адаптирован под проект 1.5, Times New Roman заменён свободным Tempora.
Лицензии шаблона и шрифтов находятся рядом с соответствующими файлами.

## Установка

Python 3.11+. Репозиторий приватный: для клонирования нужен доступ.

```bash
git clone https://github.com/kiriklzz/llm-judge-position-bias.git
cd llm-judge-position-bias
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

Версии проверенного окружения Python 3.14 - в `requirements-lock.txt`.
Все дальнейшие команды выполняются из корня проекта.

## Ключ API

Создай ключ на [OpenRouter](https://openrouter.ai/settings/keys), задай ему
лимит расходов и скопируй `api_keys.example.py` в `api_keys.py`:

```python
API_KEYS = {"OPENROUTER_API_KEY": "твой ключ"}
```

Переменная окружения `OPENROUTER_API_KEY` имеет приоритет.
`api_keys.py` исключён из Git.

## Запуск

Подготовь основную выборку и пилот. Загрузчик фиксирует ревизию и хеш датасета,
объединяет человеческие голоса и исключает дубликаты и пустые ответы.
Готовый файл выборки не перезаписывается.

```bash
judgebias prepare --count 100 --output data/pairs.json
judgebias prepare --count 10 --output data/pilot.json
judgebias run --data data/pilot.json --config configs/openrouter-qwen.json --output runs/pilot-json-qwen --max-calls 3
```

Проверь ответы, ошибки и расход токенов в `runs/pilot-json-qwen/judgments.jsonl`.
Чтобы завершить пилот, повтори команду без `--max-calls`. Аналогично проверь
конфиги `openrouter-deepseek.json` и `openrouter-gemini.json` в отдельных папках.
Конфиги моделей нужно подтвердить пилотом перед основным опытом.

Основной запуск и анализ для одной модели:

```bash
judgebias run --config configs/openrouter-qwen.json --output runs/main-qwen
judgebias analyze --run runs/main-qwen --output artifacts/qwen
```

После остановки повтори команду запуска: сохранённые вердикты пропускаются.
Для повторения исчерпанных сетевых ошибок добавь `--retry-errors`.
Некорректные вердикты сохраняются и автоматически не перегенерируются.
Изменение данных или настроек требует новой папки запуска.

Анализ создаёт JSON, CSV, Markdown и графики PNG/SVG. Он включает RS/PC/PF,
согласие с людьми, интервалы bootstrap по вопросам, диагностику и сравнение
способов объединять вердикты. Повторы не считаются независимыми парами.
Это частичное воспроизведение статьи. Исходные серии сохранены в `results/main/` и `results/temperature/`,
а добор и объединённый анализ - в `results/extension-200/`.

## Проверка

```bash
python -m unittest discover -s tests -v
python scripts/count_logic.py
judgebias --help
```

Команды `plan`, `budget` и `compare` показывают план, оценивают расходы
и сравнивают результаты моделей. Параметры доступны через `<команда> --help`.
Прогноз стоимости приблизительный; фактический расход проверяется у провайдера.
