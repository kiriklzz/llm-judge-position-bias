"""Transparent planning estimates and actual usage accounting in USD."""

from decimal import Decimal

from .domain import positive_integer
from .protocol import messages


def nonnegative(value, name):
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a nonnegative finite number")
    result = Decimal(str(value))
    if not result.is_finite() or result < 0:
        raise ValueError(f"{name} must be a nonnegative finite number")
    return result


def token_cost(input_tokens, output_tokens, input_per_million, output_per_million,
               cached_tokens=0, cached_per_million=None):
    input_tokens = nonnegative(input_tokens, "input_tokens")
    output_tokens = nonnegative(output_tokens, "output_tokens")
    cached_tokens = nonnegative(cached_tokens, "cached_tokens")
    if cached_tokens > input_tokens:
        raise ValueError("Cached token count exceeds total prompt tokens")
    input_rate = nonnegative(input_per_million, "input price")
    output_rate = nonnegative(output_per_million, "output price")
    cache_rate = input_rate if cached_per_million is None else nonnegative(cached_per_million, "cache price")
    total = ((input_tokens - cached_tokens) * input_rate + cached_tokens * cache_rate
             + output_tokens * output_rate) / 1_000_000
    return float(total)


def estimate_budget(pairs, repeats, max_tokens, input_rate, output_rate, attempts=3):
    for name, value in (("repeats", repeats), ("max_tokens", max_tokens), ("attempts", attempts)):
        positive_integer(value, name)
    nonnegative(input_rate, "input price")
    nonnegative(output_rate, "output price")
    if not pairs:
        raise ValueError("Budget requires at least one pair")
    characters = sum(sum(len(message["content"]) for message in messages(pair, "AB")) for pair in pairs)
    calls = len(pairs) * 2 * repeats
    # English benchmark only: a range, never an exact tokenizer count or hard cap.
    low_input = characters * 2 * repeats / 5
    high_input = characters * 2 * repeats / 3
    short_output = calls * 20
    return {
        "planned_calls": calls,
        "prompt_characters_all_calls": characters * 2 * repeats,
        "estimated_input_tokens": {"low": round(low_input), "high": round(high_input)},
        "assumed_short_output_tokens_per_call": 20,
        "short_output_cost_usd": {
            "low": token_cost(low_input, short_output, input_rate, output_rate),
            "high": token_cost(high_input, short_output, input_rate, output_rate),
        },
        "max_output_per_call": max_tokens,
        "high_input_and_max_output_cost_usd": token_cost(high_input, calls * max_tokens, input_rate, output_rate),
        "all_attempts_same_size_scenario_usd": token_cost(
            high_input * attempts, calls * max_tokens * attempts, input_rate, output_rate),
        "rates_usd_per_million": {"input": input_rate, "output": output_rate},
        "limitations": ["3–5 characters/token is a heuristic for English, not a bound",
                        "reasoning tokens, changing prices and payment fees may add cost",
                        "cache discounts are ignored", "enforce a hard limit on the API key"],
    }


def usage_summary(records):
    terminal = [record for record in records if record["status"] in {"ok", "invalid"}]
    totals = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    costs = []
    token_records = 0
    providers = set()
    resolved_models = set()
    for record in terminal:
        usage = record.get("usage")
        if record.get("provider"):
            providers.add(record["provider"])
        if record.get("resolved_model"):
            resolved_models.add(record["resolved_model"])
        if not isinstance(usage, dict):
            continue
        valid_counts = True
        for field in totals:
            value = usage.get(field)
            if type(value) is not int or value < 0:
                valid_counts = False
            else:
                totals[field] += value
        token_records += valid_counts
        cost = usage.get("cost")
        if cost is not None:
            costs.append(nonnegative(cost, "recorded provider cost"))
    return {
        "terminal_calls": len(terminal),
        "calls_with_complete_token_counts": token_records,
        "token_totals_reported": totals,
        "calls_with_reported_cost": len(costs),
        "reported_cost_usd": float(sum(costs)) if costs else None,
        "cost_coverage": len(costs) / len(terminal) if terminal else None,
        "providers": sorted(providers),
        "resolved_models": sorted(resolved_models),
        "limitations": "Failed or interrupted requests may be billed without locally recorded usage; "
                       "the provider dashboard is authoritative.",
    }
