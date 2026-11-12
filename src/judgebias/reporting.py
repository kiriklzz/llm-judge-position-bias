"""Export a concise Markdown report and publication-friendly static plots."""

import os
from pathlib import Path


def number(value):
    return "N/A" if value is None else f"{value:.4f}"


def report_text(result):
    summary = result["summary"]
    lines = [f"# {result['judge']['name']}: position bias", "",
             f"Run: `{result['run_id']}`", "",
             f"Status: {'PROVISIONAL / INCOMPLETE' if result['provisional'] else 'complete'}", "",
             "| Metric | Estimate | 95% question-cluster bootstrap CI |",
             "|---|---:|---| "]
    for metric in ("RS", "PC", "PF", "human_agreement", "first_rate_decisive", "tie_rate"):
        interval = result["confidence_intervals"][metric]
        lines.append(f"| {metric} | {number(summary[metric])} | "
                     f"[{number(interval['low'])}, {number(interval['high'])}] |")
    lines += ["", "## Coverage", "",
              f"Pairs: {summary['pairs']}; questions: {summary['questions']}.",
              f"Completed: {number(summary['completion_rate'])}; "
              f"invalid among completed: {number(summary['invalid_rate'])}.", ""]
    counts = summary["counts"]
    for field in ("planned", "terminal", "valid", "invalid", "error_attempts", "rs_queries",
                  "series", "consistent", "primacy", "recency", "human_comparisons"):
        lines.append(f"- {field}: {counts[field]}")
    test = result["position_test"]
    lines += ["", "## Exploratory hypothesis test", "",
              f"Equal-weight question-level direction: {number(test['effect'])}; "
              f"two-sided sign-flip p-value: {number(test['p_value'])}.",
              "Null assumption: question effects are symmetric about zero. "
              "A large p-value does not establish absence of bias.", "",
              "## Interpretation and exclusions", "",
              "RS uses only order-specific queries with all repeats valid. "
              "PC/PF use repeat-matched AB/BA series with both verdicts valid. "
              "Invalid outputs and failed calls are reported separately; no invalid verdict "
              "is regenerated. Human label ties are real classes; tied vote tallies have "
              "no unique label and are excluded only from human agreement.", "",
              "PF < 0 means primacy; PF > 0 means recency. PF = 0 can also reflect "
              "balanced opposing biases: inspect PC and the category plot together.", "",
              "This is a partial reproduction: custom JSON prompt, selected first-turn human "
              "pairs and accessible judge models. It does not reproduce the full paper setup.", "",
              "## Human-label strata", "",
              "| Stratum | Pairs | PC | PF | Human agreement |",
              "|---|---:|---:|---:|---:|"]
    for name, group in result["strata"].items():
        lines.append(f"| {name} | {group['pairs']} | {number(group['PC'])} | "
                     f"{number(group['PF'])} | {number(group['human_agreement'])} |")
    lines += ["", "Sources: [Shi et al., 2025](https://aclanthology.org/2025.ijcnlp-long.18/) "
              "and [LMSYS MT-Bench Human Judgments, CC-BY-4.0]"
              "(https://huggingface.co/datasets/lmsys/mt_bench_human_judgments).", ""]
    return "\n".join(lines)


def write_report(result, output):
    output = Path(output)
    (output / "report.md").write_text(report_text(result), encoding="utf-8")
    os.environ.setdefault("MPLCONFIGDIR", str(output / ".matplotlib"))
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(10, 4), layout="constrained")
    for index, metric in enumerate(("RS", "PC", "PF", "human_agreement")):
        estimate = result["summary"][metric]
        interval = result["confidence_intervals"][metric]
        if estimate is None:
            continue
        if interval["low"] is not None:
            axes[0].vlines(index, interval["low"], interval["high"], color="#2563eb")
        axes[0].plot(index, estimate, "o", color="#2563eb")
    axes[0].set_xticks(range(4), ["RS", "PC", "PF", "Human\nagreement"])
    axes[0].set_ylim(-1.05, 1.05)
    axes[0].axhline(0, color="gray", linewidth=.7)
    axes[0].set_title("Estimates and 95% cluster intervals")
    counts = result["summary"]["counts"]
    labels = ["consistent", "primacy", "recency"]
    axes[1].bar(labels, [counts[label] for label in labels],
                color=["#16a34a", "#ea580c", "#7c3aed"])
    axes[1].set_ylabel("Valid AB/BA series")
    axes[1].set_title("Position consistency and direction")
    title = result["judge"]["name"]
    if result["provisional"]:
        title += " — INCOMPLETE"
    fig.suptitle(title)
    fig.savefig(output / "metrics.png", dpi=200)
    fig.savefig(output / "metrics.svg")
    plt.close(fig)
