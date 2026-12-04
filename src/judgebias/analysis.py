"""Validate run provenance before computing or comparing scientific results."""

import csv
from pathlib import Path

from .domain import load_pairs
from .accounting import usage_summary
from .diagnostics import diagnose
from .metrics import summarize
from .mitigation import mitigation_analysis
from .protocol import messages, trial_plan
from .runner import check_records
from .statistics import cluster_bootstrap, holm_adjust, paired_comparison, position_randomization
from .storage import atomic_json, fingerprint, read_json, read_journal


def inspect_run(directory):
    directory = Path(directory)
    manifest = read_json(directory / "manifest.json")
    # До подсчёта метрик проверяем, что манифест и входной снимок не изменены.
    expected_id = fingerprint({key: value for key, value in manifest.items() if key != "run_id"})
    if manifest["run_id"] != expected_id:
        raise ValueError("Manifest fingerprint mismatch")
    dataset = read_json(directory / "dataset.json")
    if fingerprint(dataset) != manifest["dataset_sha256"]:
        raise ValueError("Dataset snapshot fingerprint mismatch")
    pairs = load_pairs(dataset)
    if [pair.pair_id for pair in pairs] != manifest["pair_ids"]:
        raise ValueError("Manifest pair list mismatch")
    trials = trial_plan(pairs, manifest["repeats"], manifest["plan_seed"])
    records = read_journal(directory / "judgments.jsonl")
    check_records(records, trials)
    by_id = {pair.pair_id: pair for pair in pairs}
    for record in records:
        if record["run_id"] != manifest["run_id"]:
            raise ValueError("Journal contains an unrelated run")
        # Восстанавливаем запрос и сверяем с журналом: сравниваться должен тот же протокол.
        if record["messages"] != messages(by_id[record["pair_id"]], record["order"]):
            raise ValueError("Stored prompt differs from declared protocol")
    return manifest, pairs, records


def analyze(directory, output, samples=2000, seed=42):
    manifest, pairs, records = inspect_run(directory)
    result = summarize(pairs, records, manifest["repeats"])
    result["usage"] = usage_summary(records)
    result["diagnostics"] = diagnose(pairs, records, result["pairs"], manifest["repeats"])
    result["mitigation"] = mitigation_analysis(pairs, records, manifest["repeats"], samples, seed)
    result["run_id"] = manifest["run_id"]
    result["judge"] = manifest["judge"]
    result["dataset_sha256"] = manifest["dataset_sha256"]
    result["repeats"] = manifest["repeats"]
    result["inference"] = {"unit": "question cluster", "samples": samples, "seed": seed,
                           "interval": "95% percentile bootstrap"}
    # Интервалы и тест учитывают группировку по вопросам, а не независимость вызовов API.
    result["confidence_intervals"] = cluster_bootstrap(result["pairs"], samples, seed)
    result["position_test"] = position_randomization(result["pairs"], samples, seed)
    result["provisional"] = result["summary"]["completion_rate"] != 1
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    atomic_json(output / "summary.json", result)
    rows = result["pairs"]
    with (output / "pairs.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    from .reporting import write_report

    write_report(result, output)
    return result


def compare(left_path, right_path, output, samples=2000, seed=42):
    left, right = read_json(left_path), read_json(right_path)
    if left["dataset_sha256"] != right["dataset_sha256"]:
        raise ValueError("Comparison requires the same selected dataset")
    if left["repeats"] != right["repeats"]:
        raise ValueError("Comparison requires the same repeat count")
    tests = [paired_comparison(left["pairs"], right["pairs"], metric, samples, seed)
             for metric in ("RS", "PC", "PF", "human_agreement")]
    corrected = holm_adjust([test["p_value"] for test in tests])
    for test, adjusted in zip(tests, corrected):
        test["p_value_holm"] = adjusted
    result = {"left": left["judge"]["name"], "right": right["judge"]["name"],
              "dataset_sha256": left["dataset_sha256"], "samples": samples,
              "seed": seed, "tests": tests}
    atomic_json(output, result)
    return result
