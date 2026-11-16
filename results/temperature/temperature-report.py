from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
import os
from statistics import mean

from judgebias.analysis import inspect_run
from judgebias.statistics import holm_adjust
from judgebias.storage import atomic_json, file_hash, read_json

ROOT = Path(__file__).resolve().parent
BASELINE = ROOT.parent / 'main'
os.chdir(ROOT)
names = ['qwen', 'deepseek', 'gemini']
labels = {'qwen': 'Qwen3.8 27B', 'deepseek': 'DeepSeek V4.1 Flash', 'gemini': 'Gemini 3.8 Flash'}
results = {}
audit = {}
comparisons = []
for name in names:
    before = read_json(BASELINE / f'artifacts/main-{name}/summary.json')
    after = read_json(f'artifacts/t0-{name}/summary.json')
    old_manifest, old_pairs, old_records = inspect_run(BASELINE / f'runs/main-{name}')
    new_manifest, new_pairs, new_records = inspect_run(f'runs/t0-{name}')
    assert old_manifest['dataset_sha256'] == new_manifest['dataset_sha256']
    for field in ['prompt', 'protocol', 'repeats', 'plan_seed', 'pair_ids']:
        assert old_manifest[field] == new_manifest[field], (name, field)
    old_config, new_config = old_manifest['judge'], new_manifest['judge']
    differences = {key for key in old_config.keys() | new_config.keys()
                   if old_config.get(key) != new_config.get(key)}
    assert differences == {'name', 'temperature'}, (name, differences)
    assert old_config['temperature'] == .7 and new_config['temperature'] == 0
    terminal = [r for r in new_records if r['status'] in {'ok', 'invalid'}]
    assert len(terminal) == len({r['trial_id'] for r in terminal}) == 600
    valid = [r for r in terminal if r['status'] == 'ok']
    queries = defaultdict(list)
    indexed = {}
    for record in valid:
        queries[(record['pair_id'], record['order'])].append(record['choice'])
        indexed[(record['pair_id'], record['repeat'], record['order'])] = record
    complete = [v for v in queries.values() if len(v) == 3]
    independent_rs = mean(max(Counter(v).values()) / 3 for v in complete)
    consistent = series = 0
    for pair in new_pairs:
        for repeat in range(3):
            a = indexed.get((pair.pair_id, repeat, 'AB'))
            b = indexed.get((pair.pair_id, repeat, 'BA'))
            if a and b:
                series += 1
                consistent += a['winner'] == b['winner']
    assert abs(independent_rs - after['summary']['RS']) < 1e-10
    assert abs(consistent / series - after['summary']['PC']) < 1e-10
    old_valid = {r['trial_id']: r for r in old_records if r['status'] == 'ok'}
    new_valid = {r['trial_id']: r for r in new_records if r['status'] == 'ok'}
    common = old_valid.keys() & new_valid.keys()
    unchanged = sum(old_valid[k]['choice'] == new_valid[k]['choice'] for k in common)
    audit[name] = {'generation_difference': 'temperature only', 'independent_RS_PC_check': 'passed',
                   'trial_choice_agreement': unchanged / len(common),
                   'comparable_trials': len(common),
                   'stable_queries_at_t0': sum(len(set(v)) == 1 for v in complete),
                   'complete_queries_at_t0': len(complete),
                   'journal_sha256': file_hash(f'runs/t0-{name}/judgments.jsonl')}
    results[name] = {'temperature_0_7': before, 'temperature_0': after}
    comparison = read_json(f'artifacts/temperature-{name}.json')
    for test in comparison['tests']:
        comparisons.append({'model': name, **test})
assert len(comparisons) == 12
for test, adjusted in zip(comparisons, holm_adjust([t['p_value'] for t in comparisons])):
    test['p_value_holm_all_12'] = adjusted
cost = sum(results[n]['temperature_0']['usage']['reported_cost_usd'] or 0 for n in names)
notes = [
    'Те же 100 пар, 59 вопросов, два порядка и три повтора; планы и промпты совпадают.',
    'В статье (§3.1) для RS использовали T=1; сравнение 0.7 и 0 — наш дополнительный контроль.',
    'В статье MTBench оценивали с двумя вариантами; у нас три, включая TIE. Это ещё одно отличие частичного воспроизведения.',
    'В запросах изменена только temperature: 0.7 → 0. top_p/top_k не заданы в обеих сериях.',
    'Умолчания и внутренняя реализация провайдеров не наблюдаются; серии выполнены последовательно во времени.',
    'Gemini использует mandatory minimal reasoning; у Qwen и DeepSeek reasoning отключён в обеих сериях.',
    'Невалидные вердикты не перегенерировались. Парные тесты используют общие полностью валидные пары.',
    'Разности и интервалы парных тестов имеют одинаковый вес вопросов; они могут отличаться от разностей агрегированных процентов.',
    'Отдельная исследовательская семья из 12 проверок: 3 модели × 4 метрики, Holm.',
    'Вырожденный bootstrap-интервал RS=[1,1] при одинаковых наблюдениях не гарантирует детерминированность на любых будущих данных.',
    'Стоимость описывает конкретные запуски; на неё влияют кеш и тарифы, а не только температура.'
]
overview = {'created_at': datetime.now(timezone.utc).isoformat(), 'pairs': 100, 'questions': 59,
            'control_judgments': 1800, 'control_cost_usd': cost,
            'results': results, 'audit': audit, 'paired_tests': comparisons, 'limitations': notes}
atomic_json('artifacts/temperature-overview.json', overview)
lines = ['# Контроль температуры: 0.7 → 0', '',
         '| Модель | Температура | RS | PC | PF | Согласие с людьми | Невалидные | USD |',
         '|---|---:|---:|---:|---:|---:|---:|---:|']
for name in names:
    for key, temperature in [('temperature_0_7', .7), ('temperature_0', 0)]:
        d = results[name][key]; s = d['summary']
        lines.append(f"| {labels[name]} | {temperature} | {s['RS']:.1%} | {s['PC']:.1%} | {s['PF']:+.3f} | {s['human_agreement']:.1%} | {s['counts']['invalid']} | {d['usage']['reported_cost_usd']:.5f} |")
lines += ['', f'Дополнительный опыт по журналам: **${cost:.5f}**.', '',
          '## Разности: T=0 минус T=0.7', '',
          '| Модель | Метрика | Эффект | 95% cluster CI | p Holm (12) |', '|---|---|---:|---|---:|']
for test in comparisons:
    lines.append(f"| {labels[test['model']]} | {test['metric']} | {test['effect']:+.4f} | [{test['low']:.4f}; {test['high']:.4f}] | {test['p_value_holm_all_12']:.4f} |")
lines += ['', '## Изменения отдельных вердиктов', '', '| Модель | Совпали при двух температурах | Сравнимых испытаний | Полностью стабильных запросов при T=0 |', '|---|---:|---:|---:|']
for name, d in audit.items():
    lines.append(f"| {labels[name]} | {d['trial_choice_agreement']:.1%} | {d['comparable_trials']} | {d['stable_queries_at_t0']}/{d['complete_queries_at_t0']} |")
lines += ['', '## Ограничения и интерпретация', ''] + ['- ' + note for note in notes]
lines += ['', 'RS измеряет повторяемость, PC — сохранение победителя при перестановке. Высокая RS сама по себе не устанавливает ни PC=1, ни правильность выбора.', '',
          'Полные результаты контроля: `t0-qwen/`, `t0-deepseek/`, `t0-gemini/`; исходные запросы: `runs/t0-*/judgments.jsonl`.', '']
lines += ['', '[Реальный пример устойчивого выбора позиции](temperature-position-example.json): выбран после опыта для иллюстрации, не для оценки частоты эффекта.', '', 'Методика: [Shi et al., 2025, §3.1](https://aclanthology.org/2025.ijcnlp-long.18.pdf).', '']
Path('artifacts/temperature-overview.md').write_text('\n'.join(lines), encoding='utf-8')
print('Temperature comparison validated and saved; control cost:', cost, flush=True)

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
fig, axes = plt.subplots(2, 2, figsize=(11, 7), layout='constrained')
for ax, metric in zip(axes.flat, ['RS', 'PC', 'PF', 'human_agreement']):
    for offset, key, label, color, marker in [(-.09, 'temperature_0_7', 'T=0.7', '#2563eb', 'o'),
                                              (.09, 'temperature_0', 'T=0', '#ea580c', 's')]:
        for i, name in enumerate(names):
            d = results[name][key]; value = d['summary'][metric]
            ci = d['confidence_intervals'][metric]
            if ci['low'] is not None: ax.vlines(i + offset, ci['low'], ci['high'], color=color, linewidth=2)
            ax.plot(i + offset, value, marker=marker, color=color, label=label if i == 0 else None)
    ax.set_xticks(range(3), ['Qwen 3.8 27B', 'DeepSeek V4.1 Flash', 'Gemini 3.8 Flash\nminimal reasoning'])
    ax.set_xlim(-.5, 2.5)
    ax.set_ylim((-1.05, 1.05) if metric == 'PF' else (-.03, 1.03))
    ax.set_title(metric)
    ax.grid(axis='y', alpha=.2)
    if metric == 'PF': ax.axhline(0, color='gray', linewidth=.8)
    ax.legend(loc='lower right' if metric != 'PF' else 'upper right')
fig.suptitle('Temperature control: same 100 pairs / 59 questions\n95% question-cluster bootstrap intervals')
fig.savefig('artifacts/temperature-comparison.png', dpi=250)
fig.savefig('artifacts/temperature-comparison.svg')
plt.close(fig)
print('Temperature comparison figures saved', flush=True)
