"""Resumable execution with an immutable manifest and durable attempts."""

import time
import threading
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .domain import load_pairs, original_winner
from .protocol import SYSTEM, messages, parse_verdict, trial_plan
from .providers import CompatibleJudge, JudgeConfig, ProviderError
from .storage import append_record, atomic_json, fingerprint, read_json, read_journal, run_lock


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def make_manifest(dataset, config, repeats, seed):
    pairs = load_pairs(dataset)
    return {
        "schema_version": 1,
        "dataset_sha256": fingerprint(dataset),
        "pair_ids": [pair.pair_id for pair in pairs],
        "judge": config.to_dict(),
        "repeats": repeats,
        "plan_seed": seed,
        "prompt": SYSTEM,
        "protocol": "pairwise-json-v1",
        "software_version": "0.1.0",
    }


def check_records(records, trials):
    allowed = {trial.trial_id: trial for trial in trials}
    seen = set()
    for record in records:
        trial_id = record.get("trial_id")
        if trial_id not in allowed:
            raise ValueError("Journal contains a trial outside this manifest")
        trial = allowed[trial_id]
        for key, value in asdict(trial).items():
            if record.get(key) != value:
                raise ValueError(f"Journal trial metadata mismatch: {trial_id}")
        if record.get("status") not in {"ok", "invalid", "error"}:
            raise ValueError("Unknown journal status")
        if record["status"] in {"ok", "invalid"}:
            if trial_id in seen:
                raise ValueError("Duplicate terminal verdict in journal")
            seen.add(trial_id)
            parsed = parse_verdict(record.get("text"))
            expected_status = "ok" if parsed else "invalid"
            if record["status"] != expected_status or record.get("choice") != parsed:
                raise ValueError("Stored verdict disagrees with raw response")
            expected = original_winner(parsed, trial.order) if parsed else None
            if record.get("winner") != expected:
                raise ValueError("Stored winner disagrees with displayed answer order")
    return seen


def run(dataset_path, config_path, directory, repeats=3, seed=42, max_calls=None,
        retry_errors=False, judge=None, sleep=time.sleep, workers=1):
    if type(workers) is not int or workers < 1:
        raise ValueError("workers must be positive")
    dataset = read_json(dataset_path)
    pairs = load_pairs(dataset)
    config = JudgeConfig(**read_json(config_path))
    plan = trial_plan(pairs, repeats, seed)
    # Манифест фиксирует данные, промпт и настройки до первого вызова модели.
    manifest = make_manifest(dataset, config, repeats, seed)
    manifest["run_id"] = fingerprint(manifest)
    if max_calls is not None and (type(max_calls) is not int or max_calls < 1):
        raise ValueError("max_calls must be positive")
    directory = Path(directory)
    with run_lock(directory):
        manifest_path = directory / "manifest.json"
        # Продолжать можно только тот же эксперимент; новые условия требуют новой папки.
        if manifest_path.exists():
            if read_json(manifest_path) != manifest:
                raise ValueError("Run settings/data changed: create a new run directory")
            if read_json(directory / "dataset.json") != dataset:
                raise ValueError("Run dataset snapshot changed")
        else:
            if (directory / "judgments.jsonl").exists():
                raise ValueError("Journal exists without a manifest")
            atomic_json(directory / "dataset.json", dataset)
            atomic_json(manifest_path, manifest)
        records = read_journal(directory / "judgments.jsonl")
        terminal = check_records(records, plan)
        attempted = {record["trial_id"] for record in records}
        # ok и invalid уже завершены. Исчерпанные ошибки повторяются только по флагу.
        pending = [trial for trial in plan if trial.trial_id not in terminal
                   and (retry_errors or trial.trial_id not in attempted)]
        if not pending:
            return {"planned": len(plan), "terminal": len(terminal), "calls": 0}
        judge = judge or CompatibleJudge(config)
        by_id = {pair.pair_id: pair for pair in pairs}
        attempts = Counter(record["trial_id"] for record in records)
        calls = 0
        lock = threading.Lock()
        stopped = threading.Event()

        def execute(trial):
            nonlocal calls
            prompt = messages(by_id[trial.pair_id], trial.order)
            for retry in range(config.attempts):
                # Лимит вызовов общий для всех потоков, включая повторные попытки.
                with lock:
                    if stopped.is_set() or (max_calls is not None and calls >= max_calls):
                        return
                    calls += 1
                    call_number = calls
                    attempts[trial.trial_id] += 1
                    attempt = attempts[trial.trial_id]
                start = time.monotonic()
                record = {
                    **asdict(trial), "trial_id": trial.trial_id,
                    "run_id": manifest["run_id"], "attempt": attempt,
                    "started_at": utc_now(), "messages": prompt,
                }
                try:
                    response = judge.evaluate(prompt)
                except ProviderError as error:
                    record.update(status="error", error=error.code, retryable=error.retryable)
                    record["elapsed_seconds"] = time.monotonic() - start
                    with lock:
                        append_record(directory / "judgments.jsonl", record)
                    print(f"{call_number}: {trial.trial_id} error={error.code}", flush=True)
                    if not error.retryable:
                        stopped.set()
                        raise ValueError(f"Provider rejected request: {error.code}; see journal") from None
                    if retry + 1 < config.attempts:
                        # Пауза растёт после временных ошибок, но ограничена 30 секундами.
                        sleep(min(2 ** retry, 30))
                    continue
                except BaseException:
                    stopped.set()
                    raise
                choice = parse_verdict(response["text"])
                record.update(response)
                record.update(status="ok" if choice else "invalid", choice=choice,
                              winner=original_winner(choice, trial.order) if choice else None)
                record["elapsed_seconds"] = time.monotonic() - start
                with lock:
                    # Serialize append+fsync: concurrent responses must not interleave JSONL bytes.
                    append_record(directory / "judgments.jsonl", record)
                    terminal.add(trial.trial_id)
                print(f"{call_number}: {trial.trial_id} {record['status']}", flush=True)
                # Invalid outputs are observations, never regenerated until they look valid.
                break

        def execute_safely(trial):
            try:
                execute(trial)
            except BaseException:
                stopped.set()
                raise

        if workers == 1:
            for trial in pending:
                execute_safely(trial)
        else:
            with ThreadPoolExecutor(max_workers=workers) as executor:
                for _ in executor.map(execute_safely, pending):
                    pass
        return {"planned": len(plan), "terminal": len(terminal), "calls": calls}
