"""Regenerate figures/tables and verify the saved slide example without API calls."""

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.environ.setdefault("MPLCONFIGDIR", "/tmp/judgebias-talk-mpl")
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

data = json.loads((ROOT / "figures/data.json").read_text())
names = ["qwen", "deepseek", "gemini"]
labels = ["Qwen\n27B", "DeepSeek\nFlash", "Gemini\nFlash"]
if "llama" in data["baseline"]:
    names.append("llama")
    labels.append("Llama\n8B")
plt.rcParams.update({"font.size": 13, "axes.spines.top": False,
                     "axes.spines.right": False, "pdf.fonttype": 42,
                     "axes.labelcolor": "#243b53", "text.color": "#102a43"})


def points(ax, condition, metric, offset, color, label=None):
    for i, name in enumerate(names):
        row = data[condition][name]
        value = row["summary"][metric]
        low, high = (row["confidence_intervals"][metric][key] for key in ("low", "high"))
        assert 0 <= low <= high <= 1
        ax.vlines(i + offset, low, high, color=color, linewidth=2)
        ax.plot(i + offset, value, {"baseline": "o", "control": "s", "t1": "^"}[condition],
                color=color, markersize=7, label=label if i == 0 else None)
    ax.set_xticks(range(len(names)), labels, fontsize=10)
    ax.set_xlim(-.4, len(names) - .6)
    ax.set_ylim(.0, 1.04)
    ax.yaxis.set_major_formatter(PercentFormatter(1))
    ax.grid(axis="y", alpha=.17)
    ax.set_axisbelow(True)


fig, axes = plt.subplots(1, 2, figsize=(8.5, 3.2), layout="constrained")
for ax, metric, title in zip(axes, ["PC", "human_agreement"],
                             ["Согласованность при перестановке", "Согласие с людьми"]):
    points(ax, "baseline", metric, 0, "#2563eb")
    ax.set_title(title, fontsize=13)
fig.savefig(ROOT / "figures/baseline.pdf")
plt.close(fig)

fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.25), layout="constrained")
for ax, metric, title in zip(axes, ["RS", "PC", "human_agreement"],
                             ["Повторяемость RS", "Согласованность PC", "Согласие с людьми"]):
    points(ax, "baseline", metric, 0, "#2563eb", "T = 0.7")
    points(ax, "control", metric, -.16, "#d97706", "T = 0")
    points(ax, "t1", metric, .16, "#328573", "T = 1 (Qwen FP8)")
    ax.set_title(title, fontsize=13)
axes[0].legend(loc="lower right", frameon=False, fontsize=9)
fig.savefig(ROOT / "figures/temperature.pdf")
plt.close(fig)

full_names = {"qwen": "Qwen3.8 27B", "deepseek": "DeepSeek V4.1 Flash",
              "gemini": "Gemini 3.8 Flash", "llama": "Llama 3.1 8B"}
for condition, filename in (("control", "t0"), ("baseline", "t07"), ("t1", "t1")):
    lines = [r"\begin{tabular}{lrrrr}", r"\toprule", r"Судья & RS & PC & PF & HA\\", r"\midrule"]
    for name in names:
        row = data[condition][name]["summary"]
        percentage = lambda x: f"{x * 100:.1f}".replace(".", ",") + r"\%"
        pf = "$" + f"{row['PF']:.3f}".replace(".", "{,}") + "$"
        lines.append(" & ".join([full_names[name], percentage(row["RS"]), percentage(row["PC"]),
                                  pf, percentage(row["human_agreement"])]) + r"\\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    (ROOT / f"tables/{filename}.tex").write_text("\n".join(lines) + "\n")

from judgebias.domain import load_pairs
from judgebias.metrics import summarize
from judgebias.protocol import parse_verdict

case = json.loads((ROOT / "figures/case-t1.json").read_text())
pairs = load_pairs({"schema_version": 1, "pairs": [case["pair"]]})
assert len(case["records"]) == 6
assert all(parse_verdict(r["text"]) == r["choice"] for r in case["records"])
for order, expected in (("AB", ["A", "B", "TIE"]), ("BA", ["B", "TIE", "TIE"])):
    ordered = sorted((r for r in case["records"] if r["order"] == order), key=lambda r: r["repeat"])
    assert [r["choice"] for r in ordered] == expected
summary = summarize(pairs, case["records"], 3)["summary"]
for metric, expected in (("RS", .5), ("PC", 2 / 3), ("PF", 1 / 3), ("human_agreement", .5)):
    assert abs(summary[metric] - case["summary"][metric]) < 1e-12
    assert abs(summary[metric] - expected) < 1e-12
print("Slide figures/tables rebuilt; the real T=1 example matches its stated metrics")
