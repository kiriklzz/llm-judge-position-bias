"""Coverage, answer-length associations and per-question bias diagnostics."""

from collections import Counter, defaultdict
from statistics import mean

from .metrics import aggregate, ratio


def ranks(values):
    ordered = sorted(range(len(values)), key=lambda index: values[index])
    result = [0.0] * len(values)
    start = 0
    while start < len(ordered):
        end = start + 1
        while end < len(ordered) and values[ordered[end]] == values[ordered[start]]:
            end += 1
        average = (start + 1 + end) / 2
        for index in ordered[start:end]:
            result[index] = average
        start = end
    return result


def spearman(left, right):
    if len(left) != len(right):
        raise ValueError("Correlation vectors must have the same size")
    if len(left) < 3:
        return None
    x, y = ranks(left), ranks(right)
    x_mean, y_mean = mean(x), mean(y)
    numerator = sum((a - x_mean) * (b - y_mean) for a, b in zip(x, y))
    denominator = (sum((a - x_mean) ** 2 for a in x)
                   * sum((b - y_mean) ** 2 for b in y)) ** .5
    return numerator / denominator if denominator else None


def diagnose(pairs, records, rows, repeats):
    by_pair = {pair.pair_id: pair for pair in pairs}
    grouped = defaultdict(list)
    questions = defaultdict(list)
    for row in rows:
        questions[row["question_id"]].append(row)
    valid = {}
    status = Counter()
    finish_reasons = Counter()
    for record in records:
        status[record["status"]] += 1
        if record["status"] in {"ok", "invalid"}:
            finish_reasons[str(record.get("finish_reason"))] += 1
        if record["status"] == "ok":
            valid[(record["pair_id"], record["repeat"], record["order"])] = record
        grouped[record["order"]].append(record)
    order_rates = {}
    for order in ("AB", "BA"):
        terminal = [record for record in grouped[order] if record["status"] != "error"]
        successful = [record for record in terminal if record["status"] == "ok"]
        order_rates[order] = {
            "planned": len(pairs) * repeats,
            "terminal": len(terminal),
            "valid": len(successful),
            "invalid_rate": ratio(len(terminal) - len(successful), len(terminal)),
            "first_rate": ratio(sum(record["choice"] == "A" for record in successful), len(successful)),
        }
    choices = ("A", "B", "TIE")
    transitions = {first: {second: 0 for second in choices} for first in choices}
    lengths = []
    consistency = []
    for row in rows:
        pair = by_pair[row["pair_id"]]
        if row["series"]:
            lengths.append(abs(len(pair.answer_a) - len(pair.answer_b)))
            consistency.append(row["consistent"] / row["series"])
        for repeat in range(repeats):
            original = valid.get((pair.pair_id, repeat, "AB"))
            swapped = valid.get((pair.pair_id, repeat, "BA"))
            if original and swapped:
                transitions[original["choice"]][swapped["choice"]] += 1
    per_question = []
    for question_id, question_rows in sorted(questions.items()):
        summary = aggregate(question_rows)
        per_question.append({"question_id": question_id, "pairs": len(question_rows),
                             "RS": summary["RS"], "PC": summary["PC"], "PF": summary["PF"],
                             "completion_rate": summary["completion_rate"]})
    return {
        "by_order": order_rates,
        "choice_transition_matrix": transitions,
        "attempt_status": dict(status),
        "finish_reasons": dict(finish_reasons),
        "per_question": per_question,
        "length_gap_vs_pc": {
            "spearman": spearman(lengths, consistency), "pairs": len(lengths),
            "length_unit": "Unicode codepoints",
            "interpretation": "exploratory association, not a causal estimate or hypothesis test",
        },
    }
