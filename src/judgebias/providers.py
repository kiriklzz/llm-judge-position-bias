"""OpenAI-compatible HTTP transport; no provider SDK is needed."""

import importlib.util
import json
import math
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .domain import positive_integer, required_text


@dataclass(frozen=True)
class JudgeConfig:
    name: str
    model: str
    base_url: str
    api_key_env: str = "JUDGE_API_KEY"
    temperature: float = 0.7
    max_tokens: int = 256
    timeout: int = 120
    attempts: int = 3
    provider_only: list[str] | None = None
    reasoning_enabled: bool | None = None
    reasoning_effort: str | None = None
    json_mode: bool = False

    def __post_init__(self):
        for field in ("name", "model", "base_url", "api_key_env"):
            required_text(getattr(self, field), field)
        if type(self.json_mode) is not bool:
            raise ValueError("json_mode must be a boolean")
        url = urlsplit(self.base_url)
        if url.scheme not in {"http", "https"} or not url.hostname:
            raise ValueError("base_url must be an HTTP(S) endpoint")
        if url.username or url.password or url.query or url.fragment:
            raise ValueError("Do not embed credentials, queries or fragments in base_url")
        if url.scheme == "http" and url.hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("Remote API endpoints must use HTTPS")
        for field in ("max_tokens", "timeout", "attempts"):
            positive_integer(getattr(self, field), field)
        if (isinstance(self.temperature, bool) or not isinstance(self.temperature, (int, float))
                or not math.isfinite(self.temperature) or not 0 <= self.temperature <= 2):
            raise ValueError("temperature must be finite and between 0 and 2")
        if self.reasoning_enabled is not None and type(self.reasoning_enabled) is not bool:
            raise ValueError("reasoning_enabled must be a boolean or null")
        if self.reasoning_effort not in {None, "minimal", "low", "medium", "high"}:
            raise ValueError("Unsupported reasoning effort")
        if self.reasoning_effort is not None and self.reasoning_enabled is not None:
            raise ValueError("Set reasoning_enabled or reasoning_effort, not both")
        if self.provider_only is not None:
            if not isinstance(self.provider_only, list) or not self.provider_only:
                raise ValueError("provider_only must be a nonempty list")
            for provider in self.provider_only:
                required_text(provider, "provider slug")
        if (self.provider_only is not None or self.reasoning_enabled is not None
                or self.reasoning_effort is not None):
            if url.hostname != "openrouter.ai":
                raise ValueError("Provider routing and reasoning options require OpenRouter")

    def to_dict(self):
        result = asdict(self)
        if self.reasoning_effort is None:
            result.pop("reasoning_effort")
        if not self.json_mode:
            result.pop("json_mode")
        return result


def api_key(name, file="api_keys.py"):
    # Переменная окружения имеет приоритет над локальным файлом ключей.
    value = os.environ.get(name)
    if value:
        return value
    path = Path(file)
    if path.exists():
        spec = importlib.util.spec_from_file_location("local_api_keys", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        value = getattr(module, "API_KEYS", {}).get(name)
        if value:
            return value
    return None


class ProviderError(Exception):
    def __init__(self, code, retryable):
        super().__init__(code)
        self.code = code
        self.retryable = retryable


class CompatibleJudge:
    def __init__(self, config):
        self.config = config
        self.key = api_key(config.api_key_env)
        local = urlsplit(config.base_url).hostname in {"localhost", "127.0.0.1", "::1"}
        if not self.key and not local:
            raise ValueError(f"Missing {config.api_key_env}: environment or api_keys.py")

    def evaluate(self, messages):
        payload = {
            "model": self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
            "stream": False,
        }
        # Закрепляем маршрут без резервного провайдера, чтобы не смешивать условия.
        if self.config.provider_only:
            payload["provider"] = {"only": self.config.provider_only, "allow_fallbacks": False,
                                   "require_parameters": True}
        if self.config.reasoning_enabled is not None:
            payload["reasoning"] = {"enabled": self.config.reasoning_enabled}
        if self.config.reasoning_effort is not None:
            payload["reasoning"] = {"effort": self.config.reasoning_effort}
        if self.config.json_mode:
            payload["response_format"] = {"type": "json_object"}
        headers = {"Content-Type": "application/json", "User-Agent": "judgebias/0.1"}
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        request = Request(self.config.base_url.rstrip("/") + "/chat/completions",
                          data=json.dumps(payload).encode(), headers=headers, method="POST")
        try:
            with urlopen(request, timeout=self.config.timeout) as response:
                body = json.load(response)
        except HTTPError as error:
            # Do not persist provider error bodies: they may echo credentials.
            raise ProviderError(f"http_{error.code}", error.code in {408, 429} or error.code >= 500) from None
        except (URLError, TimeoutError, OSError):
            raise ProviderError("connection_error", True) from None
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ProviderError("non_json_response", False) from None
        try:
            choice = body["choices"][0]
            text = choice["message"]["content"]
            if not isinstance(text, str):
                raise ValueError("Missing text")
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("unsupported_response_shape", False) from None
        # Сохраняем исходный текст и сведения сервиса; вердикт разбирается в runner.
        return {
            "text": text,
            "resolved_model": body.get("model"),
            "usage": body.get("usage"),
            "finish_reason": choice.get("finish_reason"),
            "provider": body.get("provider"),
            "response_id": body.get("id"),
        }
