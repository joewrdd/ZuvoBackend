import uuid
from datetime import datetime
from enum import Enum
from typing import Optional, TYPE_CHECKING

from sqlmodel import Field, SQLModel, Relationship

if TYPE_CHECKING:
    from app.models.user_model import User

class FollowStatus(str, Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"

class Follow(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    follower_id: uuid.UUID = Field(foreign_key="user.id", index=True)
    following_id: uuid.UUID = Field(foreign_key="user.id", index=True)
    status: FollowStatus = Field(default=FollowStatus.PENDING)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    follower: "User" = Relationship(
        back_populates="following_relationships",
        sa_relationship_kwargs={"foreign_keys": "[Follow.follower_id]"}
    )
    following: "User" = Relationship(
        back_populates="follower_relationships", 
        sa_relationship_kwargs={"foreign_keys": "[Follow.following_id]"}
    )
    
    class Config:
        # Ensure unique combination of follower and following
        table_args = (
            {"sqlite_autoincrement": True},
        ) 