"""Pluggable REST LLM providers plus zero-key deterministic replay provider."""

import json
import os
from pathlib import Path
from typing import Any, Protocol

import httpx

DEFAULT_TRACE_PATH = Path(__file__).resolve().parent / "traces" / "coopfinance_run.json"


class LLMProvider(Protocol):
    """Protocol implemented by live REST providers and deterministic replay providers."""

    name: str

    def complete(self, system_prompt: str, user_prompt: str, role: str) -> str:
        """Return a completion string for the specified agent role."""
        ...


class GeminiProvider:
    """Google Gemini REST provider using httpx (no SDK package required)."""

    name = "gemini"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 60.0,
    ) -> None:
        self._api_key = api_key or os.environ.get("GEMINI_API_KEY", "")
        self._model = model or os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
        self._timeout = timeout

    def complete(self, system_prompt: str, user_prompt: str, role: str) -> str:
        if not self._api_key:
            raise RuntimeError("GEMINI_API_KEY is required for GeminiProvider.")
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._model}:generateContent"
        )
        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": f"[role={role}]\n{user_prompt}"}],
                }
            ],
            "generationConfig": {"temperature": 0.2},
        }
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self._api_key,
        }
        with httpx.Client(timeout=self._timeout) as client:
            response = client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data: dict[str, Any] = response.json()
        candidates = data.get("candidates", [])
        if not candidates:
            raise RuntimeError("Gemini API returned no candidates.")
        parts = candidates[0].get("content", {}).get("parts", [])
        return "".join(str(part.get("text", "")) for part in parts)


class OpenAIProvider:
    """OpenAI Chat Completions REST provider using httpx."""

    name = "openai"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 60.0,
    ) -> None:
        self._api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self._model = model or os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
        self._timeout = timeout

    def complete(self, system_prompt: str, user_prompt: str, role: str) -> str:
        if not self._api_key:
            raise RuntimeError("OPENAI_API_KEY is required for OpenAIProvider.")
        url = "https://api.openai.com/v1/chat/completions"
        payload: dict[str, Any] = {
            "model": self._model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"[role={role}]\n{user_prompt}"},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        with httpx.Client(timeout=self._timeout) as client:
            response = client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data: dict[str, Any] = response.json()
        choices = data.get("choices", [])
        if not choices:
            raise RuntimeError("OpenAI API returned no choices.")
        return str(choices[0].get("message", {}).get("content", ""))


class AnthropicProvider:
    """Anthropic Messages REST provider using httpx."""

    name = "anthropic"

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float = 60.0,
    ) -> None:
        self._api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self._model = model or os.environ.get(
            "ANTHROPIC_MODEL", "claude-3-5-sonnet-latest"
        )
        self._timeout = timeout

    def complete(self, system_prompt: str, user_prompt: str, role: str) -> str:
        if not self._api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is required for AnthropicProvider.")
        url = "https://api.anthropic.com/v1/messages"
        payload: dict[str, Any] = {
            "model": self._model,
            "max_tokens": 4096,
            "system": system_prompt,
            "messages": [
                {"role": "user", "content": f"[role={role}]\n{user_prompt}"},
            ],
        }
        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        with httpx.Client(timeout=self._timeout) as client:
            response = client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            data: dict[str, Any] = response.json()
        content = data.get("content", [])
        if not content:
            raise RuntimeError("Anthropic API returned empty content.")
        return "".join(
            str(block.get("text", ""))
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        )


class ReplayLLMProvider:
    """Deterministic zero-key provider that replays recorded swarm traces."""

    name = "replay"

    def __init__(self, trace_path: Path | str | None = None) -> None:
        resolved = Path(trace_path) if trace_path is not None else DEFAULT_TRACE_PATH
        self.trace_path = resolved
        raw = json.loads(resolved.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or "responses" not in raw:
            raise ValueError(f"Invalid replay trace format in {resolved}")
        self.trace_data: dict[str, Any] = raw
        self._responses: dict[str, list[Any]] = raw["responses"]
        self._cursors: dict[str, int] = {}

    def complete(self, system_prompt: str, user_prompt: str, role: str) -> str:
        _ = system_prompt, user_prompt
        role_entries = self._responses.get(role)
        if not role_entries:
            raise KeyError(f"No replay trace entries found for role '{role}'.")
        cursor = self._cursors.get(role, 0)
        index = min(cursor, len(role_entries) - 1)
        self._cursors[role] = cursor + 1
        entry = role_entries[index]
        if isinstance(entry, str):
            return entry
        return json.dumps(entry, ensure_ascii=False)


def create_provider(name: str, trace_path: Path | None = None) -> LLMProvider:
    """Instantiate an LLM provider by name."""
    normalized = name.strip().lower()
    if normalized == "replay":
        return ReplayLLMProvider(trace_path=trace_path)
    if normalized == "gemini":
        return GeminiProvider()
    if normalized == "openai":
        return OpenAIProvider()
    if normalized == "anthropic":
        return AnthropicProvider()
    raise ValueError(
        f"Unsupported provider '{name}'. Choose from: replay, gemini, openai, anthropic."
    )
