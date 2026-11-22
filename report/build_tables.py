"""Rebuild report tables using the frozen experiment summaries; no API access."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAMES = {"qwen": "Qwen 27B", "deepseek": "DeepSeek Flash", "gemini": "Gemini Flash", "llama": "Llama 8B"}
METRICS = ("RS", "PC", "PF", "human_agreement")


def load(name):
    return json.loads((ROOT / "data" / name).read_text())


def num(value, places=3, signed=False):
    assert isinstance(value, (int, float))
    return format(value, ("+" if signed else "") + f".{places}f").replace(".", ",")


def percent(value):
    assert 0 <= value <= 1
    return num(value * 100, 1) + r"\%"


def write_table(name, caption, header, rows, columns):
    text = [r"\begin{table}[htbp]", r"\caption{" + caption + "}",
            r"\begin{compacttable}\centering", r"\begin{tabular}{" + columns + "}",
            r"\toprule", " & ".join(header) + r"\\", r"\midrule"]
    text += [" & ".join(row) + r"\\" for row in rows]
    text += [r"\bottomrule\end{tabular}\end{compacttable}\end{table}", ""]
    (ROOT / "my_folder" / name).write_text("\n".join(text))


baseline = load("main-overview.json")
control = load("temperature-overview.json")
followup_path = ROOT / "data/all-model-comparison.json"
followup = json.loads(followup_path.read_text()) if followup_path.exists() else None
assert baseline["pairs"] == control["pairs"] == 200
assert baseline["questions"] == control["questions"] == 78
assert len(baseline["paired_comparisons"]) == len(control["paired_tests"]) == 12
for filename, caption, summaries in [
    ("table-baseline.tex", "Метрики основной серии при T=0,7",
     {name: row["summary"] for name, row in baseline["models"].items()}),
    ("table-control.tex", "Метрики контрольной серии при T=0",
     {name: row["temperature_0"]["summary"] for name, row in control["results"].items()}),
]:
    rows = [[NAMES[name], percent(s["RS"]), percent(s["PC"]),
             num(s["PF"]), percent(s["human_agreement"])] for name, s in summaries.items()]
    if followup:
        temperature = .7 if filename == "table-baseline.tex" else 0
        for row in followup["metrics"]:
            if row["model"] == "Llama 3.1 8B" and row["temperature"] == temperature:
                rows.append([row["model"], percent(row["RS"]), percent(row["PC"]),
                             num(row["PF"]), percent(row["human_agreement"])])
        caption = "Метрики при T=" + ("0,7" if temperature else "0")
    write_table(filename, caption, ["Модель", "RS", "PC", "PF", "HA"], rows, "lrrrr")

if followup:
    rows = [[row["model"] + (" (FP8)" if row["model"].startswith("Qwen") else ""),
             percent(row["RS"]), percent(row["PC"]), num(row["PF"]),
             percent(row["human_agreement"])]
            for row in followup["metrics"] if row["temperature"] == 1]
    write_table("table-t1.tex", "Метрики при T=1", ["Модель", "RS", "PC", "PF", "HA"], rows, "lrrrr")

short_names = {"qwen": "Q", "deepseek": "D", "gemini": "G", "llama": "L"}
model_rows, temperature_rows = [], []
for family, comparisons in followup["comparisons"].items():
    grouped = {}
    for test in comparisons:
        key = ((test["temperature"], test["left_model"], test["right_model"])
               if "left_model" in test else
               (test["left_temperature"], test["right_temperature"], test["model"]))
        grouped.setdefault(key, {})[test["metric"]] = test["p_holm"]
    for key, values in grouped.items():
        probabilities = [num(values[m], 4) if values[m] is not None else "-" for m in METRICS]
        if family.startswith("models_"):
            temperature, left, right = key
            model_rows.append([format(temperature, "g").replace(".", ","),
                               short_names[left] + " - " + short_names[right], *probabilities])
        else:
            left, right, name = key
            label = format(left, "g").replace(".", ",") + " - " + format(right, "g").replace(".", ",")
            temperature_rows.append([label, NAMES[name], *probabilities])
headers = [r"$p_{RS}$", r"$p_{PC}$", r"$p_{PF}$", r"$p_{HA}$"]
write_table("table-model-tests.tex", "Все пары судей: p-значения после Holm на 24 проверки при каждой температуре",
            ["T", "Судьи", *headers], model_rows, "llrrrr")
write_table("table-temperature-tests.tex", "Все пары температур: p-значения после Holm на 16 проверок для каждой пары",
            ["Температуры", "Судья", *headers], temperature_rows, "llrrrr")

aggregation = load("aggregation.json")
rows = []
for name, strategies in aggregation.items():
    for strategy in ("single_AB", "majority_AB", "majority_balanced", "unanimous_balanced"):
        s = strategies[strategy]
        rows.append([NAMES[name], strategy.replace("_", r"\_"),
                     percent(s["human_coverage"]), percent(s["conditional_human_agreement"]),
                     percent(s["correct_fraction_all_eligible"])])
write_table("table-aggregation.tex", "Описательное сравнение агрегации при T=0,7",
            ["Модель", "Стратегия", "$C_h$", "$HA_{cond}$", "$F_h$"], rows, "llrrr")
print("Report tables verified and rebuilt")
