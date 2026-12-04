# Позиционная предвзятость LLM-судей

## Курс и цель проекта

Курс «Методы принятия решений» (МПР), СПбПУ, практический проект 1.5.
Мы проверяем, сохраняет ли LLM-судья выбранный ответ после перестановки
и как меняются его решения при разных запрошенных температурах.
Отдельно измеряем повторяемость и согласие с людьми. Используем готовые
пары ответов с человеческой разметкой из
[MT-Bench Human Judgments](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments)
(CC BY 4.0). Методика основана на
[Shi et al., 2025](https://aclanthology.org/2025.ijcnlp-long.18/).

Мы оценили 200 пар на 78 вопросов с помощью Qwen3.8 27B, DeepSeek V4.1 Flash,
Gemini 3.8 Flash и Llama-3.1-8B Instruct через OpenRouter. Каждая модель получила
пару в двух порядках, по три раза, при температурах 0, 0,7 и 1.
Всего - 14400 оценок. Llama взята из эксперимента Shi.

Программа считает четыре показателя:

- **RS** - повторяемость при одном порядке ответов.
- **PC** - сохранение победителя после перестановки.
- **PF** - предпочтение первой или второй позиции.
- **HA** - совпадение с человеческой разметкой.

При T=0,7 Gemini оказался значимо устойчивее Qwen и DeepSeek к перестановке.
Значимого преимущества по согласию с людьми над этими двумя судьями не обнаружено.
У Llama PC составляет 41,5-44,7%, HA - 50,5-52,2% при трёх температурах;
оба показателя значимо ниже, чем у остальных судей. При T=0 её RS достигает
91,8%, однако PC остаётся 41,5%. Повторяемость не гарантирует устойчивости
к перестановке или согласия с людьми.

При T=1 Qwen использует DeepInfra FP8 вместо прежнего BF16: старый маршрут
стал недоступен. В этом сравнении эффект температуры не отделён от смены
численного формата.

При каждой температуре сравниваем шесть пар судей по четырём метрикам.
Поправка Холма применяется к 24 проверкам. При сравнении двух температур
проверяем четыре метрики у четырёх судей, с поправкой на 16 проверок.
Планы запусков и общего анализа сохранены рядом с результатами.

Сначала проверили 100 пар, затем добавили ещё 100. План добора зафиксирован
до новых запросов. Решение расширить выборку приняли после просмотра
первых результатов, поэтому анализ носит исследовательский характер. Часть вопросов встречается
на обоих этапах. Это частичное воспроизведение статьи.

## Результаты и материалы

- [Первые 100 пар, T=0,7](results/main/README.md).
- [Контроль на тех же парах, T=0](results/temperature/README.md).
- [Новые 100 и общие 200 пар](results/extension-200/overview.md).
- [Исходные журналы и планы серий (архив)](results/t1-control/overview.md).
- [Все пары судей и температур](results/all-model-comparison/overview.md).
- [Отчёт](report/report.pdf) и [его исходник](report/main.tex).
- [Презентация](presentation/slides.pdf) и [исходник](presentation/main.tex).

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

Сравнение трёх температур пересчитывается без API:

```bash
python scripts/compare_all_models.py --snapshot results/t1-control --output artifacts/recheck-all-models
```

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

Чтобы продолжить остановленный запуск, повтори команду: программа пропустит
завершённые испытания. Флаг `--retry-errors` повторяет запросы, для которых
закончились автоматические попытки после сетевых ошибок. Невалидные вердикты сохраняются и не перегенерируются.
Для других данных или настроек нужна новая папка запуска.

В конфигурациях Qwen и DeepSeek reasoning отключён, у Gemini используется
`minimal`. Параметры запуска сохраняются вместе с журналом.

## Проверка

Быстрый пример использует одну реальную пару и шесть сохранённых оценок.
Вход - `examples/control/input.json`, эталон - `examples/control/expected.json`.
Команда сверяет выход с эталоном и сохраняет его в `artifacts/control-output.json`.
Ключ API не нужен. Число пар определяется содержимым входного JSON.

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

## Авторство

Основной автор и разработчик - **Кирилл Забродин**, студент СПбПУ,
группа 5140903/50401 ([kiriklzz](https://github.com/kiriklzz)).
Руководитель и соавтор проекта - **Пархоменко Владимир Андреевич**,
старший преподаватель СПбПУ.

## Входные данные и связь с базовой статьёй

Базовая работа: Shi et al., *Judging the Judges: A Systematic Study of Position
Bias in LLM-as-a-Judge*, 2025 ([статья](https://aclanthology.org/2025.ijcnlp-long.18/),
[полный текст](https://aclanthology.org/2025.ijcnlp-long.18.pdf)).
В статье исследуются попарное и списочное сравнение на MTBench и DevBench.
Мы воспроизводим часть эксперимента: попарное сравнение на MT-Bench Human
Judgments. Используем свою выборку и инструкцию судьям.

Исходный набор: [LMSYS MT-Bench Human Judgments](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments).
Загрузчик берёт раздел с человеческой разметкой (`human`) из версии
`f7d2896d2cc5d80f8b55c2bbc722613555233c25`:
[Parquet-файл](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments/resolve/f7d2896d2cc5d80f8b55c2bbc722613555233c25/data/human-00000-of-00001-25f4910818759289.parquet).
Он содержит вопросы, ответы двух моделей и отдельные человеческие голоса.
Загрузчик оставляет первый ход диалога, объединяет голоса для одинаковых пар
и проверяет контрольную сумму исходного файла.

| Файл | Содержимое и назначение |
|---|---|
| [results/t1-control/dataset.json](results/t1-control/dataset.json) | Общая выборка из 200 пар на 78 вопросов; источник, версия, способ отбора, тексты ответов и человеческие метки. |
| [results/main/runs/main-qwen/dataset.json](results/main/runs/main-qwen/dataset.json) | Первые 100 пар; тот же набор использован для других судей основной серии. |
| [configs/openrouter-qwen.json](configs/openrouter-qwen.json) | Настройки нового запуска: модель, параметры генерации и путь к набору данных. |

У каждой пары есть `pair_id`, `question_id`, `question`, `answer_a`,
`answer_b`, названия моделей-авторов и человеческие голоса. Поле `human_winner`
содержит `a`, `b`, `tie` или `null`, если итоговая метка неоднозначна.
Судья получает вопрос и два ответа. Человеческую метку программа использует
только при расчёте HA.

## Тестовый набор и авторские примеры

| Вход | Эталонный выход | Что проверяем |
|---|---|---|
| [examples/control/input.json](examples/control/input.json) | [examples/control/expected.json](examples/control/expected.json) | Одна пара из используемого в базовой статье набора MT-Bench и шесть сохранённых вердиктов нашего Qwen. Ожидаемые RS=1, PC=0, PF=1, HA=0 рассчитаны для этих вердиктов. |
| [examples/authored/input.json](examples/authored/input.json) | [examples/authored/expected.json](examples/authored/expected.json) | Две учебные пары с вручную заданными вердиктами: устойчивый победитель и выбор первой позиции. Ожидаемые RS=1, PC=0,5, PF=-0,5, HA=0,75. |

Первый пример содержит реальные тексты и вердикты из нашего запуска.
Его эталон рассчитан для проверки программы. Результаты Shi приведены
в таблицах базовой статьи; при другой инструкции и составе судей численные
значения могут отличаться.

Второй пример составлен для проверки расчётов и не входит в эксперимент.
В полях человеческих голосов записаны вручную заданные эталонные метки.

Запуск обоих примеров без сети и ключей:

```bash
python scripts/check_example.py
python scripts/check_example.py --input examples/authored/input.json --expected examples/authored/expected.json --output artifacts/authored-output.json
```

## Выходные файлы

Журналы и сводки нашего эксперимента находятся в [results/](results/).
На них можно ссылаться в статье и использовать их для пересчёта результатов.
Результаты авторов базовой работы опубликованы в её таблицах.

| Файл | Содержимое |
|---|---|
| [results/main/runs/main-qwen/manifest.json](results/main/runs/main-qwen/manifest.json) | Модель, настройки, промпт, число повторов и контрольная сумма входа. |
| [results/main/runs/main-qwen/judgments.jsonl](results/main/runs/main-qwen/judgments.jsonl) | По одной записи на попытку: пара, порядок, повтор, сообщения, исходный ответ API и разобранный вердикт; ошибки также сохраняются. |
| [results/all-model-comparison/overview.json](results/all-model-comparison/overview.json) | Метрики четырёх судей при трёх температурах и статистические сравнения. |
| [results/all-model-comparison/comparisons.csv](results/all-model-comparison/comparisons.csv) | Таблица сравнений для дальнейшей обработки. |
| [results/all-model-comparison/overview.md](results/all-model-comparison/overview.md) | Читаемая сводка результатов. |

В журнале `choice` содержит A/B/TIE, а `winner` - выбранный исходный ответ
`a`/`b`/`tie` с учётом перестановки. Например, выбор A в обоих порядках означает
смену победителя: сначала выбран первый исходный ответ, после перестановки - второй.

PC показывает, как часто судья выбирает один и тот же исходный ответ
или объявляет ничью в обоих порядках. Доля устойчивых побед учитывает только
выбор одного исходного ответа в обоих порядках. Обе доли считаются от общего
числа сравнений с двумя валидными вердиктами.

## Комментарии и основные модули

В начале модулей описано их назначение. Комментарии поясняют проверку данных,
учёт перестановки и сохранение результатов. Основные модули:

- [dataset.py](src/judgebias/dataset.py): загрузка, проверка источника и объединение человеческих голосов.
- [protocol.py](src/judgebias/protocol.py): инструкция, перестановка ответов и разбор вердикта.
- [runner.py](src/judgebias/runner.py): план испытаний, вызовы API и возобновление запуска.
- [metrics.py](src/judgebias/metrics.py): RS, PC, PF и согласие с людьми.
- [statistics.py](src/judgebias/statistics.py): интервалы и сравнения с группировкой по вопросам.
- [storage.py](src/judgebias/storage.py): сохранение JSON/JSONL, контрольные суммы и блокировка запуска.

## Лицензия

Код проекта распространяется по [лицензии MIT](LICENSE).
Для MT-Bench и подготовленных из него входных файлов действует
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Шаблоны и шрифты распространяются по своим лицензиям, которые сохранены
рядом с файлами.
