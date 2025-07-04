import uuid
from datetime import datetime
from typing import Optional, List

from pydantic import Field
from sqlmodel import SQLModel

from app.models.post_model import PostType, PostVisibility

# Base post fields
class PostBase(SQLModel):
    content: str = Field(min_length=1)
    media_urls: Optional[List[str]] = Field(default=None)
    post_type: PostType = Field(default=PostType.TEXT)
    visibility: PostVisibility = Field(default=PostVisibility.PUBLIC)
    location: Optional[str] = Field(default=None, max_length=255)

# For creating posts
class PostCreate(PostBase):
    pass

# For updating posts
class PostUpdate(SQLModel):
    content: Optional[str] = Field(default=None, min_length=1)
    media_urls: Optional[List[str]] = Field(default=None)
    post_type: Optional[PostType] = Field(default=None)
    visibility: Optional[PostVisibility] = Field(default=None)
    location: Optional[str] = Field(default=None, max_length=255)

# For reading posts (public view)
class PostRead(PostBase):
    id: uuid.UUID
    user_id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    
    # User info (nested)
    user: Optional["UserPublicMinimal"] = None
    
    # Engagement metrics
    like_count: Optional[int] = Field(default=0)
    comment_count: Optional[int] = Field(default=0)
    is_liked_by_user: Optional[bool] = Field(default=False)

# For reading posts with comments included
class PostWithComments(PostRead):
    comments: List["CommentRead"] = []

# For sharing posts
class PostShareResponse(SQLModel):
    post_id: uuid.UUID
    share_url: str
    title: str
    description: str
    author: str
    created_at: datetime
    preview_image: Optional[str] = None

# Minimal user info for posts
class UserPublicMinimal(SQLModel):
    id: uuid.UUID
    username: str
    first_name: str
    last_name: str
    profile_picture_url: Optional[str] = None
    verified: bool = False

# Forward references
from app.schemas.comment_schema import CommentRead
PostWithComments.model_rebuild()
PostRead.model_rebuild() 