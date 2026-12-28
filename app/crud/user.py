from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.user import User
from app.schemas.user import UserCreate


class DuplicateEmailError(Exception):
    pass


def get_user_by_email(db: Session, user_email: str) -> User | None:
    return db.scalar(
        select(User).where(func.lower(User.email) == func.lower(user_email))
    )


def get_user_by_id(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def create_user(db: Session, user: UserCreate) -> User:
    db_user = User(
        email=user.email,
        hashed_password=hash_password(user.password),
        first_name=user.first_name,
        last_name=user.last_name,
    )
    db.add(db_user)

    try:
        db.commit()
        db.refresh(db_user)
        return db_user
    except IntegrityError:
        db.rollback()
        raise DuplicateEmailError("Email already registered")


def delete_user(db: Session, user_id: int) -> User | None:
    db_user = db.get(User, user_id)
    if db_user:
        db.delete(db_user)
        db.commit()
    return db_user


def update_password(db: Session, user_id: int, new_password: str) -> User | None:
    db_user = db.get(User, user_id)
    if db_user:
        db_user.hashed_password = hash_password(new_password)
        db.commit()
        db.refresh(db_user)
    return db_user
