"""Connections to language models. Each sends the facts, and nothing else, to one configured address."""

import json
import urllib.error
import urllib.request
from typing import Any, Protocol
from urllib.parse import urlsplit

from breachgrid.assistant.rules import ANSWER_SCHEMA, INSTRUCTIONS
from breachgrid.platform.settings import Settings, is_loopback

TIMEOUT = 120  # a model on an ordinary computer is slow
MAX_RESPONSE = 1024 * 1024


class ModelUnavailable(Exception):
    pass


class Provider(Protocol):
    model: str
    url: str

    def ask(self, question: str) -> str: ...


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect could carry the key and the alert to another host."""

    def redirect_request(self, *_: Any, **__: Any) -> None:
        return None


def _post(url: str, body: dict[str, Any], headers: dict[str, str]) -> Any:
    data = json.dumps(body).encode()
    request = urllib.request.Request(url, data, {"Content-Type": "application/json", **headers})  # noqa: S310
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=TIMEOUT) as response:
            return json.loads(response.read(MAX_RESPONSE))
    except urllib.error.HTTPError as error:
        error.close()
        raise ModelUnavailable(f"HTTP {error.code}") from None
    except (OSError, ValueError) as error:
        raise ModelUnavailable(type(error).__name__) from None


class Ollama:
    """A free model that runs on your own computer."""

    def __init__(self, url: str, model: str) -> None:
        self.url, self.model = url, model

    def ask(self, question: str) -> str:
        body = {
            "model": self.model,
            "stream": False,
            "format": ANSWER_SCHEMA,
            "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 800},
            "messages": [{"role": "system", "content": INSTRUCTIONS}, {"role": "user", "content": question}],
        }
        answer = _post(f"{self.url}/api/chat", body, {})
        try:
            return str(answer["message"]["content"])
        except (KeyError, TypeError):
            raise ModelUnavailable("unexpected answer") from None


class Anthropic:
    def __init__(self, url: str, model: str, key: str) -> None:
        self.url, self.model, self._key = url, model, key

    def ask(self, question: str) -> str:
        body = {
            "model": self.model,
            "max_tokens": 2000,
            "system": INSTRUCTIONS,
            "messages": [{"role": "user", "content": question}],
        }
        answer = _post(
            f"{self.url}/v1/messages", body, {"x-api-key": self._key, "anthropic-version": "2023-06-01"}
        )
        try:
            return "".join(block["text"] for block in answer["content"] if block["type"] == "text")
        except (KeyError, TypeError):
            raise ModelUnavailable("unexpected answer") from None


def provider_from(settings: Settings) -> Provider | None:
    if settings.ai_provider == "ollama":
        return Ollama(settings.ai_url, settings.ai_model)
    if settings.ai_provider == "anthropic":
        return Anthropic(settings.ai_url, settings.ai_model, settings.ai_api_key.get_secret_value())
    return None


def host_of(provider: Provider) -> str:
    return urlsplit(provider.url).hostname or ""


def leaves_computer(provider: Provider) -> bool:
    return not is_loopback(host_of(provider))
