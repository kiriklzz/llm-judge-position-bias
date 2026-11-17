"""Execute the frozen disjoint extension using the existing runner and configs."""

import argparse
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from urllib.request import Request, urlopen

from judgebias.accounting import usage_summary
from judgebias.providers import CompatibleJudge, JudgeConfig, api_key
from judgebias.runner import run
from judgebias.storage import atomic_json, file_hash, fingerprint, read_json, read_journal

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "artifacts/extension-200"
NAMES = ("qwen", "deepseek", "gemini")


class BudgetStopped(RuntimeError):
    pass


class Budget:
    """Conservative local guard; the existing OpenRouter key limit is the hard cap."""

    reservation = Decimal("0.02")

    def __init__(self, limit, recorded=0):
        self.limit = Decimal(str(limit))
        assert self.limit.is_finite() and self.limit > 0
        self.recorded = Decimal(str(recorded))
        assert self.recorded.is_finite() and self.recorded >= 0
        self.account_delta = Decimal(0)
        self.active = 0
        self.missing_costs = 0
        self.lock = threading.Lock()

    def reserve(self):
        with self.lock:
            bound = max(self.recorded, self.account_delta) + (self.active + 1) * self.reservation
            if bound > self.limit:
                raise BudgetStopped("New-experiment spending guard reached")
            self.active += 1

    def finish(self, cost):
        try:
            amount = Decimal(str(cost))
            known = amount.is_finite() and amount >= 0
        except Exception:
            known = False
        with self.lock:
            self.active -= 1
            assert self.active >= 0
            self.recorded += amount if known else self.reservation
            self.missing_costs += not known

    def failed(self):
        with self.lock:
            self.active -= 1
            assert self.active >= 0

    def refresh(self, delta):
        value = Decimal(str(delta))
        assert value.is_finite()
        with self.lock:
            self.account_delta = max(Decimal(0), value)

    def snapshot(self):
        with self.lock:
            return {"new_spending_limit_usd": float(self.limit),
                    "reported_or_reserved_cost_usd": float(self.recorded),
                    "account_usage_delta_usd": float(self.account_delta),
                    "inflight_calls": self.active, "missing_cost_records": self.missing_costs}


def account():
    key = api_key("OPENROUTER_API_KEY", ROOT / "api_keys.py")
    if not key:
        raise ValueError("Missing OPENROUTER_API_KEY")
    request = Request("https://openrouter.ai/api/v1/key", headers={"Authorization": "Bearer " + key})
    with urlopen(request, timeout=20) as response:
        data = json.load(response)["data"]
    return {name: data.get(name) for name in ("usage", "limit", "limit_remaining")}


class GuardedJudge:
    def __init__(self, config, budget):
        self.judge, self.budget = CompatibleJudge(config), budget

    def evaluate(self, messages):
        self.budget.reserve()
        try:
            response = self.judge.evaluate(messages)
        except Exception:
            self.budget.failed()
            raise
        self.budget.finish((response.get("usage") or {}).get("cost"))
        return response


def progress(directory):
    path = directory / "judgments.jsonl"
    if not path.exists():
        return {"ok": 0, "invalid": 0, "error": 0}
    # Live monitoring may catch an unfinished final write; analysis reads the full journal strictly.
    complete_lines = path.read_bytes().split(b"\n")[:-1]
    counts = {"ok": 0, "invalid": 0, "error": 0}
    for line in complete_lines:
        counts[json.loads(line)["status"]] += 1
    return counts


def worker(name, condition, budget):
    suffix = "-t0" if condition == "t0" else ""
    config_path = ROOT / f"configs/openrouter-{name}{suffix}.json"
    config = JudgeConfig(**read_json(config_path))
    judge = GuardedJudge(config, budget)
    directory = ROOT / f"runs/extension-{condition}-{name}"
    try:
        # Only transport errors can be retried; invalid verdicts remain terminal observations.
        for cycle in range(3):
            result = run(ROOT / "data/extension-100.json", config_path, directory,
                         repeats=3, seed=42, retry_errors=cycle > 0, judge=judge)
            if result["terminal"] == 600:
                return {"state": "complete", **result}
        return {"state": "incomplete_transport_errors", **result}
    except BudgetStopped:
        return {"state": "spending_guard"}
    except Exception as error:
        return {"state": "failed", "error_type": type(error).__name__}


def self_test():
    budget = Budget("0.04")
    budget.reserve()
    budget.reserve()
    try:
        budget.reserve()
    except BudgetStopped:
        pass
    else:
        raise AssertionError("Concurrent reservations must be bounded")
    budget.finish("0.001")
    budget.failed()
    assert budget.snapshot()["reported_or_reserved_cost_usd"] == .001
    budget.refresh(.04)
    try:
        budget.reserve()
    except BudgetStopped:
        pass
    else:
        raise AssertionError("Authoritative usage must also stop spending")
    unknown = Budget(1)
    unknown.reserve()
    unknown.finish(None)
    assert unknown.snapshot()["missing_cost_records"] == 1
    assert unknown.snapshot()["reported_or_reserved_cost_usd"] == .02
    assert budget.snapshot()["inflight_calls"] == 0
    resumed = Budget("0.04", recorded="0.03")
    try:
        resumed.reserve()
    except BudgetStopped:
        pass
    else:
        raise AssertionError("Resume must include previously recorded spending")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="store_true", help="Make the authorized paid API calls")
    args = parser.parse_args()
    self_test()
    if not args.run:
        print("Budget guard self-checks passed; no network calls")
        return
    plan = read_json(OUTPUT / "plan.json")
    assert fingerprint(read_json(ROOT / "data/extension-100.json")) == plan["additional_dataset_sha256"]
    for path, digest in {**plan["original_file_sha256"], **plan["config_sha256"]}.items():
        assert file_hash(ROOT / path) == digest, path
    current = account()
    start_path = OUTPUT / "billing-start.json"
    if start_path.exists():
        start = read_json(start_path)
    else:
        atomic_json(start_path, current)
        start = current
    recorded = sum(usage_summary(read_journal(ROOT / f"runs/extension-{condition}-{name}/judgments.jsonl"))
                   ["reported_cost_usd"] or 0 for condition in ("main", "t0") for name in NAMES)
    budget = Budget(plan["soft_new_spending_limit_usd"], recorded=recorded)
    budget.refresh(current["usage"] - start["usage"])
    last_poll = time.monotonic()
    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = {f"{condition}-{name}": executor.submit(worker, name, condition, budget)
                   for condition in ("main", "t0") for name in NAMES}
        while True:
            if time.monotonic() - last_poll >= 30:
                try:
                    current = account()
                    budget.refresh(current["usage"] - start["usage"])
                except Exception as error:
                    print("Account poll unavailable:", type(error).__name__, flush=True)
                last_poll = time.monotonic()
            status = {"budget": budget.snapshot(), "runs": {}}
            for name, future in futures.items():
                row = progress(ROOT / f"runs/extension-{name}")
                status["runs"][name] = {**row, **(future.result() if future.done() else {"state": "running"})}
            atomic_json(OUTPUT / "status.json", status)
            if all(future.done() for future in futures.values()):
                break
            time.sleep(5)
    final = account()
    atomic_json(OUTPUT / "billing-end.json", final)
    print("Extension ended:", json.dumps(status), flush=True)


if __name__ == "__main__":
    main()
