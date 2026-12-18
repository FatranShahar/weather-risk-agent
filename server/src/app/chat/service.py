"""Request validation; delegates to the ChatClient."""

from app.chat.client import ChatClient
from app.models import ChatRequest, ChatResponse


class InvalidChatRequest(ValueError):
    """-> HTTP 400"""


class ChatService:
    def __init__(self, client: ChatClient) -> None:
        self.client = client

    def chat(self, request: ChatRequest) -> ChatResponse:
        if request.messages[-1].role != "user":
            raise InvalidChatRequest("The last message must be from the user.")
        answer = self.client.answer(request.messages).answer
        return ChatResponse(reply=answer.answer, structured=answer)
