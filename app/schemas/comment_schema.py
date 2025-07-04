import uuid
from datetime import datetime
from typing import Optional, List

from pydantic import Field
from sqlmodel import SQLModel

# Base comment fields
class CommentBase(SQLModel):
    content: str = Field(min_length=1)

# For creating comments
class CommentCreate(CommentBase):
    post_id: uuid.UUID
    parent_comment_id: Optional[uuid.UUID] = None

# For updating comments
class CommentUpdate(SQLModel):
    content: str = Field(min_length=1)

# For reading comments
class CommentRead(CommentBase):
    id: uuid.UUID
    post_id: uuid.UUID
    user_id: uuid.UUID
    parent_comment_id: Optional[uuid.UUID] = None
    created_at: datetime
    updated_at: datetime
    
    # User info (nested)
    user: Optional["UserPublicMinimal"] = None
    
    # Engagement metrics
    like_count: Optional[int] = Field(default=0)
    is_liked_by_user: Optional[bool] = Field(default=False)
    
    # Nested replies (for nested comments)
    replies: List["CommentRead"] = []

# Minimal user info for comments (importing from post_schema to avoid circular import)
from app.schemas.post_schema import UserPublicMinimal

# Forward reference for nested comments
CommentRead.model_rebuild() 