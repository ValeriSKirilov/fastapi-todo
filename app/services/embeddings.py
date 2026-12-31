import logging
import threading

import httpx
from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.models.item import Item

MAX_EMBED_CHARS = 4000
EMBEDDING_DIM = 768

_embed_client: httpx.Client | None = None
_embed_client_lock = threading.Lock()

logger = logging.getLogger(__name__)


def _get_embed_client() -> httpx.Client:
    global _embed_client
    client = _embed_client
    if client is not None and not client.is_closed:
        return client

    with _embed_client_lock:
        if _embed_client is None or _embed_client.is_closed:
            _embed_client = httpx.Client(
                base_url=settings.OLLAMA_BASE_URL,
                timeout=settings.OLLAMA_EMBED_TIMEOUT_SECONDS,
            )
        return _embed_client


def close_embed_client() -> None:
    global _embed_client
    with _embed_client_lock:
        if _embed_client is not None and not _embed_client.is_closed:
            _embed_client.close()
        _embed_client = None


def build_item_document(title: str, description: str | None) -> str:
    desc = description.strip() if description else ""
    clean_title = title.strip() if title else ""
    combined = f"{clean_title}\n\n{desc}" if desc else clean_title
    combined = combined.strip()

    if not combined:
        return ""

    truncated = combined[:MAX_EMBED_CHARS]

    return "search_document: " + truncated


def get_embedding(text: str) -> list[float] | None:
    if not text or not text.strip():
        return None

    client = _get_embed_client()

    try:
        response = client.post(
            "/embeddings",
            json={
                "model": settings.OLLAMA_EMBED_MODEL,
                "input": text,
            },
        )
        response.raise_for_status()

        try:
            body = response.json()
            embedding = body["data"][0]["embedding"]

            if not isinstance(embedding, list) or len(embedding) != EMBEDDING_DIM:
                logger.error(
                    "Invalid embedding format or dimension: type=%s, len=%s",
                    type(embedding).__name__,
                    len(embedding) if isinstance(embedding, list) else "n/a",
                )
                return None

            return embedding
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            logger.error("Error occurred while parsing embedding response: %s", exc)
            return None
    except httpx.TimeoutException as exc:
        logger.warning("Timeout fetching embedding: %s", exc)
        return None
    except httpx.HTTPStatusError as exc:
        logger.warning("HTTP %s fetching embedding: %s", exc.response.status_code, exc)
        return None
    except httpx.RequestError as exc:
        logger.error("Error occurred while fetching embedding: %s", exc)
        return None


def embed_item_text(title: str, description: str | None) -> list[float] | None:
    document = build_item_document(title, description)
    return get_embedding(document)


def embed_query(query: str) -> list[float] | None:
    if not query or not query.strip():
        return None

    cleaned_query = query.strip()[:MAX_EMBED_CHARS]
    text = "search_query: " + cleaned_query

    return get_embedding(text)


def sync_item_embedding(item_id: int, session_factory=SessionLocal) -> None:
    db = session_factory()

    try:
        item = db.scalar(select(Item).where(Item.id == item_id))
        if item is None:
            logger.warning("Item with ID %s not found for embedding sync.", item_id)
            return

        vector = embed_item_text(item.title, item.description)
        if vector is None:
            if item.embedding is not None:
                item.embedding = None
                db.commit()
            logger.warning("Failed to generate embedding for item ID %s.", item_id)
            return

        item.embedding = vector
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning(
            "Error occurred while syncing embedding for item ID %s: %s", item_id, exc
        )
    finally:
        db.close()
