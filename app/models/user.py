from sqlalchemy import Column, Index, Integer, String, text
from sqlalchemy.orm import relationship

from ..database import Base


class User(Base):
    __tablename__ = "users"

    __table_args__ = (Index("uq_users_email_lower", text("lower(email)"), unique=True),)

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    first_name = Column(String, nullable=False)
    last_name = Column(String, nullable=False)
    total_prompt_tokens = Column(Integer, nullable=False,default=0,server_default="0")
    total_completion_tokens = Column(Integer, nullable=False,default=0,server_default="0")
    items = relationship("Item", back_populates="owner", passive_deletes=True)
    projects = relationship("Project", back_populates="owner", passive_deletes=True)
