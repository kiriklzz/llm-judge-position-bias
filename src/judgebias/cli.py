"""Explicit commands keep dataset preparation, API calls and analysis separate."""

import argparse
import json
import sys

from .analysis import analyze, compare
from .accounting import estimate_budget
from .dataset import prepare
from .domain import load_pairs
from .providers import JudgeConfig
from .protocol import trial_plan
from .runner import make_manifest, run
from .storage import read_json


def parser():
    root = argparse.ArgumentParser(description="MT-Bench LLM judge position-bias experiments")
    commands = root.add_subparsers(dest="command", required=True)
    data = commands.add_parser("prepare", help="Download human split and select unique first-turn pairs")
    data.add_argument("--raw", default="data/raw")
    data.add_argument("--output", default="data/pairs.json")
    data.add_argument("--count", type=int, default=100)
    data.add_argument("--seed", type=int, default=42)
    for name in ("plan", "run", "budget"):
        command = commands.add_parser(name)
        command.add_argument("--data", default="data/pairs.json")
        command.add_argument("--config", required=True)
        command.add_argument("--repeats", type=int, default=3)
        command.add_argument("--seed", type=int, default=42)
        if name == "budget":
            command.add_argument("--input-price", type=float, required=True, help="USD / million input tokens")
            command.add_argument("--output-price", type=float, required=True, help="USD / million output tokens")
        if name == "run":
            command.add_argument("--output", required=True)
            command.add_argument("--max-calls", type=int)
            command.add_argument("--retry-errors", action="store_true")
    analysis = commands.add_parser("analyze")
    analysis.add_argument("--run", required=True)
    analysis.add_argument("--output", required=True)
    comparison = commands.add_parser("compare")
    comparison.add_argument("--left", required=True, help="Left summary.json")
    comparison.add_argument("--right", required=True, help="Right summary.json")
    comparison.add_argument("--output", required=True)
    for command in (analysis, comparison):
        command.add_argument("--samples", type=int, default=2000)
        command.add_argument("--seed", type=int, default=42)
    return root


def main(argv=None):
    arguments = parser().parse_args(argv)
    try:
        if arguments.command == "prepare":
            result = prepare(arguments.raw, arguments.output, arguments.count, arguments.seed)
            output = {"selection": result["selection"], "source": result["source"]}
        elif arguments.command in {"plan", "budget"}:
            dataset = read_json(arguments.data)
            config = JudgeConfig(**read_json(arguments.config))
            pairs = load_pairs(dataset)
            trials = trial_plan(pairs, arguments.repeats, arguments.seed)
            output = {"planned_calls": len(trials), "pairs": len(pairs),
                      "manifest": make_manifest(dataset, config, arguments.repeats, arguments.seed)}
            if arguments.command == "budget":
                output = estimate_budget(pairs, arguments.repeats, config.max_tokens,
                                         arguments.input_price, arguments.output_price, config.attempts)
        elif arguments.command == "run":
            output = run(arguments.data, arguments.config, arguments.output, arguments.repeats,
                         arguments.seed, arguments.max_calls, arguments.retry_errors)
        elif arguments.command == "analyze":
            output = analyze(arguments.run, arguments.output, arguments.samples, arguments.seed)["summary"]
        else:
            output = compare(arguments.left, arguments.right, arguments.output,
                             arguments.samples, arguments.seed)
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False))
    return 0
