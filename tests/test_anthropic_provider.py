"""Claude provider: request shape, strict schema, error mapping, and one web chat turn through it.

The Anthropic client is replaced by a fake; no network call is made.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from spa.ai import runner
from spa.ai.agent import AgentStep
from spa.core.llm.anthropic_provider import AnthropicProvider, strict_json_schema
from spa.core.llm.provider import (
    LLMConfigurationError,
    LLMInvalidOutputError,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
)
from tests.test_api import API
from tests.test_chat_api import _channel, client, spa  # noqa: F401  (fixtures)


class FakeClaude:
    """Stands in for ``anthropic.Anthropic``: records requests, returns scripted responses."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests: list[dict] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def message(text: str = "", stop_reason: str = "end_turn"):
    content = [SimpleNamespace(type="thinking", thinking="")]
    if text:
        content.append(SimpleNamespace(type="text", text=text))
    return SimpleNamespace(stop_reason=stop_reason, content=content, model="claude-opus-5-5",
                           usage=SimpleNamespace(input_tokens=900, output_tokens=40, cache_read_input_tokens=800))


def step(action: str, message_text: str | None = None, **arguments) -> str:
    fields = dict.fromkeys(("query", "service_id", "date", "full_name", "phone", "start", "employee_id", "reason"))
    fields.update(arguments)
    return json.dumps({"action": action, "arguments": fields, "message": message_text}, ensure_ascii=False)


def _status_error(cls, status: int):
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls("boom", response=httpx2.Response(status, request=request), body=None)


def test_agent_step_schema_is_strict():
    schema = strict_json_schema(AgentStep)
    objects = [schema, *schema.get("$defs", {}).values()]
    for node in objects:
        assert node["additionalProperties"] is False
        assert sorted(node["required"]) == sorted(node["properties"])
    assert "title" not in json.dumps(schema) and '"default"' not in json.dumps(schema)
    assert "reply" in json.dumps(schema["properties"]["action"])


def test_request_shape_and_parsing():
    fake = FakeClaude(message(step("search_services", query="chăm sóc da")))
    claude = AnthropicProvider(client=fake)
    result = claude.generate_structured("SYSTEM", "Khách: giá chăm sóc da?", AgentStep)
    assert result.action == "search_services" and result.arguments.given() == {"query": "chăm sóc da"}

    sent = fake.requests[0]
    assert sent["model"] == "claude-opus-5-5" and sent["max_tokens"] == 16000
    assert sent["system"] == [{"type": "text", "text": "SYSTEM", "cache_control": {"type": "ephemeral"}}]
    assert sent["messages"] == [{"role": "user", "content": "Khách: giá chăm sóc da?"}]
    assert sent["output_config"]["effort"] == "low"
    assert sent["output_config"]["format"] == {"type": "json_schema", "schema": strict_json_schema(AgentStep)}
    assert sent["betas"] == ["server-side-fallback-2026-07-01"] and sent["fallbacks"] == "default"
    assert "temperature" not in sent and "thinking" not in sent

    fake.responses.append(message("Dạ em chào chị."))
    assert claude.generate("SYSTEM", "hi") == "Dạ em chào chị."
    assert "format" not in fake.requests[1]["output_config"]


@pytest.mark.parametrize("response, error", [
    (message(stop_reason="refusal"), LLMProviderError),
    (message('{"action": "repl', stop_reason="max_tokens"), LLMInvalidOutputError),
    (message('{"action": "dance"}'), LLMInvalidOutputError),
    (message(""), LLMInvalidOutputError),
    (_status_error(anthropic.AuthenticationError, 401), LLMConfigurationError),
    (_status_error(anthropic.NotFoundError, 404), LLMConfigurationError),
    (_status_error(anthropic.RateLimitError, 429), LLMRateLimitError),
    (_status_error(anthropic.InternalServerError, 500), LLMProviderError),
    (anthropic.APITimeoutError(request=httpx2.Request("POST", "https://api.anthropic.com")), LLMTimeoutError),
])
def test_failures_become_provider_errors(response, error):
    claude = AnthropicProvider(client=FakeClaude(response))
    with pytest.raises(error):
        claude.generate_structured("SYSTEM", "hi", AgentStep)


def test_bad_effort_is_a_configuration_error():
    with pytest.raises(LLMConfigurationError):
        AnthropicProvider(effort="extreme", client=FakeClaude())


def test_web_chat_turn_through_claude(client, spa):
    """A customer asks for a price on the website; Claude looks it up and answers from the price list."""
    widget = _channel(client, spa, "webchat")["external_id"]
    started = client.post(f"{API}/public/webchat/{widget}/conversations", json={}).json()
    services = client.get(f"{API}/services", headers=spa["owner"]).json()

    fake = FakeClaude(
        message(step("search_services", query="chăm sóc da")),
        message(step("reply", "Dạ chăm sóc da bên em 60 phút, giá 500.000đ ạ.")),
    )
    runner.set_llm(AnthropicProvider(client=fake))
    url = f"{API}/public/webchat/conversations/{started['conversation_id']}/messages"
    headers = {"X-Chat-Token": started["token"]}
    client.post(url, headers=headers, json={"text": "Chăm sóc da giá bao nhiêu ạ?", "client_message_id": "c-00000001"})

    messages = client.get(url, headers=headers).json()
    assert [m["sender_type"] for m in messages] == ["customer", "ai"]
    assert messages[1]["text"] == "Dạ em là trợ lý ảo của Spa Demo ạ. Dạ chăm sóc da bên em 60 phút, giá 500.000đ ạ."
    # The second step saw the price list result from the first one.
    second_prompt = fake.requests[1]["messages"][0]["content"]
    assert services[0]["id"] in second_prompt and "500.000" in second_prompt


def test_on_response_sees_every_successful_call():
    seen = []
    claude = FakeClaude(message(step("reply", "Dạ")))
    provider = AnthropicProvider(client=claude, on_response=lambda response, seconds: seen.append((response.model, seconds)))
    provider.generate_structured("system", "user", AgentStep)
    assert len(seen) == 1 and seen[0][1] >= 0
