"""Frozen T=1 follow-up; preserve old runs and account for changed Qwen precision."""

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from extend_experiment import Budget, BudgetStopped, GuardedJudge, account, progress
from judgebias.accounting import usage_summary
from judgebias.domain import load_pairs
from judgebias.protocol import SYSTEM, trial_plan
from judgebias.providers import JudgeConfig
from judgebias.runner import run
from judgebias.storage import atomic_json, file_hash, fingerprint, read_json, read_journal

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "artifacts/t1-control"
DATA = ROOT / "results/extension-200/data/combined-200.json"
NAMES = ("qwen", "deepseek", "gemini", "llama")


def prepare(limit):
    document = read_json(DATA)
    pairs = load_pairs(document)
    configs = {name: read_json(ROOT / f"configs/openrouter-{name}-t1.json") for name in NAMES}
    for name, config in configs.items():
        JudgeConfig(**config)
        if config["temperature"] != 1:
            raise ValueError(f"Expected T=1: {name}")
        if name != "llama":
            old = read_json(ROOT / f"configs/openrouter-{name}.json")
            changed = {key for key in old.keys() | config.keys() if old.get(key) != config.get(key)}
            allowed = {"temperature", "provider_only", "name"} if name == "qwen" else {"temperature"}
            if changed != allowed:
                raise ValueError(f"Unexpected control configuration changes: {name}: {changed}")
    specification = {
        "dataset_sha256": fingerprint(document), "dataset_file_sha256": file_hash(DATA),
        "pairs": len(pairs), "questions": len({p.question_id for p in pairs}),
        "repeats": 3, "plan_seed": 42, "prompt": SYSTEM, "configs": configs,
        "calls_per_run": len(trial_plan(pairs, 3, 42)),
        "new_calls_total": len(pairs) * 6 * len(NAMES), "spending_limit_usd": limit,
        "hypotheses": [
            "Compare T=1 with saved T=0 and T=0.7 for each existing judge.",
            "Compare Llama-3.1-8B with each existing judge at T=1.",
            "Analyze RS, PC, PF and human agreement without assuming the direction of effects.",
        ],
        "multiple_testing": "Separate Holm families: 24 temperature tests; 12 Llama/model tests.",
        "limitations": [
            "Qwen T=1 uses DeepInfra FP8; old T=0/0.7 used BF16. This is a combined change.",
            "Runs occur later than historical controls; service drift cannot be excluded.",
            "Our first-turn JSON-only prompt differs from the original Shi experiment.",
            "Llama-3.1-8B is in Shi et al. Table 2; same model family is not exact service reproduction.",
            "Spending guard is local and approximate; API key/account limits are authoritative.",
        ],
        "paper": "https://aclanthology.org/2025.ijcnlp-long.18.pdf",
    }
    path = OUTPUT / "plan.json"
    if path.exists():
        saved = read_json(path)
        if {k: v for k, v in saved.items() if k != "created_at"} != specification:
            raise ValueError("Frozen T=1 plan changed; use a separate experiment")
        return saved
    plan = {"created_at": datetime.now(timezone.utc).isoformat(), **specification}
    atomic_json(path, plan)
    return plan


def directory(name, condition="t1"):
    return ROOT / (f"runs/t1-control-{name}" if condition == "t1"
                   else f"runs/llama-control-{condition}")


def worker(name, budget, pilot, workers, condition="t1"):
    config_path = ROOT / f"configs/openrouter-{name}-{condition}.json"
    judge = GuardedJudge(JudgeConfig(**read_json(config_path)), budget)
    output = directory(name, condition)
    try:
        for cycle in range(3):
            result = run(DATA, config_path, output, repeats=3, seed=42,
                         max_calls=6 if pilot else None, retry_errors=cycle > 0, judge=judge,
                         workers=1 if pilot else (min(workers, 3) if name == "llama" else workers))
            if pilot or result["terminal"] == 1200:
                return {"state": "pilot" if pilot else "complete", **result}
        return {"state": "incomplete", **result}
    except BudgetStopped:
        return {"state": "spending_guard"}
    except Exception as error:
        # Credentials/provider bodies must never appear in experiment metadata.
        return {"state": "failed", "error_type": type(error).__name__}


def execute(plan, pilot, workers, supplement=False):
    current = account()  # Fail before paid calls if credentials are invalid.
    start_path = OUTPUT / "billing-start.json"
    if not start_path.exists():
        atomic_json(start_path, current)
    start = read_json(start_path)
    all_jobs = [(n, "t1") for n in NAMES] + [("llama", c) for c in ("t0", "t07")]
    jobs = all_jobs[4:] if supplement else all_jobs[:4]
    recorded = sum(usage_summary(read_journal(directory(n, c) / "judgments.jsonl"))
                   ["reported_cost_usd"] or 0 for n, c in all_jobs)
    budget = Budget(plan["spending_limit_usd"], recorded=recorded)
    budget.refresh(current["usage"] - start["usage"])
    last_poll = time.monotonic()
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {f"{n}-{c}": executor.submit(worker, n, budget, pilot, workers, c) for n, c in jobs}
        directories = {f"{n}-{c}": directory(n, c) for n, c in jobs}
        while True:
            if time.monotonic() - last_poll >= 20:
                try:
                    budget.refresh(account()["usage"] - start["usage"])
                except Exception:
                    pass  # Local reservations remain active if account polling fails.
                last_poll = time.monotonic()
            status = {"budget": budget.snapshot(), "runs": {
                n: {**progress(directories[n]),
                    **(f.result() if f.done() else {"state": "running"})}
                for n, f in futures.items()}}
            atomic_json(OUTPUT / ("llama-temperature-status.json" if supplement else "status.json"), status)
            if all(f.done() for f in futures.values()):
                break
            time.sleep(5)
    atomic_json(OUTPUT / ("llama-billing-end.json" if supplement else "billing-end.json"), account())
    print(json.dumps(status, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Make paid calls under the frozen plan")
    parser.add_argument("--pilot", action="store_true", help="At most six calls per model; same journals")
    parser.add_argument("--budget", type=float, default=1.8)
    parser.add_argument("--workers", type=int, default=6, help="Concurrent calls per model; Llama is capped at three")
    parser.add_argument("--llama-temperatures", action="store_true", help="Run the separately frozen Llama T=0/0.7 supplement")
    args = parser.parse_args()
    if not 0 < args.budget <= 2:
        parser.error("Authorized budget is at most $2")
    if args.workers < 1:
        parser.error("workers must be positive")
    plan = prepare(args.budget)
    if args.llama_temperatures:
        path = OUTPUT / "llama-temperature-plan.json"
        if not path.exists():
            atomic_json(path, read_json(ROOT / "results/t1-control/llama-temperature-plan.json"))
        additional = read_json(path)
        if additional["dataset_sha256"] != plan["dataset_sha256"]:
            raise ValueError("Llama supplement dataset changed")
        for condition, config in additional["configs"].items():
            if read_json(ROOT / f"configs/openrouter-llama-{condition}.json") != config:
                raise ValueError("Frozen Llama supplement configuration changed")
    if args.run:
        execute(plan, args.pilot, args.workers, args.llama_temperatures)
    else:
        print(json.dumps(additional if args.llama_temperatures else plan, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
