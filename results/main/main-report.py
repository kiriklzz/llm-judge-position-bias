import itertools
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

from judgebias.analysis import inspect_run
from judgebias.accounting import usage_summary
from judgebias.domain import load_pairs
from judgebias.metrics import summarize
from judgebias.statistics import holm_adjust
from judgebias.storage import atomic_json, file_hash, read_json, read_journal

names = ['qwen', 'deepseek', 'gemini']
labels = {'qwen': 'Qwen3.8 27B', 'deepseek': 'DeepSeek V4.1 Flash', 'gemini': 'Gemini 3.8 Flash'}
results = {name: read_json(f'artifacts/main-{name}/summary.json') for name in names}
pilot_ids = {p.pair_id for p in load_pairs(read_json('data/pilot.json'))}
audit = {}
sensitivity = {}
for name in names:
    manifest, pairs, records = inspect_run(f'runs/main-{name}')
    terminal = [r for r in records if r['status'] in {'ok', 'invalid'}]
    assert len(terminal) == 600 and len({r['trial_id'] for r in terminal}) == 600
    valid = {(r['pair_id'], r['repeat'], r['order']): r for r in terminal if r['status'] == 'ok'}
    queries = defaultdict(list)
    for r in valid.values():
        queries[(r['pair_id'], r['order'])].append(r['choice'])
    rs = mean(max(Counter(v).values()) / 3 for v in queries.values() if len(v) == 3)
    consistent = primacy = recency = 0
    for pair in pairs:
        for repeat in range(3):
            a = valid.get((pair.pair_id, repeat, 'AB'))
            b = valid.get((pair.pair_id, repeat, 'BA'))
            if not a or not b:
                continue
            left = {'A': 'a', 'B': 'b', 'TIE': 'tie'}[a['choice']]
            right = {'A': 'b', 'B': 'a', 'TIE': 'tie'}[b['choice']]
            if left == right:
                consistent += 1
            elif {a['choice'], b['choice']} <= {'A', 'TIE'}:
                primacy += 1
            else:
                recency += 1
    series = consistent + primacy + recency
    summary = results[name]['summary']
    assert abs(rs - summary['RS']) < 1e-10
    assert abs(consistent / series - summary['PC']) < 1e-10
    assert abs((recency - primacy) / series - summary['PF']) < 1e-10
    assert len(terminal) == summary['counts']['terminal']
    audit[name] = {'independent_metric_check': 'passed', 'terminal': len(terminal),
                   'valid': len(valid), 'journal_sha256': file_hash(f'runs/main-{name}/judgments.jsonl'),
                   'manifest_sha256': file_hash(f'runs/main-{name}/manifest.json')}
    remaining = [p for p in pairs if p.pair_id not in pilot_ids]
    filtered = [r for r in records if r['pair_id'] not in pilot_ids]
    assert len(remaining) == 90
    sensitivity[name] = summarize(remaining, filtered, 3)['summary']

comparisons = [read_json(f'artifacts/main-{a}-vs-{b}.json') for a, b in itertools.combinations(names, 2)]
family = []
for comparison in comparisons:
    for test in comparison['tests']:
        family.append({'left': comparison['left'], 'right': comparison['right'], **test})
assert len(family) == 12
for test, adjusted in zip(family, holm_adjust([t['p_value'] for t in family])):
    test['p_value_holm_all_12'] = adjusted
cost = sum(results[n]['usage']['reported_cost_usd'] or 0 for n in names)
all_cost = sum(usage_summary(read_journal(p))['reported_cost_usd'] or 0
               for p in Path('runs').glob('*/judgments.jsonl'))
limitations = [
    'Частичное воспроизведение: 100 пар, 59 вопросов, собственный JSON-промпт и три повтора.',
    'Gemini использует обязательный minimal reasoning, у Qwen и DeepSeek reasoning отключён.',
    'Провайдеры, размеры моделей и квантование различаются; опыт не выделяет влияние только архитектуры.',
    'Публичный MT-Bench мог входить в обучение моделей; исключить это нельзя.',
    '10 пилотных пар входят в основную выборку; дополнительная таблица исключает их.',
    'Согласие с людьми рассчитано только для 89 пар с единственной человеческой меткой; TIE — отдельный класс.',
    'Невалидные вердикты сохраняются и исключаются из метрик по явно указанным знаменателям.',
    'PF около нуля может означать баланс противоположных направлений, а не отсутствие смещения.',
    'Парные эффекты имеют одинаковый вес вопросов и не обязаны совпадать с разностью агрегированных процентов.',
    'Проверки исследовательские; отсутствие значимости не устанавливает эквивалентность моделей.',
    'Записанная стоимость не учитывает возможные списания за запросы без сохранённого usage; кабинет провайдера — источник итогового счёта.'
]
overview = {'created_at': datetime.now(timezone.utc).isoformat(), 'pairs': 100, 'questions': 59,
            'terminal_judgments': 1800, 'main_cost_usd': cost, 'all_recorded_cost_usd': all_cost,
            'models': results, 'audit': audit, 'sensitivity_without_pilot': sensitivity,
            'paired_comparisons': family, 'multiple_testing_family': '12 tests: 3 model pairs × 4 metrics',
            'limitations': limitations}
atomic_json('artifacts/main-overview.json', overview)
lines = ['# Основной эксперимент: 100 пар, 1800 оценок', '',
         '| Модель | RS | PC | PF | Согласие с людьми | Ничьи | Невалидные | USD |',
         '|---|---:|---:|---:|---:|---:|---:|---:|']
for name in names:
    d = results[name]; s = d['summary']
    lines.append(f"| {labels[name]} | {s['RS']:.1%} | {s['PC']:.1%} | {s['PF']:+.3f} | {s['human_agreement']:.1%} | {s['tie_rate']:.1%} | {s['counts']['invalid']} | {d['usage']['reported_cost_usd']:.5f} |")
lines += ['', f'Стоимость основного опыта по журналам: **${cost:.5f}**. С учётом всех проб: **${all_cost:.5f}**.',
          '', '## 95% интервалы: bootstrap по вопросам', '',
          '| Модель | RS | PC | PF | Согласие с людьми |', '|---|---|---|---|---|']
for name in names:
    intervals = results[name]['confidence_intervals']
    cells = [f"[{intervals[m]['low']:.3f}; {intervals[m]['high']:.3f}]" for m in ['RS', 'PC', 'PF', 'human_agreement']]
    lines.append('| ' + labels[name] + ' | ' + ' | '.join(cells) + ' |')
lines += ['', '## Парные сравнения', '', 'Holm применяется ко всем 12 проверкам. Эффект — left minus right, с одинаковым весом вопросов.', '',
          '| Left | Right | Метрика | Эффект | 95% CI | p Holm (12) |', '|---|---|---|---:|---|---:|']
for t in family:
    lines.append(f"| {t['left']} | {t['right']} | {t['metric']} | {t['effect']:+.4f} | [{t['low']:.4f}; {t['high']:.4f}] | {t['p_value_holm_all_12']:.4f} |")
lines += ['', '## Без пилотных пар: 90 пар', '', '| Модель | RS | PC | PF | Согласие с людьми |', '|---|---:|---:|---:|---:|']
for name in names:
    s = sensitivity[name]
    lines.append(f"| {labels[name]} | {s['RS']:.1%} | {s['PC']:.1%} | {s['PF']:+.3f} | {s['human_agreement']:.1%} |")
lines += ['', '## Верификация и ограничения', '', 'Независимый пересчёт RS/PC/PF по исходным вердиктам совпал с результатами модулей для всех моделей.', '']
lines += ['- ' + limit for limit in limitations]
lines += ['', 'Источники: [MT-Bench human](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments), [Shi et al., 2025](https://aclanthology.org/2025.ijcnlp-long.18/).', '',
          'Подробные отчёты, CSV и графики: `main-qwen/`, `main-deepseek/`, `main-gemini/`. Все исходные запросы и вердикты: `runs/main-*/judgments.jsonl`.', '']
Path('artifacts/main-overview.md').write_text('\n'.join(lines), encoding='utf-8')
print('Independent audit passed for all models; combined report saved')
print('Main cost:', cost, 'all probes:', all_cost)

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

fig, axes = plt.subplots(2, 3, figsize=(12, 7), layout='constrained')
metrics = [('RS', 'Repetition stability'), ('PC', 'Position consistency'),
           ('human_agreement', 'Human agreement'), ('PF', 'Preference fairness'),
           ('tie_rate', 'Tie rate'), ('cost', 'Recorded cost (USD)')]
colors = ['#2563eb', '#16a34a', '#9333ea']
for ax, (metric, title) in zip(axes.flat, metrics):
    for i, name in enumerate(names):
        d = results[name]
        estimate = d['usage']['reported_cost_usd'] if metric == 'cost' else d['summary'][metric]
        if metric in d['confidence_intervals']:
            ci = d['confidence_intervals'][metric]
            if ci['low'] is not None:
                ax.vlines(i, ci['low'], ci['high'], color=colors[i], linewidth=2)
        ax.plot(i, estimate, 'o', color=colors[i], markersize=7)
    ax.set_xticks(range(3), ['Qwen 3.8\n27B', 'DeepSeek\nV4.1 Flash', 'Gemini 3.8\nminimal reasoning'])
    ax.set_xlim(-.5, 2.5)
    ax.set_title(title)
    ax.grid(axis='y', alpha=.2)
    if metric == 'PF':
        ax.set_ylim(-1.05, 1.05)
        ax.axhline(0, color='gray', linewidth=.8)
    elif metric != 'cost':
        ax.set_ylim(-.03, 1.03)
    else:
        ax.set_ylim(bottom=0)
fig.suptitle('MT-Bench human: 100 pairs / 59 questions / 3 repeats\n95% question-cluster bootstrap intervals')
fig.savefig('artifacts/main-comparison.png', dpi=250)
fig.savefig('artifacts/main-comparison.svg')
plt.close(fig)
print('Combined PNG/SVG saved')
