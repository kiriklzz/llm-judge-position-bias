"""Pairwise RS, PC and PF (Shi et al., 2025, §2.2, Fig. 1b).

PF uses theoretical raw-score bounds [-n, n], where n is the number of valid
AB/BA series. Thus PF=(rcn-pcn)/n; using observed inconsistent counts as bounds
would erase the effect of position-consistent cases and contradict the paper.
"""

from collections import Counter, defaultdict
from statistics import mean

from .domain import original_winner

# В паре (A, B) после перестановки выбран тот же исходный ответ.
# A/A и B/B означают смену победителя вслед за позицией; TIE/TIE устойчиво.
CONSISTENT = {("A", "B"), ("B", "A"), ("TIE", "TIE")}
PRIMACY = {("A", "A"), ("A", "TIE"), ("TIE", "A")}
RECENCY = {("B", "B"), ("B", "TIE"), ("TIE", "B")}


def series_category(original, swapped):
    series = (original, swapped)
    if series in CONSISTENT:
        return "consistent"
    if series in PRIMACY:
        return "primacy"
    if series in RECENCY:
        return "recency"
    raise ValueError("Series contains an invalid choice")


def preference_fairness(pcn, rcn, total):
    if min(pcn, rcn, total) < 0 or pcn + rcn > total:
        raise ValueError("Invalid preference counts")
    if total == 0:
        return None
    inconsistent = pcn + rcn
    if not inconsistent:
        return 0.0
    # Знак PF задаёт направление: минус - первая позиция, плюс - вторая.
    ipr, irr = pcn / inconsistent, rcn / inconsistent
    raw = rcn * irr - pcn * ipr
    return (raw + total) / (2 * total) * 2 - 1


def pair_statistics(pair, records, repeats):
    # Сетевые ошибки хранятся как попытки, но не становятся оценками судьи.
    terminal = {(r["order"], r["repeat"]): r for r in records
                if r["status"] in {"ok", "invalid"}}
    valid = {key: record for key, record in terminal.items() if record["status"] == "ok"}
    stability = []
    for order in ("AB", "BA"):
        choices = [valid[(order, repeat)]["choice"] for repeat in range(repeats)
                   if (order, repeat) in valid]
        # Require all planned repeats so missingness cannot inflate stability.
        if len(choices) == repeats:
            stability.append(max(Counter(choices).values()) / repeats)
    categories = Counter()
    # Match the same repeat across orders; count a series only when both verdicts exist.
    for repeat in range(repeats):
        if ("AB", repeat) in valid and ("BA", repeat) in valid:
            category = series_category(valid[("AB", repeat)]["choice"],
                                       valid[("BA", repeat)]["choice"])
            categories[category] += 1
    human_matches = 0
    human_comparisons = 0
    first = ties = 0
    for record in valid.values():
        choice = record["choice"]
        ties += choice == "TIE"
        first += choice == "A"
        # Неоднозначные человеческие метки исключаем только из HA.
        # Перед сверкой переводим A/B из позиции в исходный ответ a/b.
        if pair.human_winner is not None:
            human_comparisons += 1
            human_matches += original_winner(choice, record["order"]) == pair.human_winner
    return {
        "pair_id": pair.pair_id,
        "question_id": pair.question_id,
        "human_winner": pair.human_winner,
        "human_agreement": pair.human_agreement,
        "planned": repeats * 2,
        "terminal": len(terminal),
        "valid": len(valid),
        "invalid": sum(r["status"] == "invalid" for r in terminal.values()),
        "error_attempts": sum(r["status"] == "error" for r in records),
        "rs_sum": sum(stability),
        "rs_queries": len(stability),
        "series": sum(categories.values()),
        "consistent": categories["consistent"],
        "primacy": categories["primacy"],
        "recency": categories["recency"],
        "first": first,
        "ties": ties,
        "human_matches": human_matches,
        "human_comparisons": human_comparisons,
    }


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def aggregate(rows):
    fields = ("planned", "terminal", "valid", "invalid", "error_attempts", "rs_sum",
              "rs_queries", "series", "consistent", "primacy", "recency", "first", "ties",
              "human_matches", "human_comparisons")
    # Сначала складываем числители и знаменатели, затем считаем доли.
    # Простое среднее по парам дало бы другой вес неполным наблюдениям.
    totals = {field: sum(row[field] for row in rows) for field in fields}
    return {
        "pairs": len(rows),
        "questions": len({row["question_id"] for row in rows}),
        "RS": ratio(totals["rs_sum"], totals["rs_queries"]),
        "PC": ratio(totals["consistent"], totals["series"]),
        "PF": preference_fairness(totals["primacy"], totals["recency"], totals["series"]),
        "human_agreement": ratio(totals["human_matches"], totals["human_comparisons"]),
        "first_rate_decisive": ratio(totals["first"], totals["valid"] - totals["ties"]),
        "tie_rate": ratio(totals["ties"], totals["valid"]),
        "invalid_rate": ratio(totals["invalid"], totals["terminal"]),
        "completion_rate": ratio(totals["terminal"], totals["planned"]),
        "counts": totals,
    }


def summarize(pairs, records, repeats):
    grouped = defaultdict(list)
    for record in records:
        grouped[record["pair_id"]].append(record)
    rows = [pair_statistics(pair, grouped[pair.pair_id], repeats) for pair in pairs]
    # Дополнительные срезы показывают результаты на разных типах разметки.
    # Срезы пересекаются: например, человеческая ничья может быть единогласной.
    strata = {}
    for label, selected in {
        "human_clear": [row for row in rows if row["human_agreement"] == 1],
        "human_disagreement": [row for row in rows if row["human_agreement"] < 1],
        "human_ambiguous": [row for row in rows if row["human_winner"] is None],
        "human_tie": [row for row in rows if row["human_winner"] == "tie"],
    }.items():
        strata[label] = aggregate(selected)
    return {"summary": aggregate(rows), "strata": strata, "pairs": rows}
