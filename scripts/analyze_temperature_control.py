"""Compare the frozen T=1 follow-up with verified published historical summaries."""

import argparse
import csv
import os
import shutil
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/judgebias-t1-mpl")

from judgebias.accounting import usage_summary
from judgebias.analysis import inspect_run
from judgebias.metrics import summarize
from judgebias.providers import JudgeConfig
from judgebias.statistics import cluster_bootstrap, holm_adjust, paired_comparison
from judgebias.storage import atomic_json, file_hash, read_json
from temperature_control import DATA, NAMES, OUTPUT, ROOT

METRICS = ("RS", "PC", "PF", "human_agreement")
LABELS = {"qwen": "Qwen3.8 27B", "deepseek": "DeepSeek V4.1 Flash",
          "gemini": "Gemini 3.8 Flash", "llama": "Llama 3.1 8B"}
DESTINATION = ROOT / "results/t1-control"


def adjusted(tests):
    for row, value in zip(tests, holm_adjust([t["p_value"] for t in tests])):
        row["p_holm"] = value
        row["family_size"] = len(tests)
    return tests


def run_directory(snapshot, name, condition="t1"):
    published = snapshot / "runs" / (name if condition == "t1" else f"llama-{condition}")
    fallback = ROOT / (f"runs/t1-control-{name}" if condition == "t1"
                       else f"runs/llama-control-{condition}")
    return published if published.exists() else fallback


def summarize_run(directory, plan, config):
    manifest, pairs, records = inspect_run(directory)
    if (manifest["dataset_sha256"] != plan["dataset_sha256"]
            or manifest["prompt"] != plan["prompt"]
            or manifest["judge"] != JudgeConfig(**config).to_dict()
            or manifest["repeats"] != 3 or manifest["plan_seed"] != 42):
        raise ValueError(f"Run differs from frozen plan: {directory}")
    result = summarize(pairs, records, 3)
    if result["summary"]["completion_rate"] != 1:
        raise ValueError(f"Incomplete follow-up: {directory}")
    result.update(judge=manifest["judge"], run_id=manifest["run_id"],
                  dataset_sha256=manifest["dataset_sha256"],
                  confidence_intervals=cluster_bootstrap(result["pairs"], 2000, 42),
                  usage=usage_summary(records))
    return result


def collect(snapshot=OUTPUT):
    plan = read_json(snapshot / "plan.json")
    if (snapshot / "sha256.json").exists():
        for path, expected in read_json(snapshot / "sha256.json").items():
            if file_hash(snapshot / path) != expected:
                raise ValueError(f"Follow-up snapshot changed: {path}")
    if file_hash(DATA) != plan["dataset_file_sha256"]:
        raise ValueError("Frozen dataset changed")
    historical = ROOT / "results/extension-200"
    checksums = read_json(historical / "sha256.json")
    results = {}
    for name in NAMES:
        directory = run_directory(snapshot, name)
        results[(name, 1)] = summarize_run(directory, plan, plan["configs"][name])
        if name == "llama":
            continue
        for condition, temperature in (("main", .7), ("t0", 0)):
            relative = f"pooled/{condition}-{name}/summary.json"
            if file_hash(historical / relative) != checksums[relative]:
                raise ValueError(f"Historical summary changed: {relative}")
            old = read_json(historical / relative)
            if old["dataset_sha256"] != plan["dataset_sha256"]:
                raise ValueError("Historical comparison uses different data")
            results[(name, temperature)] = old
    if (snapshot / "llama-temperature-plan.json").exists():
        additional = read_json(snapshot / "llama-temperature-plan.json")
        if additional["dataset_sha256"] != plan["dataset_sha256"]:
            raise ValueError("Llama supplement uses different data")
        for condition, temperature in (("t0", 0), ("t07", .7)):
            results[("llama", temperature)] = summarize_run(
                run_directory(snapshot, "llama", condition), plan, additional["configs"][condition])
    return plan, results


def tests(results):
    temperatures = []
    for name in NAMES[:-1]:
        for temperature in (0, .7):
            for metric in METRICS:
                row = paired_comparison(results[(name, 1)]["pairs"],
                                        results[(name, temperature)]["pairs"], metric)
                row.update(model=name, left_temperature=1, right_temperature=temperature,
                           precision_changed=name == "qwen")
                temperatures.append(row)
    models = []
    for name in NAMES[:-1]:
        for metric in METRICS:
            row = paired_comparison(results[("llama", 1)]["pairs"],
                                    results[(name, 1)]["pairs"], metric)
            row.update(left_model="llama", right_model=name, temperature=1)
            models.append(row)
    comparisons = {"temperature_family_24": adjusted(temperatures),
                   "llama_family_12": adjusted(models)}
    if ("llama", 0) in results and ("llama", .7) in results:
        llama_temperatures, additional_models = [], []
        for left, right in ((1, 0), (1, .7), (.7, 0)):
            for metric in METRICS:
                row = paired_comparison(results[("llama", left)]["pairs"],
                                        results[("llama", right)]["pairs"], metric)
                row.update(model="llama", left_temperature=left, right_temperature=right,
                           precision_changed=False)
                llama_temperatures.append(row)
        for temperature in (0, .7):
            for name in NAMES[:-1]:
                for metric in METRICS:
                    row = paired_comparison(results[("llama", temperature)]["pairs"],
                                            results[(name, temperature)]["pairs"], metric)
                    row.update(left_model="llama", right_model=name, temperature=temperature)
                    additional_models.append(row)
        comparisons.update(llama_temperature_12=adjusted(llama_temperatures),
                           llama_historical_models_24=adjusted(additional_models))
    return comparisons


def publish(plan, results, comparisons, snapshot=OUTPUT):
    DESTINATION.mkdir(parents=True, exist_ok=True)
    atomic_json(DESTINATION / "plan.json", plan)
    shutil.copy2(DATA, DESTINATION / "dataset.json")
    for name in ("billing-start.json", "billing-end.json", "execution.json", "endpoint-catalog.json",
                 "llama-temperature-plan.json", "llama-billing-end.json"):
        source, target = snapshot / name, DESTINATION / name
        if source.exists() and source.resolve() != target.resolve():
            shutil.copy2(source, target)
    rows = []
    for name in NAMES:
        for temperature in (0, .7, 1):
            if (name, temperature) not in results:
                continue
            result = results[(name, temperature)]
            row = {"model": LABELS[name], "temperature": temperature,
                   **{m: result["summary"][m] for m in METRICS},
                   "invalid": result["summary"]["counts"]["invalid"]}
            rows.append(row)
        source, target = run_directory(snapshot, name), DESTINATION / f"runs/{name}"
        if source.resolve() != target.resolve():
            shutil.copytree(source, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".lock"))
        atomic_json(DESTINATION / f"summaries/{name}.json", results[(name, 1)])
    for condition, temperature in (("t0", 0), ("t07", .7)):
        if ("llama", temperature) in results:
            source, target = run_directory(snapshot, "llama", condition), DESTINATION / f"runs/llama-{condition}"
            if source.resolve() != target.resolve():
                shutil.copytree(source, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".lock"))
            atomic_json(DESTINATION / f"summaries/llama-{condition}.json", results[("llama", temperature)])
    with (DESTINATION / "metrics.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    atomic_json(DESTINATION / "overview.json", {"metrics": rows, "comparisons": comparisons,
                "limitations": plan["limitations"],
                "inference": {"samples": 2000, "seed": 42, "unit": "question"}})
    atomic_json(DESTINATION / "figures-data.json", {
        condition: {name: {field: results[(name, temperature)][field]
                           for field in ("summary", "confidence_intervals")}
                    for name in NAMES if (name, temperature) in results}
        for condition, temperature in (("baseline", .7), ("control", 0), ("t1", 1))})
    lines = ["# Контроль T=1 и Llama-3.1-8B", "", "200 пар, 78 вопросов, 3 повтора, 2 порядка.",
             "", "| Судья | T | RS | PC | PF | HA | Невалидные |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(f"| {r['model']} | {r['temperature']:g} | {r['RS']:.1%} | {r['PC']:.1%} | "
                     f"{r['PF']:+.3f} | {r['human_agreement']:.1%} | {r['invalid']} |")
    for family, values in comparisons.items():
        lines += ["", f"## {family}", "", "| Сравнение | Метрика | Эффект | p Holm |",
                  "|---|---|---:|---:|"]
        for r in values:
            label = (f"{r['model']}: {r['left_temperature']:g} − {r['right_temperature']:g}" if "model" in r
                     else f"llama − {r['right_model']}, T={r['temperature']:g}")
            p = "не определено" if r["p_holm"] is None else f"{r['p_holm']:.4f}"
            effect = "не определено" if r["effect"] is None else f"{r['effect']:+.4f}"
            lines.append(f"| {label} | {r['metric']} | {effect} | {p} |")
    lines += ["", "## Ограничения", "",
              "- Qwen: T=1 на FP8, прежние температуры на BF16; эффект температуры не изолирован.",
              "- Исторические оценки получены раньше; возможен дрейф сервиса.",
              "- Промпт и пары отличаются от статьи Shi; это сравнение в нашем протоколе.",
              "- План Llama при T=0 и T=0,7 добавлен после T=1; анализ исследовательский.",
              "- Интервалы обычные, поправки Holm применены отдельно к каждой заявленной семье."]
    (DESTINATION / "overview.md").write_text("\n".join(lines) + "\n")


def plot(results):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 3, figsize=(11, 3.6), layout="constrained")
    labels = ["Qwen 27B*", "DeepSeek", "Gemini", "Llama 8B"]
    for ax, metric, title in zip(axes, ("RS", "PC", "human_agreement"),
                                ("Повторяемость RS", "Согласованность PC", "Согласие с людьми")):
        for temperature, shift, color, marker in ((0, -.18, "#D88C27", "s"),
                                                   (.7, 0, "#367BC3", "o"),
                                                   (1, .18, "#328573", "^")):
            for i, name in enumerate(NAMES):
                if (name, temperature) not in results:
                    continue
                result = results[(name, temperature)]
                value = result["summary"][metric]
                ci = result["confidence_intervals"][metric]
                ax.errorbar(i + shift, 100 * value,
                            yerr=[[100 * max(0, value - ci["low"])],
                                  [100 * max(0, ci["high"] - value)]],
                            fmt=marker, color=color, capsize=2, markersize=4,
                            label=f"T={temperature:g}" if i == 0 else None)
        ax.set_title(title, fontsize=10)
        ax.set_xticks(range(4), labels, fontsize=8)
        ax.set_ylim(0, 103)
        ax.set_yticks(range(0, 101, 20), [f"{v}%" for v in range(0, 101, 20)], fontsize=8)
        ax.grid(axis="y", alpha=.2)
    axes[0].legend(fontsize=8)
    fig.supxlabel("* Qwen: BF16 при T=0/0,7; FP8 при T=1.", fontsize=8)
    for extension in ("pdf", "png", "svg"):
        fig.savefig(DESTINATION / f"comparison.{extension}", dpi=160)
    plt.close(fig)


def main():
    global DESTINATION
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path,
                        default=OUTPUT if (OUTPUT / "plan.json").exists() else DESTINATION)
    parser.add_argument("--output", type=Path, default=DESTINATION)
    args = parser.parse_args()
    DESTINATION = args.output
    plan, results = collect(args.snapshot)
    comparisons = tests(results)
    publish(plan, results, comparisons, args.snapshot)
    plot(results)
    atomic_json(DESTINATION / "sha256.json", {
        str(p.relative_to(DESTINATION)): file_hash(p) for p in sorted(DESTINATION.rglob("*"))
        if p.is_file() and p.name != "sha256.json"})
    print(DESTINATION / "overview.md")


if __name__ == "__main__":
    main()
