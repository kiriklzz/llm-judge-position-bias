import contextlib
import io
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from helpers import document
from judgebias.analysis import analyze, inspect_run
from judgebias.providers import CompatibleJudge, JudgeConfig, ProviderError
from judgebias.runner import run
from judgebias.storage import atomic_json, read_journal


class TestJudge:
    def __init__(self, invalid=False, fail=False):
        self.calls = 0
        self.invalid = invalid
        self.fail = fail

    def evaluate(self, messages):
        self.calls += 1
        if self.fail:
            raise ProviderError("http_429", True)
        return {"text": 'unclear' if self.invalid else '{"winner":"A"}',
                "resolved_model": "test-fixture-only", "usage": {}, "finish_reason": "stop"}


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.data = self.root / "pairs.json"
        self.config = self.root / "config.json"
        self.output = self.root / "run"
        atomic_json(self.data, document())
        atomic_json(self.config, {"name": "fixture", "model": "fixture",
                                  "base_url": "http://localhost:11434/v1", "attempts": 2})

    def execute(self, **kwargs):
        with contextlib.redirect_stdout(io.StringIO()):
            return run(self.data, self.config, self.output, sleep=lambda _: None, **kwargs)

    def test_stop_and_resume_no_duplicate_terminal_records(self):
        judge = TestJudge()
        first = self.execute(judge=judge, max_calls=3)
        self.assertEqual(first["calls"], 3)
        second = self.execute(judge=judge)
        self.assertEqual(second["calls"], 9)
        self.assertEqual(self.execute(judge=judge)["calls"], 0)
        self.assertEqual(judge.calls, 12)
        manifest, pairs, records = inspect_run(self.output)
        self.assertEqual(len(records), 12)
        self.assertEqual(len({record["trial_id"] for record in records}), 12)

    def test_parallel_calls_share_limit_and_resume_without_duplicate_records(self):
        class SlowJudge:
            def __init__(self):
                self.lock = threading.Lock()
                self.active = self.peak = 0

            def evaluate(self, messages):
                with self.lock:
                    self.active += 1
                    self.peak = max(self.peak, self.active)
                time.sleep(.01)
                with self.lock:
                    self.active -= 1
                return {"text": '{"winner":"A"}', "usage": {}}

        judge = SlowJudge()
        first = self.execute(judge=judge, workers=4, max_calls=5)
        self.assertEqual(first["calls"], 5)
        self.assertGreater(judge.peak, 1)
        second = self.execute(judge=judge, workers=4)
        self.assertEqual(second["calls"], 7)
        _, _, records = inspect_run(self.output)
        self.assertEqual(len(records), 12)
        self.assertEqual(len({r["trial_id"] for r in records}), 12)
        self.assertEqual(self.execute(judge=judge, workers=4)["calls"], 0)

    def test_invalid_verdict_is_not_retried(self):
        judge = TestJudge(invalid=True)
        self.execute(judge=judge)
        self.assertEqual(judge.calls, 12)
        self.assertTrue(all(record["status"] == "invalid"
                            for record in read_journal(self.output / "judgments.jsonl")))
        self.assertEqual(self.execute(judge=judge, retry_errors=True)["calls"], 0)

    def test_transport_retry_budget_and_explicit_retry_errors(self):
        judge = TestJudge(fail=True)
        self.execute(judge=judge, max_calls=2)
        records = read_journal(self.output / "judgments.jsonl")
        self.assertEqual([record["attempt"] for record in records], [1, 2])
        working = TestJudge()
        self.execute(judge=working)
        self.assertEqual(working.calls, 11)
        self.execute(judge=working, retry_errors=True)
        self.assertEqual(working.calls, 12)

    def test_changed_settings_cannot_resume(self):
        self.execute(judge=TestJudge(), max_calls=1)
        with self.assertRaisesRegex(ValueError, "settings/data changed"):
            self.execute(judge=TestJudge(), repeats=2)

    def test_end_to_end_analysis_generates_json_csv_and_plot(self):
        self.execute(judge=TestJudge())
        output = self.root / "analysis"
        result = analyze(self.output, output, samples=20)
        self.assertEqual(result["summary"]["PF"], -1)
        self.assertFalse(result["provisional"])
        for name in ("summary.json", "pairs.csv", "report.md", "metrics.png", "metrics.svg"):
            self.assertGreater((output / name).stat().st_size, 0)

    def test_manifest_and_journal_tampering_rejected(self):
        self.execute(judge=TestJudge(), max_calls=1)
        path = self.output / "judgments.jsonl"
        record = json.loads(path.read_text())
        record["winner"] = "wrong"
        path.write_text(json.dumps(record) + "\n")
        with self.assertRaisesRegex(ValueError, "winner disagrees"):
            inspect_run(self.output)

    def test_config_rejects_remote_plaintext_and_embedded_credentials(self):
        for url in ("http://example.org/v1", "https://secret@example.org/v1", "https://x/v1?key=secret"):
            with self.assertRaises(ValueError):
                JudgeConfig("test", "test", url)

    def test_reasoning_effort_validation(self):
        config = JudgeConfig("test", "test", "https://openrouter.ai/api/v1", reasoning_effort="minimal")
        self.assertEqual(config.reasoning_effort, "minimal")
        with self.assertRaises(ValueError):
            JudgeConfig("test", "test", "https://openrouter.ai/api/v1",
                        reasoning_effort="minimal", reasoning_enabled=False)
        with self.assertRaises(ValueError):
            JudgeConfig("test", "test", "https://example.org/v1", reasoning_effort="minimal")

    def test_provider_wire_format_and_secret_is_not_in_result(self):
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps({"model": "resolved-test", "choices": [
                    {"message": {"content": '{"winner":"B"}'}, "finish_reason": "stop"}
                ]}).encode()

        with patch.dict("os.environ", {"JUDGE_API_KEY": "test-secret"}):
            with patch("judgebias.providers.urlopen", return_value=Response()) as request:
                judge = CompatibleJudge(JudgeConfig("test", "model-id", "https://example.org/v1"))
                result = judge.evaluate([{"role": "user", "content": "test"}])
                payload = json.loads(request.call_args.args[0].data)
                self.assertEqual(payload["model"], "model-id")
                self.assertFalse(payload["stream"])
                self.assertNotIn("test-secret", json.dumps(result))
                structured = CompatibleJudge(JudgeConfig(
                    "test", "model-id", "https://openrouter.ai/api/v1",
                    reasoning_effort="minimal", json_mode=True))
                structured.evaluate([{"role": "user", "content": "JSON verdict"}])
                payload = json.loads(request.call_args.args[0].data)
                self.assertEqual(payload["reasoning"], {"effort": "minimal"})
                self.assertEqual(payload["response_format"], {"type": "json_object"})
