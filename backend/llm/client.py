"""
LLM client abstraction. `AnthropicClient` makes a real API call (needs ANTHROPIC_API_KEY and the `anthropic` package).
`ScriptedClient` is a deterministic TEST DOUBLE used only by tests; it must never be used to produce published results.
RINGTRACE_OFFLINE=1 hard-disables every model call, even if a key is present.
"""
import os
from typing import Callable, Protocol


class LLMClient(Protocol):
    def complete(self, system: str, user: str) -> str: ...


def offline() -> bool:
    return os.environ.get("RINGTRACE_OFFLINE", "") not in ("", "0", "false", "False")


class AnthropicClient:
    def __init__(self, model: str | None = None, timeout: float = 30.0):
        if offline():
            raise RuntimeError("RINGTRACE_OFFLINE is set: model calls are disabled")
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        try:
            import anthropic
        except ImportError as exc:
            raise RuntimeError("the 'anthropic' package is not installed (pip install -r requirements-llm.txt)") from exc
        self._client = anthropic.Anthropic(api_key=key, timeout=timeout)
        self.model = model or os.environ.get("RINGTRACE_LLM_MODEL", "claude-sonnet-5-5")

    def complete(self, system: str, user: str) -> str:
        msg = self._client.messages.create(model=self.model, max_tokens=1500, temperature=0, system=system,
                                           messages=[{"role": "user", "content": user}])
        return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")


class ScriptedClient:
    """TEST DOUBLE: returns what `fn` returns."""

    def __init__(self, fn: Callable[[str, str], str]):
        self.fn, self.calls = fn, []

    def complete(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        return self.fn(system, user)
