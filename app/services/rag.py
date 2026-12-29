from datetime import datetime

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models.item import Item
from app.schemas.item import ItemResponse, ItemSearchResult
from app.services.embeddings import embed_query


def _build_filtered_query(
    *,
    user_id: int,
    is_done: bool | None = None,
    is_archived: bool | None = None,
    is_deleted: bool | None = False,
    is_important: bool | None = None,
    project_id: int | None = None,
    due_after: datetime | None = None,
    due_before: datetime | None = None,
    updated_after: datetime | None = None,
    updated_before: datetime | None = None,
) -> Select[tuple[Item]]:
    stmt = select(Item).where(Item.owner_id == user_id)

    if is_done is not None:
        stmt = stmt.where(Item.is_done == is_done)
    if is_archived is not None:
        stmt = stmt.where(Item.is_archived == is_archived)
    if is_deleted is not None:
        stmt = stmt.where(Item.is_deleted == is_deleted)
    if is_important is not None:
        stmt = stmt.where(Item.is_important == is_important)
    if project_id is not None:
        stmt = stmt.where(Item.project_id == project_id)
    if due_after is not None:
        stmt = stmt.where(Item.due_date >= due_after)
    if due_before is not None:
        stmt = stmt.where(Item.due_date <= due_before)

    activity_time = func.coalesce(Item.updated_at, Item.created_at)
    if updated_after is not None:
        stmt = stmt.where(activity_time >= updated_after)
    if updated_before is not None:
        stmt = stmt.where(activity_time <= updated_before)

    return stmt


def _to_search_result(item: Item, similarity_score: float) -> ItemSearchResult:
    clamped_score = round(max(0.0, min(1.0, float(similarity_score))), 4)
    return ItemSearchResult(
        **ItemResponse.model_validate(item).model_dump(),
        created_at=item.created_at,
        updated_at=item.updated_at,
        similarity_score=clamped_score,
    )


def _keyword_fallback(
    db: Session, base_stmt: Select[tuple[Item]], query: str, limit: int
) -> list[ItemSearchResult]:
    cleaned = query.strip()
    if not cleaned:
        return []

    escaped = cleaned.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped}%"

    activity_time = func.coalesce(Item.updated_at, Item.created_at)
    stmt = (
        base_stmt.where(
            or_(
                Item.title.ilike(pattern, escape="\\"),
                Item.description.ilike(pattern, escape="\\"),
            )
        )
        .order_by(activity_time.desc(), Item.id.desc())
        .limit(limit)
    )

    items = db.scalars(stmt).all()
    return [_to_search_result(item, 0.0) for item in items]


def search_items(
    db: Session,
    user_id: int,
    query: str,
    is_done: bool | None = None,
    is_archived: bool | None = None,
    is_deleted: bool | None = False,
    is_important: bool | None = None,
    project_id: int | None = None,
    due_after: datetime | None = None,
    due_before: datetime | None = None,
    updated_after: datetime | None = None,
    updated_before: datetime | None = None,
    max_distance: float | None = None,
    limit: int = 5,
) -> list[ItemSearchResult]:
    if not query.strip() or limit <= 0:
        return []

    base_stmt = _build_filtered_query(
        user_id=user_id,
        is_done=is_done,
        is_archived=is_archived,
        is_deleted=is_deleted,
        is_important=is_important,
        project_id=project_id,
        due_after=due_after,
        due_before=due_before,
        updated_after=updated_after,
        updated_before=updated_before,
    )

    query_vector = embed_query(query)
    if query_vector is None:
        return _keyword_fallback(db, base_stmt, query, limit)

    cutoff = settings.RAG_MAX_COSINE_DISTANCE if max_distance is None else max_distance

    distance = Item.embedding.cosine_distance(query_vector)

    stmt = (
        base_stmt.add_columns(distance.label("distance"))
        .where(Item.embedding.is_not(None), distance <= cutoff)
        .order_by(distance.asc(), Item.id.asc())
        .limit(limit)
    )

    rows = db.execute(stmt).all()

    return [_to_search_result(item, 1.0 - float(dist)) for item, dist in rows]
