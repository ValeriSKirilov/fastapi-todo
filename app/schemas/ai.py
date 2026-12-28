from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Message = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]


class ConfirmationPayload(BaseModel):
    id: str
    action: str
    summary: str


class MutationFlags(BaseModel):
    items: bool = False
    projects: bool = False


class UsageInfo(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    estimated_cost_usd: float = 0.0


class ChatResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: str
    reply: str
    status: Literal["ok", "confirmation_required", "error"] = "ok"
    confirmation: ConfirmationPayload | None = None
    mutated: MutationFlags = Field(default_factory=MutationFlags)
    usage: UsageInfo = Field(default_factory=UsageInfo)


class ConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approved: bool


class UsageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_prompt_tokens: int
    total_completion_tokens: int
    estimated_cost_usd: float


class TranscribeResponse(BaseModel):
    text: str
