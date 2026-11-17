# Позиционная предвзятость LLM-судей

Проект проверяет, сохраняет ли языковая модель выбор лучшего ответа,
если поменять ответы местами. Для этого используются готовые пары
с человеческой разметкой из
[MT-Bench Human Judgments](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments)
(CC BY 4.0). Методика основана на
[Shi et al., 2025](https://aclanthology.org/2025.ijcnlp-long.18/).

Мы оценили 200 пар на 78 вопросов с помощью Qwen3.8 27B, DeepSeek V4.1 Flash
и Gemini 3.8 Flash через OpenRouter. Каждая модель получила пару в двух
порядках, по три раза, при температурах 0,7 и 0. Всего - 7200 оценок.

Считаются четыре показателя:

- **RS** - повторяемость при одном порядке ответов.
- **PC** - сохранение победителя после перестановки.
- **PF** - предпочтение первой или второй позиции.
- **HA** - совпадение с человеческой разметкой.

При T=0,7 Gemini оказался значимо устойчивее Qwen и DeepSeek к перестановке.
Его преимущество по согласию с людьми статистически не установлено.
При T=0 выросли RS и PC Qwen и RS DeepSeek, но смены победителя остались
у всех моделей. Значимого улучшения HA не обнаружено. В сравнениях применена
поправка Holm отдельно к каждой семье из 12 проверок.

Сначала проверили 100 пар, затем добавили ещё 100. План добора зафиксирован
до новых запросов, но само решение о расширении принято после просмотра
результатов. Поэтому анализ исследовательский. Часть вопросов встречается
на обоих этапах. Это частичное воспроизведение статьи.

## Результаты и материалы

- [Первые 100 пар, T=0,7](results/main/README.md).
- [Контроль на тех же парах, T=0](results/temperature/README.md).
- [Новые 100 и общие 200 пар](results/extension-200/overview.md).
- [Отчёт](report/report.pdf) и [его исходник](report/main.tex).
- [Презентация](presentation/slides.pdf), [текст выступления](presentation/speaker-notes.pdf)
  и [исходник](presentation/main.tex).

В результатах сохранены входные данные, настройки запусков, сырые ответы,
таблицы и графики. Их можно пересчитать без ключа и новых обращений к API.

## Установка

Нужен Python 3.11+ и доступ к приватному репозиторию.

```bash
git clone https://github.com/kiriklzz/llm-judge-position-bias.git
cd llm-judge-position-bias
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
```

Проверенные версии для Python 3.14 сохранены в `requirements-lock.txt`.
Все команды ниже выполняются из корня проекта.

## Пересчёт готового эксперимента

```bash
python scripts/analyze_extension.py --snapshot results/extension-200 --output artifacts/recheck-extension
```

Результат появится в `artifacts/recheck-extension/`: сводки JSON,
показатели пар в CSV, таблицы Markdown и графики.

## Новый запуск через API

Создай ключ на [OpenRouter](https://openrouter.ai/settings/keys) и сохрани
его в `api_keys.py` по образцу `api_keys.example.py`:

```python
API_KEYS = {"OPENROUTER_API_KEY": "твой ключ"}
```

Переменная окружения `OPENROUTER_API_KEY` имеет приоритет.
Файл `api_keys.py` исключён из Git.

Пример подготовки 100 пар, запуска и анализа Qwen:

```bash
judgebias prepare --count 100 --output data/pairs.json
judgebias run --config configs/openrouter-qwen.json --output runs/main-qwen
judgebias analyze --run runs/main-qwen --output artifacts/qwen
```

Для короткой проверки добавь к `run` параметр `--max-calls 3`.
Запросы и ответы сохраняются в `runs/main-qwen/judgments.jsonl`.
Для других моделей выбери соответствующий конфиг и отдельную папку.

После остановки повтори команду запуска - завершённые испытания будут
пропущены. Флаг `--retry-errors` разрешает повторить исчерпанные сетевые
ошибки. Невалидные вердикты сохраняются и не перегенерируются.
Для других данных или настроек нужна новая папка запуска.

В конфигурациях Qwen и DeepSeek reasoning отключён, у Gemini используется
`minimal`. Параметры запуска сохраняются вместе с журналом.

## Проверка

Быстрый пример использует одну реальную пару и шесть сохранённых оценок.
Вход - `examples/control/input.json`, эталон - `examples/control/expected.json`.
Команда сверяет выход с эталоном и сохраняет его в `artifacts/control-output.json`.
Ключ API не нужен. Пары входного JSON обрабатываются по размеру файла.


```bash
python scripts/check_example.py
python -m unittest discover -s tests -v
python scripts/count_logic.py
judgebias --help
```

Справка по отдельной команде: `judgebias <команда> --help`.

## Таблицы и графики

Обновление таблиц и графиков по сохранённым сводкам:

```bash
python report/build_tables.py
python presentation/build_figures.py
```
