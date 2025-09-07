import uuid
from datetime import datetime
from typing import Optional, List

from pydantic import Field
from sqlmodel import SQLModel

class CommentBase(SQLModel):
    content: str = Field(min_length=1)

class CommentCreate(CommentBase):
    post_id: uuid.UUID
    parent_comment_id: Optional[uuid.UUID] = None

class CommentUpdate(SQLModel):
    content: str = Field(min_length=1)

class CommentRead(CommentBase):
    id: uuid.UUID
    post_id: uuid.UUID
    user_id: uuid.UUID
    parent_comment_id: Optional[uuid.UUID] = None
    created_at: datetime
    updated_at: datetime
    
    user: Optional["UserPublicMinimal"] = None
    
    like_count: Optional[int] = Field(default=0)
    is_liked_by_user: Optional[bool] = Field(default=False)
    
    replies: List["CommentRead"] = []

from app.schemas.post_schema import UserPublicMinimal

CommentRead.model_rebuild() 