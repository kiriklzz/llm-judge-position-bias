"""Question-cluster bootstrap and paired randomization; trials are not IID."""

import random
from collections import defaultdict
from statistics import mean

from .domain import positive_integer
from .metrics import aggregate

METRICS = ("RS", "PC", "PF", "human_agreement", "first_rate_decisive", "tie_rate")


def quantile(values, probability):
    if not values or not 0 <= probability <= 1:
        raise ValueError("Quantile requires observations and probability in [0, 1]")
    ordered = sorted(values)
    location = (len(ordered) - 1) * probability
    lower = int(location)
    upper = min(lower + 1, len(ordered) - 1)
    weight = location - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def question_groups(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[row["question_id"]].append(row)
    return dict(groups)


def cluster_bootstrap(rows, samples=2000, seed=42):
    positive_integer(samples, "bootstrap samples")
    groups = question_groups(rows)
    questions = sorted(groups)
    draws = {metric: [] for metric in METRICS}
    if len(questions) < 2:
        return {metric: {"low": None, "high": None, "defined_samples": 0}
                for metric in METRICS}
    rng = random.Random(seed)
    # Несколько пар могут относиться к одному вопросу и зависеть друг от друга.
    # Поэтому пересэмплируем вопросы целиком, со всеми относящимися к ним парами.
    for _ in range(samples):
        selected = rng.choices(questions, k=len(questions))
        sample = [row for question in selected for row in groups[question]]
        statistics = aggregate(sample)
        for metric in METRICS:
            if statistics[metric] is not None:
                draws[metric].append(statistics[metric])
    return {
        metric: {
            "low": quantile(values, 0.025) if values else None,
            "high": quantile(values, 0.975) if values else None,
            "defined_samples": len(values),
        }
        for metric, values in draws.items()
    }


def position_randomization(rows, samples=10000, seed=42):
    """Two-sided sign-flip test of mean question-level positional direction.

    H0: question-level direction is symmetric about zero. Each question receives
    equal weight. This is a different estimand from trial-weighted aggregate PF.
    """
    positive_integer(samples, "randomization samples")
    groups = question_groups(rows)
    effects = []
    for question in sorted(groups):
        statistic = aggregate(groups[question])["PF"]
        if statistic is not None:
            effects.append(statistic)
    if len(effects) < 2:
        return {"effect": None, "p_value": None, "questions": len(effects)}
    observed = mean(effects)
    rng = random.Random(seed)
    exceedances = 0
    for _ in range(samples):
        simulated = mean(effect * rng.choice((-1, 1)) for effect in effects)
        exceedances += abs(simulated) >= abs(observed) - 1e-12
    return {"effect": observed, "p_value": (exceedances + 1) / (samples + 1),
            "questions": len(effects), "samples": samples,
            "null": "symmetric question-level positional direction"}


def paired_comparison(left, right, metric="PC", samples=2000, seed=42):
    if metric not in METRICS:
        raise ValueError("Unsupported comparison metric")
    positive_integer(samples, "comparison samples")
    left_map = {row["pair_id"]: row for row in left}
    right_map = {row["pair_id"]: row for row in right}
    # Сравнение парное: берём ответы на те же пары данных в обеих сериях.
    common = sorted(left_map.keys() & right_map.keys())
    differences = defaultdict(list)
    for pair_id in common:
        a, b = left_map[pair_id], right_map[pair_id]
        if a["question_id"] != b["question_id"]:
            raise ValueError("Mismatched question IDs in paired comparison")
        # Use complete pairs so different missingness does not change support.
        if a["valid"] != a["planned"] or b["valid"] != b["planned"]:
            continue
        a_value, b_value = aggregate([a])[metric], aggregate([b])[metric]
        if a_value is not None and b_value is not None:
            differences[a["question_id"]].append(a_value - b_value)
    # Каждый вопрос получает один вес независимо от числа его пар.
    effects = [mean(values) for _, values in sorted(differences.items())]
    result = {"metric": metric, "direction": "left-minus-right",
              "estimand": "equal-weight mean of question-level mean pair differences",
              "common_pairs": len(common), "included_pairs": sum(map(len, differences.values())),
              "questions": len(effects)}
    if len(effects) < 2:
        return {**result, "effect": None, "low": None, "high": None, "p_value": None}
    observed = mean(effects)
    rng = random.Random(seed)
    draws = [mean(rng.choices(effects, k=len(effects))) for _ in range(samples)]
    exceedances = 0
    for _ in range(samples):
        simulated = mean(effect * rng.choice((-1, 1)) for effect in effects)
        exceedances += abs(simulated) >= abs(observed) - 1e-12
    return {**result, "effect": observed, "low": quantile(draws, .025),
            "high": quantile(draws, .975), "p_value": (exceedances + 1) / (samples + 1)}


def holm_adjust(p_values):
    """Holm correction for a declared family; undefined tests stay undefined."""
    # Холм корректирует p-value только внутри переданного семейства проверок.
    # Запоминаем индексы, чтобы вернуть значения в исходном порядке тестов.
    ordered = sorted((p, index) for index, p in enumerate(p_values) if p is not None)
    adjusted = [None] * len(p_values)
    previous = 0
    for rank, (p_value, index) in enumerate(ordered):
        if not 0 <= p_value <= 1:
            raise ValueError("p-value outside [0,1]")
        # Скорректированные значения не должны убывать по мере роста исходных p-value.
        previous = max(previous, min(1, (len(ordered) - rank) * p_value))
        adjusted[index] = previous
    return adjusted
