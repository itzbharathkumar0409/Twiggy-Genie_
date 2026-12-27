"""Structured domain errors shared by REST API, MCP server, and Genie agent."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Domain error with stable code, user-friendly message, and recovery hint."""

    def __init__(
        self,
        code: str,
        message: str,
        hint: str = "",
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint
        self.status_code = status_code
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
            "hint": self.hint,
        }
        if self.details:
            payload["details"] = self.details
        return payload
