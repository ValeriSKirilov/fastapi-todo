from openai import AsyncOpenAI

from app.config import settings

client = AsyncOpenAI(
    base_url=settings.OLLAMA_BASE_URL,
    api_key="ollama",
    timeout=settings.AI_CHAT_TIMEOUT_SECONDS,
)
