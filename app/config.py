from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str
    SECRET_KEY: str
    ALGORITHM: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int
    REFRESH_TOKEN_EXPIRE_DAYS: int
    FRONTEND_URL: str
    INTERNAL_API_KEY: str
    OLLAMA_BASE_URL: str
    OLLAMA_CHAT_MODEL: str
    OLLAMA_EMBED_MODEL: str
    INTERNAL_API_BASE_URL: str
    AI_CHAT_TIMEOUT_SECONDS: float = 90.0
    AI_REF_INPUT_COST_PER_1M: float = 0.15
    AI_REF_OUTPUT_COST_PER_1M: float = 0.60
    OLLAMA_EMBED_TIMEOUT_SECONDS: float = 30.0
    RAG_MAX_COSINE_DISTANCE: float = 0.52
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
