# Позиционная предвзятость LLM-судей

Прототип проверяет, меняет ли LLM выбор лучшего ответа после перестановки
ответов местами. Используются реальные пары и человеческие оценки из
[MT-Bench Human Judgments](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments)
(CC-BY-4.0). Метрики RS, PC и PF взяты из
[Shi et al., 2025](https://aclanthology.org/2025.ijcnlp-long.18/).

План: 100 пар первого хода × 2 порядка × 3 повтора × 3 модели = 1800 оценок.
Конфиги OpenRouter: Qwen3.8 27B, DeepSeek V4.1 Flash 1017 и Gemini 3.8 Flash.
Gemini требует reasoning и использует уровень `minimal`; у двух остальных он отключён.
Пилот на 10 парах завершён: 180 валидных оценок на трёх моделях.
Основной опыт на 100 парах завершён: 1800 оценок, из них 1799 валидных.
Один ответ Gemini обрезан по лимиту токенов и учтён как невалидный.
Все три конфига запрашивают JSON-ответ; исходные вердикты сохраняются без исправлений.

[Основная серия](results/main/README.md) и [контроль температуры](results/temperature/README.md)
включают входы, сырые вердикты, таблицы и графики. Анализ обоих комплектов
запускается без ключа и расходов на API.

Контроль при T=0 завершён: ещё 1800 валидных оценок на тех же парах.
Всего в двух сериях 3600 оценок, из них 3599 валидных.
После Holm по 12 проверкам значим рост RS Qwen (`p_adj=0,006`);
зависимость от порядка сохраняется у всех судей.

Материалы для защиты:

- [Отчёт PDF](report/report.pdf) и [исходники LaTeX](report/README.md).
- [Презентация PDF](presentation/slides.pdf), [текст выступления](presentation/speaker-notes.pdf)
  и [исходники для Overleaf](presentation/README.md).

Презентация: 9 основных слайдов и 4 резервных.

## Установка

Python 3.11+. Репозиторий приватный: для клонирования нужен доступ.

```bash
git clone https://github.com/kiriklzz/llm-judge-position-bias.git
cd llm-judge-position-bias
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

Версии проверенного окружения Python 3.14 — в `requirements-lock.txt`.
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
Это частичное воспроизведение статьи. Результаты обеих завершённых серий
сохранены в `results/main/` и `results/temperature/`.

## Проверка

```bash
python -m unittest discover -s tests -v
python scripts/count_logic.py
judgebias --help
```

Команды `plan`, `budget` и `compare` показывают план, оценивают расходы
и сравнивают результаты моделей. Параметры доступны через `<команда> --help`.
Прогноз стоимости приблизительный; фактический расход проверяется у провайдера.
