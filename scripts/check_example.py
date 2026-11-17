"""Check the saved illustrative example without an API key or network access."""

import argparse
import math
from pathlib import Path

from judgebias.domain import load_pairs, positive_integer
from judgebias.metrics import summarize
from judgebias.storage import atomic_json, read_json

ROOT = Path(__file__).resolve().parents[1]


def evaluate(document):
    pairs = load_pairs(document["dataset"])
    repeats = document["repeats"]
    positive_integer(repeats, "repeats")
    records = document["records"]
    expected = {(p.pair_id, order, r) for p in pairs
                for order in ("AB", "BA") for r in range(repeats)}
    observed = [(r["pair_id"], r["order"], r["repeat"]) for r in records]
    if len(observed) != len(set(observed)) or set(observed) != expected:
        raise ValueError("Example requires exactly one record for each planned trial")
    if any(r["status"] != "ok" for r in records):
        raise ValueError("The illustrative example requires valid verdicts")
    summary = summarize(pairs, records, repeats)["summary"]
    return {key: summary[key] for key in ("pairs", "questions", "RS", "PC", "PF", "human_agreement")}


def verify(actual, expected):
    if set(actual) != set(expected):
        raise ValueError("Expected-output fields differ from actual output")
    for key, value in actual.items():
        if not math.isclose(value, expected[key], rel_tol=0, abs_tol=1e-12):
            raise ValueError(f"Reference mismatch for {key}: {value} != {expected[key]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "examples/control/input.json")
    parser.add_argument("--expected", type=Path, default=ROOT / "examples/control/expected.json")
    parser.add_argument("--output", type=Path, default=ROOT / "artifacts/control-output.json")
    args = parser.parse_args()
    actual = evaluate(read_json(args.input))
    verify(actual, read_json(args.expected))
    atomic_json(args.output, actual)
    print("Reference output matches:", actual)


if __name__ == "__main__":
    main()
