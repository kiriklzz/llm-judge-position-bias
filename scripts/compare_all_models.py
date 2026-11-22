"""Symmetric post-hoc comparisons of all four judges; no new API calls."""

import argparse
import csv
import itertools
from datetime import datetime, timezone
from pathlib import Path

from analyze_temperature_control import LABELS, METRICS, NAMES, adjusted, collect
from judgebias.statistics import paired_comparison
from judgebias.storage import atomic_json, file_hash, read_json

ROOT = Path(__file__).resolve().parents[1]
TEMPERATURES = (0, .7, 1)


def comparisons(results):
    expected = {(name, temperature) for name in NAMES for temperature in TEMPERATURES}
    if set(results) != expected:
        raise ValueError("All four models at all three temperatures are required")
    families = {}
    for temperature in TEMPERATURES:
        rows = []
        for left, right in itertools.combinations(NAMES, 2):
            for metric in METRICS:
                row = paired_comparison(results[(left, temperature)]["pairs"],
                                        results[(right, temperature)]["pairs"], metric)
                row.update(left_model=left, right_model=right, temperature=temperature)
                rows.append(row)
        families[f"models_T{temperature:g}"] = adjusted(rows)
    for left, right in itertools.combinations(TEMPERATURES, 2):
        rows = []
        for name in NAMES:
            for metric in METRICS:
                row = paired_comparison(results[(name, left)]["pairs"],
                                        results[(name, right)]["pairs"], metric)
                row.update(model=name, left_temperature=left, right_temperature=right,
                           precision_changed=name == "qwen" and 1 in (left, right))
                rows.append(row)
        families[f"temperatures_{left:g}_vs_{right:g}"] = adjusted(rows)
    return families


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, default=ROOT / "results/t1-control")
    parser.add_argument("--output", type=Path, default=ROOT / "results/all-model-comparison")
    args = parser.parse_args()
    source_digest = file_hash(args.snapshot / "sha256.json")
    specification = {
        "source_snapshot_sha256": source_digest,
        "models": list(NAMES), "temperatures": list(TEMPERATURES), "metrics": list(METRICS),
        "model_families": "At each temperature: 6 unordered model pairs x 4 metrics = 24 tests",
        "temperature_families": "For each temperature pair: 4 models x 4 metrics = 16 tests",
        "correction": "Holm separately in each of six families; no global FWER claim",
        "inference": {"samples": 2000, "seed": 42, "unit": "question cluster"},
        "selection": "Revised exploratory analysis requested after seeing the original results",
        "limitations": ["Qwen changes BF16 to FP8 at T=1", "Historical runs occur at different times"],
    }
    plan_path = args.output / "analysis-plan.json"
    if plan_path.exists():
        plan = read_json(plan_path)
        if {k: v for k, v in plan.items() if k != "created_at"} != specification:
            raise ValueError("Comparison specification changed: use a separate output directory")
    else:
        plan = {"created_at": datetime.now(timezone.utc).isoformat(), **specification}
        atomic_json(plan_path, plan)
    _, results = collect(args.snapshot)
    families = comparisons(results)
    metrics = read_json(args.snapshot / "overview.json")["metrics"]
    atomic_json(args.output / "overview.json", {"metrics": metrics, "comparisons": families,
                "analysis_plan": plan, "inference": specification["inference"]})
    rows = [{"family": family, **row} for family, tests in families.items() for row in tests]
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with (args.output / "comparisons.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    text = ["# Все судьи и три температуры", "",
            "При каждой температуре сравниваются все шесть пар моделей. Holm: 24 проверки на температуру.",
            "Для каждой пары температур сравниваются все четыре модели. Holm: 16 проверок на пару температур.",
            "Анализ выбран после просмотра результатов. Исходные планы и журналы не изменены.", ""]
    text += ["## Метрики", "", "| Судья | T | RS | PC | PF | HA |",
             "|---|---:|---:|---:|---:|---:|"]
    for row in metrics:
        text.append(f"| {row['model']} | {row['temperature']:g} | {row['RS']:.1%} | "
                    f"{row['PC']:.1%} | {row['PF']:+.3f} | {row['human_agreement']:.1%} |")
    text.append("")
    for family, tests in families.items():
        text += [f"## {family}", "", "| Сравнение | Метрика | Эффект | 95% CI | p Holm |",
                 "|---|---|---:|---|---:|"]
        for row in tests:
            label = (f"{LABELS[row['left_model']]} − {LABELS[row['right_model']]}"
                     if "left_model" in row else
                     f"{LABELS[row['model']]}: {row['left_temperature']:g} − {row['right_temperature']:g}")
            if row["effect"] is None:
                text.append(f"| {label} | {row['metric']} | — | — | — |")
            else:
                text.append(f"| {label} | {row['metric']} | {row['effect']:+.4f} | "
                            f"[{row['low']:+.4f}; {row['high']:+.4f}] | {row['p_holm']:.4f} |")
        text.append("")
    (args.output / "overview.md").write_text("\n".join(text))
    atomic_json(args.output / "sha256.json", {
        str(p.relative_to(args.output)): file_hash(p) for p in sorted(args.output.rglob("*"))
        if p.is_file() and p.name != "sha256.json"})
    print(args.output / "overview.md")


if __name__ == "__main__":
    main()
