import uuid
from datetime import datetime, UTC
from enum import Enum
from typing import Optional, TYPE_CHECKING

from sqlmodel import Field, SQLModel, Relationship
from sqlalchemy import UniqueConstraint, CheckConstraint, ForeignKey, Column

if TYPE_CHECKING:
    from app.models.user_model import User

class FollowStatus(str, Enum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"

class Follow(SQLModel, table=True):
    __table_args__ = (
        UniqueConstraint('follower_id', 'following_id', name='unique_follow_pair'),
        CheckConstraint('follower_id != following_id', name='no_self_follow'),
    )
    
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    follower_id: uuid.UUID = Field(sa_column=Column(ForeignKey("user.id", ondelete="CASCADE"), index=True))
    following_id: uuid.UUID = Field(sa_column=Column(ForeignKey("user.id", ondelete="CASCADE"), index=True))
    status: FollowStatus = Field(default=FollowStatus.PENDING)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    
    follower: "User" = Relationship(
        back_populates="following_relationships",
        sa_relationship_kwargs={"foreign_keys": "[Follow.follower_id]"}
    )
    following: "User" = Relationship(
        back_populates="follower_relationships", 
        sa_relationship_kwargs={"foreign_keys": "[Follow.following_id]"}
    ) 