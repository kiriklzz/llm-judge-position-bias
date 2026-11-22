"""Rebuild report tables using the frozen experiment summaries; no API access."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAMES = {"qwen": "Qwen 27B", "deepseek": "DeepSeek Flash", "gemini": "Gemini Flash"}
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
followup_path = ROOT / "data/t1-control.json"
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

for filename, tests, label in [
    ("table-model-tests.tex", baseline["paired_comparisons"], "Сравнение моделей"),
    ("table-temperature-tests.tex", control["paired_tests"], "Контроль температуры"),
]:
    rows = []
    for test in tests:
        if "model" in test:
            name = NAMES[test["model"]]
        else:
            short = lambda s: "Q" if s.startswith("qwen") else ("D" if s.startswith("deepseek") else "G")
            name = short(test["left"]) + " - " + short(test["right"])
        metric = "HA" if test["metric"] == "human_agreement" else test["metric"]
        assert 0 <= test["p_value_holm_all_12"] <= 1
        rows.append([name, metric, num(test["effect"], 4, True),
                     "[" + num(test["low"], 4) + "; " + num(test["high"], 4) + "]",
                     num(test["p_value_holm_all_12"], 4)])
    write_table(filename, label + ": парные эффекты и поправка Holm",
                ["Сравнение", "Метрика", r"$\Delta$", r"95\%-интервал", r"$p_{Holm}$"], rows, "llrrr")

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
