"""ChatClient protocol: the mock/real abstraction. Both return a validated AgentAnswer plus the tool trace."""

from typing import Protocol

from app.models import AgentResult, ChatMessage


class UpstreamError(Exception):
    """The LLM call failed or never produced a valid final answer -> HTTP 502."""


class ChatClient(Protocol):
    def answer(self, messages: list[ChatMessage]) -> AgentResult: ...
