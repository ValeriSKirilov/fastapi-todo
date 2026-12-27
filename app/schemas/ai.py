from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints

Message = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]


class ChatRequest(BaseModel):
    message: Message


class ChatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reply: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
