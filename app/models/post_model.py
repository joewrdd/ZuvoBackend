import uuid
from datetime import datetime, UTC
from typing import Optional, List, TYPE_CHECKING
from enum import Enum

from sqlmodel import Field, SQLModel, Relationship, JSON, Column
from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy import Text
from pgvector.sqlalchemy import Vector

if TYPE_CHECKING:
    from app.models.user_model import User
    from app.models.comment_model import Comment
    from app.models.like_model import Like

class PostType(str, Enum):
    TEXT = "text"
    IMAGE = "image"
    VIDEO = "video"
    MIXED = "mixed"

class PostVisibility(str, Enum):
    PUBLIC = "public"
    PRIVATE = "private"
    FRIENDS_ONLY = "friends_only"

class Post(SQLModel, table=True):
    
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(sa_column=Column(ForeignKey("user.id", ondelete="CASCADE")))
    content: str = Field(sa_column=Column(Text))
    media_urls: Optional[List[str]] = Field(default=None, sa_column=Column(JSON))
    post_type: PostType = Field(default=PostType.TEXT)
    visibility: PostVisibility = Field(default=PostVisibility.PUBLIC)
    location: Optional[str] = Field(default=None, max_length=255)
    
    content_embedding: Optional[List[float]] = Field(default=None, sa_column=Column(Vector(1024)))  
    ai_categories: Optional[List[str]] = Field(default=None, sa_column=Column(JSON))
    ai_sentiment_score: Optional[float] = Field(default=0.0)  
    ai_quality_score: Optional[float] = Field(default=0.0)  
    ai_authenticity_score: Optional[float] = Field(default=0.0)  
    embedding_generated_at: Optional[datetime] = Field(default=None)
    
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    deleted_at: Optional[datetime] = Field(default=None)
    
    user: Optional["User"] = Relationship(back_populates="posts")
    comments: List["Comment"] = Relationship(back_populates="post")
    likes: List["Like"] = Relationship(
        back_populates="post",
        sa_relationship_kwargs={"primaryjoin": "and_(Post.id == Like.likeable_id, Like.likeable_type == 'post')", "foreign_keys": "[Like.likeable_id]"}
    ) 