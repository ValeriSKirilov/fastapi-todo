from fastapi import APIRouter, Depends
from ..ai.agent import  run_agent
from ..dependencies.auth import get_current_user, oauth2_scheme
from ..models.user import User
from ..schemas.ai import ChatRequest, ChatResponse

router = APIRouter(prefix="/ai", tags=["ai"])

@router.post("/chat", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    token: str = Depends(oauth2_scheme)
):
    result = await run_agent(payload.message, token)
    return result
