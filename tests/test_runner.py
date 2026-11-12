import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from helpers import document
from judgebias.providers import CompatibleJudge, JudgeConfig, ProviderError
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








    def test_config_rejects_remote_plaintext_and_embedded_credentials(self):
        for url in ("http://example.org/v1", "https://secret@example.org/v1", "https://x/v1?key=secret"):
            with self.assertRaises(ValueError):
                JudgeConfig("test", "test", url)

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
