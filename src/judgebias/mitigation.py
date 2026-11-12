"""Exploratory aggregation strategies on existing calls, with explicit abstentions.

Abstention is not a tie. Human agreement is always reported beside coverage;
discarding hard pairs must not be presented as an unconditional improvement.
"""

import random
from collections import Counter, defaultdict

from .domain import original_winner, positive_integer
from .metrics import ratio
from .statistics import quantile

STRATEGIES = ("single_AB", "single_BA", "majority_AB", "majority_balanced", "unanimous_balanced")


def plurality(winners):
    if not winners:
        return None
    counts = Counter(winners)
    leaders = [winner for winner, count in counts.items() if count == max(counts.values())]
    return leaders[0] if len(leaders) == 1 else None


def decide(valid, strategy, repeats):
    if strategy not in STRATEGIES:
        raise ValueError("Unknown aggregation strategy")
    if strategy.startswith("single_"):
        order = strategy.split("_")[1]
        keys = [(order, 0)]
    elif strategy == "majority_AB":
        keys = [("AB", repeat) for repeat in range(repeats)]
    else:
        keys = [(order, repeat) for order in ("AB", "BA") for repeat in range(repeats)]
    observed = [valid[key] for key in keys if key in valid]
    if len(observed) != len(keys):
        return {"winner": None, "reason": "missing_or_invalid", "required_calls": len(keys)}
    if strategy == "unanimous_balanced" and len(set(observed)) != 1:
        return {"winner": None, "reason": "disagreement", "required_calls": len(keys)}
    winner = plurality(observed)
    return {"winner": winner, "reason": "decided" if winner else "tied_vote",
            "required_calls": len(keys)}


def strategy_rows(pairs, records, repeats):
    positive_integer(repeats, "repeats")
    grouped = defaultdict(dict)
    for record in records:
        if record["status"] == "ok":
            grouped[record["pair_id"]][(record["order"], record["repeat"])] = original_winner(
                record["choice"], record["order"]
            )
    rows = []
    for pair in pairs:
        for strategy in STRATEGIES:
            decision = decide(grouped[pair.pair_id], strategy, repeats)
            winner = decision["winner"]
            rows.append({
                "pair_id": pair.pair_id,
                "question_id": pair.question_id,
                "strategy": strategy,
                **decision,
                "human_winner": pair.human_winner,
                "human_eligible": pair.human_winner is not None,
                "human_match": winner is not None and pair.human_winner is not None
                               and winner == pair.human_winner,
            })
    return rows


def summarize_strategy(rows):
    eligible = [row for row in rows if row["human_eligible"]]
    decided = [row for row in eligible if row["winner"] is not None]
    return {
        "pairs": len(rows),
        "decisions": sum(row["winner"] is not None for row in rows),
        "coverage": ratio(sum(row["winner"] is not None for row in rows), len(rows)),
        "human_eligible": len(eligible),
        "human_decided": len(decided),
        "human_coverage": ratio(len(decided), len(eligible)),
        "conditional_human_agreement": ratio(sum(row["human_match"] for row in decided), len(decided)),
        "correct_fraction_all_eligible": ratio(sum(row["human_match"] for row in eligible), len(eligible)),
        "reasons": dict(Counter(row["reason"] for row in rows)),
        "calls_per_pair": rows[0]["required_calls"] if rows else None,
    }


def mitigation_analysis(pairs, records, repeats, samples=2000, seed=42):
    positive_integer(samples, "mitigation bootstrap samples")
    rows = strategy_rows(pairs, records, repeats)
    results = {}
    rng = random.Random(seed)
    for strategy in STRATEGIES:
        selected = [row for row in rows if row["strategy"] == strategy]
        groups = defaultdict(list)
        for row in selected:
            groups[row["question_id"]].append(row)
        questions = sorted(groups)
        intervals = {metric: [] for metric in ("coverage", "conditional_human_agreement",
                                               "correct_fraction_all_eligible")}
        if len(questions) >= 2:
            for _ in range(samples):
                sample = [row for question in rng.choices(questions, k=len(questions))
                          for row in groups[question]]
                statistics = summarize_strategy(sample)
                for metric in intervals:
                    if statistics[metric] is not None:
                        intervals[metric].append(statistics[metric])
        results[strategy] = {
            **summarize_strategy(selected),
            "confidence_intervals": {
                metric: {"low": quantile(draws, .025) if draws else None,
                         "high": quantile(draws, .975) if draws else None,
                         "defined_samples": len(draws)}
                for metric, draws in intervals.items()
            },
        }
    return {
        "status": "exploratory; not a replacement for RS/PC/PF",
        "abstention_policy": "missing required calls, tied plurality or failed unanimity",
        "strategies": results,
        "decisions": rows,
    }
