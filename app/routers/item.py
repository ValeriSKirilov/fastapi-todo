from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.crud import item as crud
from app.database import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.schemas.item import (
    ItemCreate,
    ItemReorder,
    ItemResponse,
    ItemSearchResult,
    ItemUpdate,
)
from app.services.embeddings import sync_item_embedding
from app.services.rag import search_items as rag_search_items


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


router = APIRouter(
    prefix="/items",
    tags=["items"],
    responses={404: {"description": "Not found"}},
)


@router.get("", response_model=list[ItemResponse])
def list_items(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    limit: int | None = None,
):
    if limit is None or limit > 0:
        return crud.get_items(db, current_user.id, limit)
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid index"
        )


@router.get("/search", response_model=list[ItemSearchResult])
def search_items(
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
    q: Annotated[str, Query(min_length=1, max_length=500)],
    is_done: bool | None = None,
    is_archived: bool | None = None,
    is_deleted: bool | None = False,
    is_important: bool | None = None,
    project_id: int | None = None,
    due_after: datetime | None = None,
    due_before: datetime | None = None,
    updated_after: datetime | None = None,
    updated_before: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> list[ItemSearchResult]:
    if not q.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Query cannot be empty or whitespace",
        )
    due_after = _as_utc(due_after)
    due_before = _as_utc(due_before)

    if due_after and due_before and due_after > due_before:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="due_after cannot be later than due_before",
        )

    updated_after = _as_utc(updated_after)
    updated_before = _as_utc(updated_before)

    if updated_after and updated_before and updated_after > updated_before:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="updated_after cannot be later than updated_before",
        )

    return rag_search_items(
        db=db,
        user_id=current_user.id,
        query=q,
        is_done=is_done,
        is_archived=is_archived,
        is_deleted=is_deleted,
        is_important=is_important,
        project_id=project_id,
        due_after=due_after,
        due_before=due_before,
        updated_after=updated_after,
        updated_before=updated_before,
        limit=limit,
    )


@router.get("/{item_id}", response_model=ItemResponse)
def get_item(
    item_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    item = crud.get_item(db, item_id, current_user.id)
    if item:
        return item
    else:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )


@router.post("", response_model=ItemResponse, status_code=status.HTTP_201_CREATED)
def create_item(
    item: ItemCreate,
    background_tasks: BackgroundTasks,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    try:
        db_item = crud.create_item(db, item, current_user.id)
    except crud.InvalidParentError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except crud.InvalidProjectError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    background_tasks.add_task(sync_item_embedding, db_item.id)
    return db_item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_item(
    item_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    item = crud.delete_item(db, item_id, current_user.id)
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )


@router.delete("/{item_id}/permanent", status_code=status.HTTP_204_NO_CONTENT)
def permanent_delete(
    item_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    item = crud.delete_item_permanently(db, item_id, current_user.id)
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )


@router.put("/{item_id}", response_model=ItemResponse)
def update_item(
    item_id: int,
    new_item: ItemUpdate,
    background_tasks: BackgroundTasks,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    try:
        item = crud.update_item(db, item_id, new_item, current_user.id)
    except crud.InvalidParentError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except crud.InvalidProjectError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )

    if {"title", "description"} & new_item.model_fields_set:
        background_tasks.add_task(sync_item_embedding, item.id)

    return item


@router.post("/{item_id}/restore", response_model=ItemResponse)
def restore_item(
    item_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    try:
        item = crud.restore_item(db, item_id, current_user.id)
        if item:
            return item
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
            )
    except crud.InvalidParentError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.patch("/{item_id}/reorder", response_model=ItemResponse)
def reorder_item(
    item_id: int,
    new_item: ItemReorder,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(get_current_user)],
):
    try:
        item = crud.reorder_item(db, item_id, new_item, current_user.id)
    except crud.InvalidParentError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except crud.InvalidNeighborError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    if item:
        return item
    else:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Item not found"
        )
