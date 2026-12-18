"""ChatClient protocol: the mock/real abstraction. Both return a validated AgentAnswer plus the tool trace."""

from typing import Protocol

from app.models import AgentResult, ChatMessage, ToolCall


class UpstreamError(Exception):
    """The LLM call failed or never produced a valid final answer -> HTTP 502.

    `trace` holds the tool calls made before the failure, so evals can show what the agent was doing."""

    def __init__(self, message: str, trace: list[ToolCall] | None = None) -> None:
        super().__init__(message)
        self.trace: list[ToolCall] = trace or []


class ChatClient(Protocol):
    def answer(self, messages: list[ChatMessage]) -> AgentResult: ...
