"""ChatClient protocol: the mock/real abstraction. Both return a validated AgentAnswer."""

from typing import Protocol

from app.models import AgentAnswer, ChatMessage


class UpstreamError(Exception):
    """The LLM call failed or never produced a valid final answer -> HTTP 502."""


class ChatClient(Protocol):
    def answer(self, messages: list[ChatMessage]) -> AgentAnswer: ...
