"""Model clients for the TITAN PLE harness.

Model-agnostic by design: the competition evaluator injects the declared
model's endpoint and key through environment variables (``OPENAI_BASE_URL`` /
``MODEL_BASE_URL`` and ``OPENAI_API_KEY`` / ``MODEL_API_KEY``, plus
``MODEL_NAME``), so the same code runs any of the eleven Google-sponsored
``google-cloud/<id>`` models listed in the PLE repo's ``docs/models.md``.

No API key is ever hard-coded here. For a *local-only* run (never accepted for
submission) you may instead export ``GOOGLE_API_KEY`` / ``GEMINI_API_KEY`` /
``ANTHROPIC_API_KEY`` and point ``OPENAI_BASE_URL`` at an OpenAI-compatible
endpoint (the kit's Vertex proxy, or your own server). Those names are only
*read from the environment at runtime*; nothing is embedded in this repo.

`FakeModelClient` is a scripted stub used by ``offline_test.py`` so the agent
loop can be exercised with no Docker, no network, and no keys.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence


class MissingModelConfig(RuntimeError):
    """Raised when no model name / endpoint / key is available from the env."""


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # raw JSON string, as providers return it


@dataclass
class ModelReply:
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    # The assistant message dict to append verbatim to the conversation.
    # Preserving provider fields matters (e.g. Gemini thought signatures).
    assistant_message: dict[str, Any] = field(default_factory=dict)

    def to_assistant_message(self) -> dict[str, Any]:
        if self.assistant_message:
            return self.assistant_message
        msg: dict[str, Any] = {"role": "assistant", "content": self.content or ""}
        if self.tool_calls:
            msg["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.name, "arguments": tc.arguments},
                }
                for tc in self.tool_calls
            ]
        return msg


def _effort_for(model_name: str) -> str:
    override = os.environ.get("REASONING_EFFORT")
    if override:
        return override
    max_effort = ("claude", "glm", "gpt-6", "deepseek-v4")
    return "max" if any(m in model_name.lower() for m in max_effort) else "high"


def _first_env(*names: str) -> str | None:
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    return None


class OpenAICompatibleClient:
    """Calls the evaluator-injected OpenAI-compatible model endpoint.

    One attempt per call (the OpenAI SDK retries quick transient failures);
    longer backoff / context trimming lives in the harness loop.
    """

    def __init__(
        self,
        model_name: str | None = None,
        base_url: str | None = None,
        api_key: str | None = None,
        max_output_tokens: int | None = None,
        timeout_sec: float = 1800.0,
    ) -> None:
        self.model_name = model_name or os.environ.get("MODEL_NAME") or ""
        if not self.model_name:
            raise MissingModelConfig(
                "MODEL_NAME is not set. The evaluator sets it from "
                "submission.yaml's model_api; locally, set MODEL_NAME=<bare "
                "model id> (e.g. gemini-3.8-flash) or use FakeModelClient."
            )
        self.base_url = (
            base_url
            or _first_env("OPENAI_BASE_URL", "MODEL_BASE_URL")
            or None
        )
        # Order matters: evaluator-injected keys first, then local-only
        # provider keys a participant may export for local runs. Never log it.
        self._api_key = (
            api_key
            or _first_env(
                "OPENAI_API_KEY",
                "MODEL_API_KEY",
                "GOOGLE_API_KEY",
                "GEMINI_API_KEY",
                "ANTHROPIC_API_KEY",
            )
        )
        if not self._api_key:
            raise MissingModelConfig(
                "No model API key in the environment. The evaluator injects "
                "OPENAI_API_KEY/MODEL_API_KEY for the declared google-cloud "
                "model; locally, start kit/model_proxy (Vertex) and set "
                "MODEL_PROXY_KEY, or export GOOGLE_API_KEY/GEMINI_API_KEY/"
                "ANTHROPIC_API_KEY for a local-only run. Keys must never be "
                "committed to this repository."
            )
        self.max_output_tokens = (
            max_output_tokens
            or int(os.environ.get("MAX_OUTPUT_TOKENS", "32000"))
        )
        self.timeout_sec = timeout_sec
        self.effort = _effort_for(self.model_name)
        self._client = None  # built lazily so offline tests need no openai pkg

    def _sdk(self):
        if self._client is None:
            import openai  # deferred: evaluator image installs it via requirements

            kwargs: dict[str, Any] = {
                "api_key": self._api_key,
                "max_retries": 5,
                "timeout": self.timeout_sec,
            }
            if self.base_url:
                kwargs["base_url"] = self.base_url
            self._client = openai.AsyncOpenAI(**kwargs)
        return self._client

    def _marked(self, messages: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        """Claude prompt-caching markers (harmless no-op for other models)."""
        if "claude" not in self.model_name.lower():
            return list(messages)
        cache = {"type": "ephemeral"}
        out = list(messages)
        for i in {0, len(out) - 1}:
            if i < 0 or i >= len(out):
                continue
            msg, content = out[i], out[i].get("content")
            if isinstance(content, str) and content:
                out[i] = {**msg, "content": [{"type": "text", "text": content, "cache_control": cache}]}
            else:
                out[i] = {**msg, "cache_control": cache}
        return out

    async def complete(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]] | None = None,
        tool_choice: str = "auto",
    ) -> ModelReply:
        reply = await self._sdk().chat.completions.create(
            model=self.model_name,
            messages=self._marked(messages),
            tools=list(tools) if tools else None,
            tool_choice=tool_choice,
            reasoning_effort=self.effort,
            max_completion_tokens=self.max_output_tokens,
        )
        choice = reply.choices[0]
        message = choice.message
        usage: dict[str, Any] = {}
        if reply.usage:
            details = getattr(reply.usage, "prompt_tokens_details", None)
            usage = {
                "input_tokens": reply.usage.prompt_tokens or 0,
                "output_tokens": reply.usage.completion_tokens or 0,
                "cache_read_tokens": getattr(details, "cached_tokens", 0) or 0,
            }
        return ModelReply(
            content=message.content or "",
            tool_calls=[
                ToolCall(
                    id=tc.id,
                    name=tc.function.name,
                    arguments=tc.function.arguments or "{}",
                )
                for tc in (message.tool_calls or [])
            ],
            finish_reason=choice.finish_reason,
            usage=usage,
            assistant_message=message.model_dump(exclude_none=True),
        )


class FakeModelClient:
    """Scripted stub for offline tests: no network, no keys, deterministic.

    ``script`` is a queue of replies. Each item is either a dict
    ``{"content": str, "tool_calls": [{"name":..., "arguments": {...}|str}]}``
    or a callable ``(messages, tools, tool_choice) -> dict`` for replies that
    depend on context (e.g. the verifier round, detected via its system
    prompt). If the queue runs dry, a harmless closing reply is returned.
    """

    def __init__(
        self,
        script: Sequence[Any] = (),
        model_name: str = "fake-model",
        handler: Callable[..., dict[str, Any]] | None = None,
    ) -> None:
        self.model_name = model_name
        self._queue = list(script)
        self._handler = handler
        self.calls: list[dict[str, Any]] = []

    async def complete(
        self,
        messages: Sequence[dict[str, Any]],
        tools: Sequence[dict[str, Any]] | None = None,
        tool_choice: str = "auto",
    ) -> ModelReply:
        self.calls.append(
            {"n_messages": len(messages), "tool_choice": tool_choice,
             "n_tools": len(tools or [])}
        )
        if self._handler is not None:
            spec = self._handler(list(messages), tools, tool_choice)
        elif self._queue:
            spec = self._queue.pop(0)
            if callable(spec):
                spec = spec(list(messages), tools, tool_choice)
        else:
            spec = {"content": "Done (fake model, script exhausted)."}
        tool_calls: list[ToolCall] = []
        for i, tc in enumerate(spec.get("tool_calls") or []):
            import json

            args = tc.get("arguments", {})
            tool_calls.append(
                ToolCall(
                    id=tc.get("id") or f"fake-{len(self.calls)}-{i}",
                    name=tc["name"],
                    arguments=args if isinstance(args, str) else json.dumps(args),
                )
            )
        return ModelReply(
            content=spec.get("content") or "",
            tool_calls=tool_calls,
            finish_reason=spec.get("finish_reason"),
            usage={"input_tokens": 1, "output_tokens": 1, "cache_read_tokens": 0},
        )


def client_from_env() -> OpenAICompatibleClient:
    """Build the real client from evaluator/local environment variables."""
    return OpenAICompatibleClient()
