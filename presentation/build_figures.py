"""Regenerate slide figures from the frozen metrics in figures/data.json."""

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
        ax.plot(i + offset, value, "o" if condition == "baseline" else "s",
                color=color, markersize=7, label=label if i == 0 else None)
    ax.set_xticks(range(3), labels)
    ax.set_xlim(-.4, 2.4)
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
    points(ax, "baseline", metric, -.08, "#2563eb", "T = 0.7")
    points(ax, "control", metric, .08, "#d97706", "T = 0")
    ax.set_title(title, fontsize=13)
axes[0].legend(loc="lower right", frameon=False, fontsize=11)
fig.savefig(ROOT / "figures/temperature.pdf")
plt.close(fig)
print("Verified slide figures saved")
