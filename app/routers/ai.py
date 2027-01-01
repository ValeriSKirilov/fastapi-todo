import asyncio
import json
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.ai.agent import conversation_store, run_agent
from app.ai.security import confirmation_store
from app.ai.stt import STTModelLoadError, transcribe_audio
from app.ai.tools import MUTATING_ITEM_TOOLS, MUTATING_PROJECT_TOOLS, execute_tool
from app.config import settings
from app.database import get_db
from app.dependencies.auth import get_current_user, oauth2_scheme
from app.models.user import User
from app.schemas.ai import (
    ChatResponse,
    ConfirmationPayload,
    ConfirmRequest,
    Message,
    MutationFlags,
    TranscribeResponse,
    UsageInfo,
    UsageResponse,
)

logger = logging.getLogger(__name__)

ALLOWED_IMAGE_TYPES = frozenset(["image/png", "image/jpeg", "image/webp"])
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_AUDIO_TYPES = frozenset(["audio/webm", "video/webm"])
MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB
_transcribe_semaphore = asyncio.Semaphore(1)
router = APIRouter(prefix="/ai", tags=["ai"])


def calculate_estimated_cost(prompt_tokens: int, completion_tokens: int) -> float:
    cost = (prompt_tokens / 1_000_000) * settings.AI_REF_INPUT_COST_PER_1M + (
        completion_tokens / 1_000_000
    ) * settings.AI_REF_OUTPUT_COST_PER_1M
    return round(cost, 6)


def _build_usage_info(
    current_user: User, prompt_tokens: int = 0, completion_tokens: int = 0
) -> UsageInfo:
    return UsageInfo(
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_prompt_tokens=current_user.total_prompt_tokens,
        total_completion_tokens=current_user.total_completion_tokens,
        estimated_cost_usd=calculate_estimated_cost(
            current_user.total_prompt_tokens,
            current_user.total_completion_tokens,
        ),
    )


@router.post("/chat", response_model=ChatResponse)
async def chat(
    message: Annotated[Message, Form()],
    current_user: Annotated[User, Depends(get_current_user)],
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_db)],
    conversation_id: Annotated[str | None, Form()] = None,
    image: Annotated[UploadFile | None, File()] = None,
) -> ChatResponse:
    image_bytes: bytes | None = None
    image_mime: str | None = None

    if image is not None:
        try:
            if image.content_type not in ALLOWED_IMAGE_TYPES:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid image type. Allowed types: {', '.join(sorted(ALLOWED_IMAGE_TYPES))}",
                )

            image_bytes = await image.read(MAX_IMAGE_BYTES + 1)
            if len(image_bytes) > MAX_IMAGE_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail=f"Image size exceeds the maximum allowed size of {MAX_IMAGE_BYTES // (1024 * 1024)} MB.",
                )
            if not image_bytes:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Uploaded image file is empty.",
                )
            image_mime = image.content_type
        finally:
            await image.close()

    normalized_conv_id = conversation_id.strip() or None if conversation_id else None

    result = await run_agent(
        message=message,
        access_token=token,
        user_id=current_user.id,
        conversation_id=normalized_conv_id,
        image_bytes=image_bytes,
        image_mime=image_mime,
    )

    prompt_tokens = result["prompt_tokens"]
    completion_tokens = result["completion_tokens"]

    if prompt_tokens > 0 or completion_tokens > 0:
        db.execute(
            update(User)
            .where(User.id == current_user.id)
            .values(
                total_prompt_tokens=User.total_prompt_tokens + prompt_tokens,
                total_completion_tokens=User.total_completion_tokens
                + completion_tokens,
            )
        )
        db.commit()
        db.refresh(current_user)

    confirmation_data = result.get("confirmation")
    confirmation = (
        ConfirmationPayload(**confirmation_data) if confirmation_data else None
    )

    return ChatResponse(
        conversation_id=result["conversation_id"],
        reply=result["reply"],
        status=result["status"],
        confirmation=confirmation,
        mutated=MutationFlags(**result["mutated"]),
        usage=_build_usage_info(
            current_user,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        ),
    )


@router.get("/usage", response_model=UsageResponse)
def get_usage(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UsageResponse:
    return UsageResponse(
        total_prompt_tokens=current_user.total_prompt_tokens,
        total_completion_tokens=current_user.total_completion_tokens,
        estimated_cost_usd=calculate_estimated_cost(
            current_user.total_prompt_tokens,
            current_user.total_completion_tokens,
        ),
    )


@router.post("/transcribe", response_model=TranscribeResponse)
async def transcribe(
    audio: Annotated[UploadFile, File()],
    _current_user: Annotated[User, Depends(get_current_user)],
) -> TranscribeResponse:
    # Validate an uploaded audio/webm clip (max 10 MB) and transcribe it to English text off the event loop.
    try:
        base_mime = (audio.content_type or "").split(";")[0].strip().lower()
        if base_mime not in ALLOWED_AUDIO_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid audio type. Allowed types: {', '.join(sorted(ALLOWED_AUDIO_TYPES))}",
            )

        audio_bytes = await audio.read(MAX_AUDIO_BYTES + 1)
        if len(audio_bytes) > MAX_AUDIO_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"Audio size exceeds the maximum allowed size of {MAX_AUDIO_BYTES // (1024 * 1024)} MB.",
            )
        if not audio_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded audio file is empty.",
            )
    finally:
        await audio.close()

    try:
        async with _transcribe_semaphore:
            text = await run_in_threadpool(transcribe_audio, audio_bytes)
    except STTModelLoadError:
        logger.exception("Whisper model failed to load")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Speech-to-text service is currently unavailable. Please try again later.",
        )
    except Exception:
        logger.exception("Audio transcription failed")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not decode or transcribe the uploaded audio file.",
        )

    return TranscribeResponse(text=text)


def _build_confirmed_reply(tool_name: str, arguments: dict) -> str:
    if tool_name == "permanent_delete_item":
        return f"Permanently deleted task #{arguments.get('item_id')}."
    if tool_name == "delete_project":
        return f"Deleted project #{arguments.get('project_id')}."
    if tool_name == "delete_item":
        return f"Moved task #{arguments.get('item_id')} to Trash."
    return f"Confirmed and completed '{tool_name}'."


def _extract_tool_error(parsed: object) -> str:
    fallback = "The confirmed action could not be completed."
    if not isinstance(parsed, dict):
        return fallback

    data = parsed.get("data")
    if isinstance(data, dict):
        detail = data.get("detail") or data.get("error")
        if isinstance(detail, str) and detail.strip():
            return detail.strip()
        if isinstance(detail, list) and detail:
            return str(detail)

    error = parsed.get("error")
    if isinstance(error, str) and error.strip():
        return error.strip()

    if isinstance(data, str) and data.strip():
        return data.strip()

    return fallback


@router.post("/confirm/{confirmation_id}", response_model=ChatResponse)
async def confirm_action(
    confirmation_id: str,
    payload: ConfirmRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    token: Annotated[str, Depends(oauth2_scheme)],
) -> ChatResponse:
    pending = confirmation_store.consume(confirmation_id, current_user.id)
    if pending is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Confirmation request not found or expired.",
        )

    if not payload.approved:
        reply = f"Canceled: {pending.summary}"
        conversation_store.append_turn(
            current_user.id,
            pending.conversation_id,
            f"[Canceled action: {pending.tool_name}]",
            reply,
        )
        return ChatResponse(
            conversation_id=pending.conversation_id,
            reply=reply,
            status="ok",
            confirmation=None,
            mutated=MutationFlags(),
            usage=_build_usage_info(
                current_user,
                0,
                0,
            ),
        )

    tool_result_json = await execute_tool(
        pending.tool_name,
        pending.arguments,
        token,
    )
    try:
        tool_result = json.loads(tool_result_json)
    except json.JSONDecodeError:
        logger.error(
            "Tool '%s' returned invalid JSON: %s",
            pending.tool_name,
            tool_result_json,
        )
        return ChatResponse(
            conversation_id=pending.conversation_id,
            reply=f"Action failed: Tool '{pending.tool_name}' returned unexpected output.",
            status="error",
            confirmation=None,
            mutated=MutationFlags(),
            usage=_build_usage_info(current_user, 0, 0),
        )
    if not isinstance(tool_result, dict):
        logger.error(
            "Tool '%s' returned non-dict JSON: %s",
            pending.tool_name,
            tool_result_json,
        )
        return ChatResponse(
            conversation_id=pending.conversation_id,
            reply=f"Action failed: Tool '{pending.tool_name}' returned unexpected output.",
            status="error",
            confirmation=None,
            mutated=MutationFlags(),
            usage=_build_usage_info(current_user, 0, 0),
        )

    status_code = tool_result.get("status_code", None)
    if (
        isinstance(status_code, int)
        and not isinstance(status_code, bool)
        and 200 <= status_code < 300
    ):
        mutated = MutationFlags(
            items=pending.tool_name in MUTATING_ITEM_TOOLS,
            projects=pending.tool_name in MUTATING_PROJECT_TOOLS,
        )

        reply = _build_confirmed_reply(pending.tool_name, pending.arguments)

        conversation_store.append_turn(
            current_user.id,
            pending.conversation_id,
            f"[Approved action: {pending.tool_name}]",
            reply,
        )

        return ChatResponse(
            conversation_id=pending.conversation_id,
            reply=reply,
            status="ok",
            confirmation=None,
            mutated=mutated,
            usage=_build_usage_info(current_user, 0, 0),
        )
    else:
        error_detail = _extract_tool_error(tool_result)
        return ChatResponse(
            conversation_id=pending.conversation_id,
            reply=f"Action failed: {error_detail}",
            status="error",
            confirmation=None,
            mutated=MutationFlags(),
            usage=_build_usage_info(current_user, 0, 0),
        )
