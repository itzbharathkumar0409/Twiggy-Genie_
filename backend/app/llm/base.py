"""Abstract LLM provider interface so Gemini can be swapped via env vars."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMResponse:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""


@dataclass
class ToolDefinition:
    name: str
    description: str
    parameters: dict[str, Any]


class LLMProvider(ABC):
    """Provider-agnostic interface for chat completion with function/tool calling."""

    provider_name: str = "unknown"

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if credentials/configuration allow live calls."""

    @abstractmethod
    def generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[ToolDefinition],
    ) -> LLMResponse:
        """Generate assistant text and/or structured tool calls."""
