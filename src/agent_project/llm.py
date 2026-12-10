"""Model clients: an OpenAI-compatible client and a mock behind ModelClient."""

import base64
import json
import logging
import mimetypes
import os
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from dotenv import load_dotenv
from openai import BadRequestError, OpenAI

from agent_project.consts import (
    LOCAL_MODEL_TIMEOUT_S,
    MODEL_MAX_TOKENS,
    MODEL_TEMPERATURE,
    MODEL_TIMEOUT_S,
    OPENROUTER_BASE_URL,
    PROVIDER_LOCAL,
    PROVIDER_OPENROUTER,
)
from agent_project.usage_log import UsageRecord, append, current_workspace

# Chat-template tokens that some providers leak instead of a parsed tool call.
_TEMPLATE_MARKERS = ("<|channel>", "<tool_call|>", "<|tool_call>", "<end_of_turn>")
_SUMMED_USAGE = ("prompt_tokens", "completion_tokens", "total_tokens", "cost")


class ModelClient(Protocol):
    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        *,
        parallel_tool_calls: bool | None = None,
    ) -> dict[str, Any]: ...


def image_part(path: str | Path) -> dict[str, Any]:
    """Content part for a local image, used next to a text part in one message."""
    path = Path(path)
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    data = base64.b64encode(path.read_bytes()).decode()
    return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}}


def is_broken_reply(text: str | None, tool_calls: list | None) -> bool:
    """An empty reply or leaked template tokens is a provider failure."""
    if tool_calls:
        return False
    return not (text or "").strip() or any(m in text for m in _TEMPLATE_MARKERS)


@dataclass(frozen=True)
class ModelProfile:
    """What the selected model can do. The agent loop degrades when it cannot."""

    supports_tools: bool = True
    supports_vision: bool = True


def profile_of(client: object) -> ModelProfile:
    """Clients without a profile (mocks, third-party) are assumed capable."""
    profile = getattr(client, "profile", None)
    return profile if isinstance(profile, ModelProfile) else ModelProfile()


def _usage_mapping(usage: Any) -> dict[str, Any] | None:
    """Token fields as a dict. None when the server sent no usage block."""
    if usage is None:
        return None
    if isinstance(usage, dict):
        return usage
    dump = getattr(usage, "model_dump", None)
    if callable(dump):
        dumped = dump()
        if isinstance(dumped, dict):
            return dumped
    return {
        key: getattr(usage, key, None)
        for key in ("prompt_tokens", "completion_tokens", "total_tokens", "cost")
    }


def _usage_int(usage: dict[str, Any] | None, key: str) -> int | None:
    if usage is None:
        return None
    value = usage.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _usage_cost(usage: dict[str, Any] | None) -> float | None:
    if usage is None:
        return None
    value = usage.get("cost")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _tool_call_dict(call: Any, index: int) -> dict[str, Any]:
    """Normalize a tool call: local servers may omit the id or send a dict."""
    arguments = call.function.arguments
    if isinstance(arguments, dict):
        arguments = json.dumps(arguments, ensure_ascii=False)
    return {
        "id": call.id or f"call_{index}",
        "name": call.function.name,
        "arguments": arguments or "{}",
    }


class OpenAICompatClient:
    """Chat client for any OpenAI-compatible endpoint (OpenRouter, custom, local)."""

    def __init__(
        self,
        model: str | None = None,
        max_tokens: int = MODEL_MAX_TOKENS,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        provider: str = PROVIDER_OPENROUTER,
        timeout: float | None = None,
        temperature: float = MODEL_TEMPERATURE,
        profile: ModelProfile | None = None,
        usage_sink: Callable[[UsageRecord], None] | None = None,
    ) -> None:
        load_dotenv()
        self.provider = provider
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.profile = profile or ModelProfile()
        env_key = os.getenv("OPENROUTER_API_KEY")
        resolved_key = api_key if api_key is not None else env_key
        resolved_model = model or os.getenv("MODEL_NAME")
        resolved_base = base_url or OPENROUTER_BASE_URL
        if provider == PROVIDER_OPENROUTER:
            resolved_base = OPENROUTER_BASE_URL
        if not resolved_key or not resolved_model:
            raise ValueError("Set the API key and model before running the agent.")
        if timeout is None:
            timeout = (
                LOCAL_MODEL_TIMEOUT_S if provider == PROVIDER_LOCAL else MODEL_TIMEOUT_S
            )
        self.model = resolved_model
        self._usage_sink = append if usage_sink is None else usage_sink
        self.client = OpenAI(
            api_key=resolved_key,
            base_url=resolved_base,
            timeout=timeout,
            max_retries=1,
        )

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        *,
        parallel_tool_calls: bool | None = None,
    ) -> dict[str, Any]:
        request: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if self.provider == PROVIDER_OPENROUTER:
            request["extra_body"] = {"usage": {"include": True}}
        if tools:
            request["tools"] = tools
            if parallel_tool_calls is not None:
                request["parallel_tool_calls"] = parallel_tool_calls

        started = time.perf_counter()
        response = self._create(request)
        self._record(response)
        usage = response.usage.model_dump() if response.usage else {}
        retried_after = None
        message = response.choices[0].message
        if is_broken_reply(message.content, message.tool_calls):
            # Retry once. On OpenRouter the next try skips the failing provider.
            retried_after = getattr(response, "provider", None)
            if self.provider == PROVIDER_OPENROUTER and retried_after:
                request["extra_body"] = {
                    **request["extra_body"],
                    "provider": {"ignore": [retried_after]},
                }
            response = self._create(request)
            self._record(response)
            message = response.choices[0].message
            retry_usage = response.usage.model_dump() if response.usage else {}
            for key in _SUMMED_USAGE:
                usage[key] = (usage.get(key) or 0) + (retry_usage.get(key) or 0)

        return {
            "text": message.content,
            "tool_calls": [
                _tool_call_dict(call, index)
                for index, call in enumerate(message.tool_calls or [])
            ],
            "finish_reason": response.choices[0].finish_reason,
            "model": response.model,
            "provider": getattr(response, "provider", None),
            "retried_after": retried_after,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "usage": usage,
        }

    def _record(self, response: Any) -> None:
        """Write one usage line for this response. A failure stays inside the call."""
        try:
            usage = _usage_mapping(getattr(response, "usage", None))
            upstream = getattr(response, "provider", None)
            self._usage_sink(
                UsageRecord(
                    ts=datetime.now().astimezone().isoformat(timespec="seconds"),
                    provider=self.provider,
                    model=getattr(response, "model", None) or self.model,
                    prompt_tokens=_usage_int(usage, "prompt_tokens"),
                    completion_tokens=_usage_int(usage, "completion_tokens"),
                    total_tokens=_usage_int(usage, "total_tokens"),
                    workspace=current_workspace(),
                    upstream=upstream if isinstance(upstream, str) else "",
                    cost=_usage_cost(usage),
                )
            )
        except Exception:  # noqa: BLE001 - a usage failure must not break the call
            logging.getLogger(__name__).warning("usage was not recorded", exc_info=True)

    def _create(self, request: dict[str, Any]) -> Any:
        """Send the request. A provider that rejects parallel_tool_calls gets none."""
        try:
            return self.client.chat.completions.create(**request)
        except BadRequestError:
            if "parallel_tool_calls" not in request:
                raise
            plain = {k: v for k, v in request.items() if k != "parallel_tool_calls"}
            return self.client.chat.completions.create(**plain)


class OpenRouterClient(OpenAICompatClient):
    """Backward-compatible name for the generic client."""


class MockClient:
    def __init__(self, responses: list[dict[str, Any]]) -> None:
        self.responses = deque(responses)

    def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        *,
        parallel_tool_calls: bool | None = None,
    ) -> dict[str, Any]:
        del messages, tools, parallel_tool_calls
        if not self.responses:
            raise RuntimeError("Mock response queue is empty")
        return self.responses.popleft()
