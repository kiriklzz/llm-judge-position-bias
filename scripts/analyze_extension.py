"""Analyze verified original/new journals without rewriting their manifests or run IDs."""

import argparse
import csv
import itertools
import os
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/judgebias-extension-mpl")

from judgebias.accounting import usage_summary
from judgebias.analysis import inspect_run
from judgebias.domain import load_pairs
from judgebias.metrics import summarize
from judgebias.mitigation import mitigation_analysis
from judgebias.statistics import cluster_bootstrap, holm_adjust, paired_comparison
from judgebias.storage import atomic_json, file_hash, fingerprint, read_json

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "artifacts/extension-200"
SNAPSHOT = OUTPUT
NAMES = ("qwen", "deepseek", "gemini")
LABELS = {"qwen": "Qwen3.8 27B", "deepseek": "DeepSeek V4.1 Flash", "gemini": "Gemini 3.8 Flash"}
METRICS = ("RS", "PC", "PF", "human_agreement")


def corrected(tests):
    assert len(tests) == 12
    for test, adjusted in zip(tests, holm_adjust([test["p_value"] for test in tests])):
        test["p_value_holm_all_12"] = adjusted
    return tests


def dataset_path(path):
    saved = SNAPSHOT / path
    return saved if saved.exists() else ROOT / path


def collect():
    if (SNAPSHOT / "sha256.json").exists():
        for path, expected in read_json(SNAPSHOT / "sha256.json").items():
            assert file_hash(SNAPSHOT / path) == expected, path
    plan = read_json(SNAPSHOT / "plan.json")
    for path, field in [("data/extension-100.json", "additional_dataset_sha256"),
                        ("data/combined-200.json", "pooled_dataset_sha256")]:
        assert fingerprint(read_json(dataset_path(path))) == plan[field], path
    for path, expected in {**plan["original_file_sha256"], **plan["config_sha256"]}.items():
        assert file_hash(ROOT / path) == expected, path
    batches = {}
    for condition in ("main", "t0"):
        for name in NAMES:
            old_dir = ROOT / (f"results/main/runs/main-{name}" if condition == "main"
                              else f"results/temperature/runs/t0-{name}")
            new_dir = SNAPSHOT / f"runs/extension-{condition}-{name}"
            if not new_dir.exists():
                new_dir = ROOT / f"runs/extension-{condition}-{name}"
            old, old_pairs, old_records = inspect_run(old_dir)
            new, new_pairs, new_records = inspect_run(new_dir)
            assert new["dataset_sha256"] == plan["additional_dataset_sha256"]
            for field in ("judge", "prompt", "protocol", "repeats", "plan_seed"):
                assert old[field] == new[field], (name, condition, field)
            assert not {p.pair_id for p in old_pairs} & {p.pair_id for p in new_pairs}
            terminal = [r for r in new_records if r["status"] in {"ok", "invalid"}]
            if len(terminal) != 600:
                raise ValueError(f"Incomplete new run {condition}-{name}: {len(terminal)}/600")
            sources = [{"path": str(path.relative_to(ROOT)), "run_id": manifest["run_id"],
                        "journal_sha256": file_hash(path / "judgments.jsonl")}
                       for path, manifest in [(old_dir, old), (new_dir, new)]]
            batches[(condition, name)] = (new, new_records, old_records, sources)
    return plan, batches


def analyze_view(view, document, batches):
    pairs = load_pairs(document)
    results = {condition: {} for condition in ("main", "t0")}
    for condition in results:
        for name in NAMES:
            manifest, new, old, sources = batches[(condition, name)]
            records = new if view == "additional" else old + new
            source_runs = sources[-1:] if view == "additional" else sources
            result = summarize(pairs, records, manifest["repeats"])
            assert result["summary"]["counts"]["terminal"] == len(pairs) * 6
            result.update(judge=manifest["judge"], source_runs=source_runs,
                          dataset_sha256=fingerprint(document), repeats=3,
                          usage=usage_summary(records),
                          inference={"unit": "question cluster", "samples": 2000, "seed": 42,
                                     "interval": "95% percentile bootstrap"})
            result["run_id"] = fingerprint({"view": view, "sources": source_runs,
                                             "dataset_sha256": result["dataset_sha256"]})
            result["confidence_intervals"] = cluster_bootstrap(result["pairs"], samples=2000, seed=42)
            result["provisional"] = False
            out = OUTPUT / view / f"{condition}-{name}"
            out.mkdir(parents=True, exist_ok=True)
            atomic_json(out / "summary.json", result)
            with (out / "pairs.csv").open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(result["pairs"][0]))
                writer.writeheader()
                writer.writerows(result["pairs"])
            results[condition][name] = result
    model_tests = []
    for left, right in itertools.combinations(NAMES, 2):
        for metric in METRICS:
            test = paired_comparison(results["main"][left]["pairs"],
                                     results["main"][right]["pairs"], metric, samples=2000, seed=42)
            model_tests.append({"left": left, "right": right, **test})
    temperature_tests = []
    for name in NAMES:
        for metric in METRICS:
            test = paired_comparison(results["t0"][name]["pairs"],
                                     results["main"][name]["pairs"], metric, samples=2000, seed=42)
            temperature_tests.append({"model": name, **test})
    return {"pairs": len(pairs), "questions": len({p.question_id for p in pairs}),
            "human_eligible_pairs": sum(p.human_winner is not None for p in pairs),
            "human_tie_pairs": sum(p.human_winner == "tie" for p in pairs),
            "results": results, "model_tests": corrected(model_tests),
            "temperature_tests": corrected(temperature_tests)}


def tables(view):
    lines = ["| Модель | T | RS | PC | PF | Согласие с людьми | Невалидные |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for name in NAMES:
        for condition, temperature in [("main", "0,7"), ("t0", "0")]:
            s = view["results"][condition][name]["summary"]
            lines.append(f"| {LABELS[name]} | {temperature} | {s['RS']:.1%} | {s['PC']:.1%} | "
                         f"{s['PF']:+.3f} | {s['human_agreement']:.1%} | {s['counts']['invalid']} |")
    return lines


def test_table(tests, temperature=False):
    lines = ["| Сравнение | Метрика | Эффект | 95% CI | p Holm (12) |",
             "|---|---|---:|---|---:|"]
    for test in tests:
        label = LABELS[test["model"]] if temperature else f"{LABELS[test['left']]} / {LABELS[test['right']]}"
        lines.append(f"| {label} | {test['metric']} | {test['effect']:+.4f} | "
                     f"[{test['low']:.4f}; {test['high']:.4f}] | {test['p_value_holm_all_12']:.4f} |")
    return lines


def plot(view, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), layout="constrained")
    for ax, metric in zip(axes.flat, METRICS):
        for condition, offset, color, label in [("main", -.08, "#2563eb", "T=0.7"),
                                                ("t0", .08, "#d97706", "T=0")]:
            for i, name in enumerate(NAMES):
                result = view["results"][condition][name]
                ci = result["confidence_intervals"][metric]
                ax.vlines(i + offset, ci["low"], ci["high"], color=color, linewidth=2)
                ax.plot(i + offset, result["summary"][metric], "o" if condition == "main" else "s",
                        color=color, label=label if i == 0 else None)
        ax.set_xticks(range(3), ["Qwen 27B", "DeepSeek Flash", "Gemini Flash"])
        ax.set_xlim(-.4, 2.4)
        ax.set_ylim((-1.05, 1.05) if metric == "PF" else (0, 1.05))
        ax.set_title(metric)
        ax.grid(axis="y", alpha=.2)
        ax.legend()
    fig.suptitle(f"{view['pairs']} pairs / {view['questions']} questions; 95% question-cluster intervals")
    fig.savefig(output.with_suffix(".png"), dpi=220)
    fig.savefig(output.with_suffix(".svg"))
    fig.savefig(output.with_suffix(".pdf"))
    plt.close(fig)


def main():
    global SNAPSHOT, OUTPUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, default=SNAPSHOT)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    SNAPSHOT, OUTPUT = args.snapshot.resolve(), args.output.resolve()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    plan, batches = collect()
    data = {}
    for view, path in [("additional", "data/extension-100.json"), ("pooled", "data/combined-200.json")]:
        print("Analyzing", view, flush=True)
        data[view] = analyze_view(view, read_json(dataset_path(path)), batches)
        plot(data[view], OUTPUT / f"{view}-comparison")
    pairs = load_pairs(read_json(dataset_path("data/combined-200.json")))
    aggregation = {}
    for name in NAMES:
        manifest, new, old, _ = batches[("main", name)]
        aggregation[name] = mitigation_analysis(pairs, old + new, manifest["repeats"])["strategies"]
    atomic_json(OUTPUT / "aggregation.json", aggregation)
    overview = {"created_at": datetime.now(timezone.utc).isoformat(), "plan": plan, **data}
    atomic_json(OUTPUT / "overview.json", overview)
    lines = ["# Расширение эксперимента до 200 пар", "",
             "Добор выполнен после просмотра исходных результатов. План зафиксирован до новых запросов.",
             "Старые и новые журналы проверены отдельно; исходные run_id сохранены.", "",
             "## Общая выборка: 200 пар", ""] + tables(data["pooled"])
    lines += ["", "## Только новые 100 пар", ""] + tables(data["additional"])
    for key, label in [("pooled", "200 пар"), ("additional", "новые 100 пар")]:
        lines += ["", f"## Сравнения моделей при T=0,7: {label}", ""]
        lines += test_table(data[key]["model_tests"])
        lines += ["", f"## T=0 минус T=0,7: {label}", ""]
        lines += test_table(data[key]["temperature_tests"], temperature=True)
    new_cost = sum(data["additional"]["results"][c][n]["usage"]["reported_cost_usd"] or 0
                   for c in ("main", "t0") for n in NAMES)
    lines += ["", f"Расход новых вызовов по журналам: ${new_cost:.5f}.", "",
              "## Ограничения", "",
              "- Расширение выбрано после просмотра первой сотни; все проверки исследовательские.",
              "- Всего 78 вопросов из 80 доступных. Новые пары частично относятся к уже встречавшимся вопросам.",
              "- Старые и новые оценки получены в разное время; конфигурации запросов сохранены.",
              "- Эффекты парных тестов имеют одинаковый вес вопросов и могут отличаться от разности общих процентов.",
              "- Holm применяется отдельно к каждой объявленной семье из 12 проверок, без общей гарантии для всех таблиц сразу.",
              "- Обычные 95%-интервалы не скорректированы на множественность.",
              "- Невалидные ответы сохраняются и не перегенерируются; сетевые попытки учитываются отдельно.",
              "- Согласие с людьми рассчитано по парам с единственной меткой-лидером; TIE - самостоятельный класс.",
              "- Использован трёхвариантный протокол с TIE, описанный в разделе 2.1 статьи и шаблонах MTBench в приложении F.2. Влияние разрешения ничьей отдельно не исследовалось.",
              "- Расход по журналам может отличаться от счёта провайдера за неучтённые попытки.", ""]
    (OUTPUT / "overview.md").write_text("\n".join(lines))
    print("Saved", OUTPUT / "overview.md", flush=True)


if __name__ == "__main__":
    main()
