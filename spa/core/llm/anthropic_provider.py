"""Claude (Anthropic) provider for the chat assistant, using the official ``anthropic`` SDK.

* ``generate_structured`` uses structured outputs (``output_config.format``): the API only
  returns JSON that matches the schema, so the agent never gets prose or a code fence back.
* The system prompt is marked for prompt caching; it is the same for every step of every
  conversation of a spa, so repeated steps read it from cache.
* Server-side refusal fallback is on (``fallbacks: "default"``): if the model declines a
  request, the API re-runs it on a fallback model inside the same call.
* Errors are mapped to ``LLMProviderError`` subclasses; the agent then hands the
  conversation to staff instead of answering.

Credentials: ``ANTHROPIC_API_KEY`` from settings, or (when empty) whatever the SDK finds on
its own (``ANTHROPIC_API_KEY`` in the environment, or an ``ant auth login`` profile).
"""

from __future__ import annotations

import copy
import logging
from time import perf_counter
from collections.abc import Callable
from typing import Any, TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

from spa.core import metrics
from spa.core.llm.provider import (
    LLMConfigurationError,
    LLMInvalidOutputError,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
)

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

FALLBACK_BETA = "server-side-fallback-2026-07-01"
EFFORTS = ("low", "medium", "high", "xhigh", "max")


def strict_json_schema(model: type[BaseModel]) -> dict:
    """A pydantic model's JSON schema in the form structured outputs accept.

    Every object gets ``additionalProperties: false`` and lists all its properties as
    required (optional fields stay nullable, so the model sends ``null``); titles and
    defaults are dropped. Free-form ``dict`` fields cannot be expressed this way.
    """
    schema = copy.deepcopy(model.model_json_schema())

    def fix(node: Any) -> None:
        if isinstance(node, dict):
            node.pop("title", None)
            node.pop("default", None)
            if node.get("type") == "object":
                if node.get("additionalProperties") not in (None, False):
                    raise LLMConfigurationError(f"{model.__name__}: free-form objects are not supported")
                node["additionalProperties"] = False
                node["required"] = list(node.get("properties", {}))
            for value in node.values():
                fix(value)
        elif isinstance(node, list):
            for value in node:
                fix(value)

    fix(schema)
    return schema


class AnthropicProvider:
    provider_name = "anthropic"

    def __init__(
        self,
        *,
        model: str = "claude-opus-5-5",
        effort: str = "low",
        max_tokens: int = 16000,
        api_key: str = "",
        timeout_seconds: float = 60.0,
        max_retries: int = 2,
        client: Any | None = None,
        on_response: Callable[[Any, float], None] | None = None,
    ) -> None:
        """``on_response(response, latency_seconds)`` is called after every successful API call,
        before the stop reason is checked (the eval records served model, usage and truncation)."""
        if effort not in EFFORTS:
            raise LLMConfigurationError(f"ANTHROPIC_EFFORT must be one of {EFFORTS}")
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens
        self._schemas: dict[type, dict] = {}
        self._on_response = on_response
        if client is not None:
            self._client = client
        else:
            options: dict[str, Any] = {"timeout": timeout_seconds, "max_retries": max_retries}
            if api_key.strip():
                options["api_key"] = api_key.strip()
            self._client = anthropic.Anthropic(**options)

    # ------------------------------------------------------------------ public

    def generate(self, system_instruction: str, user_content: str) -> str:
        return self._call(system_instruction, user_content, None, "generate")

    def generate_structured(self, system_instruction: str, user_content: str, schema: type[T]) -> T:
        if schema not in self._schemas:
            self._schemas[schema] = strict_json_schema(schema)
        raw = self._call(system_instruction, user_content, self._schemas[schema], "generate_structured")
        try:
            return schema.model_validate_json(raw)
        except (ValidationError, ValueError) as exc:
            metrics.inc("llm_structured_output_invalid_total", {"provider": self.provider_name})
            raise LLMInvalidOutputError("Claude returned JSON that does not match the schema") from exc

    # ------------------------------------------------------------------ request

    def _call(self, system: str, user: str, json_schema: dict | None, operation: str) -> str:
        output_config: dict[str, Any] = {"effort": self.effort}
        if json_schema is not None:
            output_config["format"] = {"type": "json_schema", "schema": json_schema}
        started = perf_counter()
        labels = {"provider": self.provider_name, "operation": operation}
        try:
            response = self._client.beta.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": user}],
                output_config=output_config,
                betas=[FALLBACK_BETA],
                fallbacks="default",
            )
        except Exception as exc:
            error = _map_error(exc)
            metrics.inc("llm_requests_total", {**labels, "outcome": "error", "error_category": type(error).__name__})
            raise error from exc

        if self._on_response is not None:
            self._on_response(response, perf_counter() - started)
        metrics.inc("llm_requests_total", {**labels, "outcome": "success", "error_category": None})
        metrics.observe("llm_request_duration_seconds", perf_counter() - started, labels)
        usage = getattr(response, "usage", None)
        logger.info("llm request completed", extra={
            "operation": operation, "provider": self.provider_name, "model": getattr(response, "model", self.model),
            "latency_ms": round((perf_counter() - started) * 1000, 2), "stop_reason": response.stop_reason,
            "request_id": getattr(response, "_request_id", None),
            "input_tokens": getattr(usage, "input_tokens", None),
            "output_tokens": getattr(usage, "output_tokens", None),
            "cache_read_input_tokens": getattr(usage, "cache_read_input_tokens", None),
        })
        for kind in ("input_tokens", "output_tokens", "cache_read_input_tokens"):
            value = getattr(usage, kind, None)
            if isinstance(value, int) and value > 0:
                metrics.inc("llm_tokens_total", {"provider": self.provider_name, "kind": kind}, value)

        if response.stop_reason == "refusal":
            raise LLMProviderError("Claude declined the request")
        if response.stop_reason == "schema_enforcement_failed":
            raise LLMInvalidOutputError("Claude could not match the schema")
        if response.stop_reason == "max_tokens":
            raise LLMInvalidOutputError("Claude reply was cut off at max_tokens")
        text = "".join(block.text for block in response.content if getattr(block, "type", None) == "text")
        if not text.strip():
            raise LLMInvalidOutputError("Claude returned no text")
        return text


def _map_error(exc: Exception) -> LLMProviderError:
    # Most specific first: APITimeoutError is a kind of APIConnectionError.
    if isinstance(exc, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return LLMConfigurationError("Anthropic credentials are missing or not allowed")
    if isinstance(exc, anthropic.NotFoundError):
        return LLMConfigurationError("Unknown Claude model (check ANTHROPIC_MODEL)")
    if isinstance(exc, anthropic.RateLimitError):
        return LLMRateLimitError("Anthropic rate limit")
    if isinstance(exc, anthropic.BadRequestError):
        return LLMProviderError(f"Anthropic rejected the request: {getattr(exc, 'message', exc)}"[:300])
    if isinstance(exc, anthropic.APIStatusError):
        return LLMProviderError(f"Anthropic server error ({exc.status_code})")
    if isinstance(exc, anthropic.APITimeoutError):
        return LLMTimeoutError("Anthropic request timed out")
    if isinstance(exc, anthropic.APIConnectionError):
        return LLMProviderError("Cannot reach the Anthropic API")
    if isinstance(exc, LLMProviderError):
        return exc
    # Missing credentials are raised by the SDK before any request is sent.
    if isinstance(exc, (TypeError, anthropic.AnthropicError)):
        return LLMConfigurationError(f"Anthropic client is not configured: {exc}"[:300])
    return LLMProviderError(f"Unexpected Anthropic client error: {type(exc).__name__}")
