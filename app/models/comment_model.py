import uuid
from datetime import datetime, UTC
from typing import Optional, List, TYPE_CHECKING

from sqlmodel import Field, SQLModel, Relationship
from sqlalchemy import Text, Column, ForeignKey

if TYPE_CHECKING:
    from app.models.post_model import Post
    from app.models.user_model import User
    from app.models.like_model import Like

class Comment(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    post_id: uuid.UUID = Field(sa_column=Column(ForeignKey("post.id", ondelete="CASCADE")))
    user_id: uuid.UUID = Field(sa_column=Column(ForeignKey("user.id", ondelete="CASCADE")))
    parent_comment_id: Optional[uuid.UUID] = Field(default=None, sa_column=Column(ForeignKey("comment.id", ondelete="CASCADE")))
    content: str = Field(sa_column=Column(Text))
    
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    deleted_at: Optional[datetime] = Field(default=None)
    
    post: Optional["Post"] = Relationship(back_populates="comments") 
    user: Optional["User"] = Relationship(back_populates="comments")
    
    parent_comment: Optional["Comment"] = Relationship(
        back_populates="replies",
        sa_relationship_kwargs={"remote_side": "Comment.id"}
    )
    replies: List["Comment"] = Relationship(back_populates="parent_comment")
    
    likes: List["Like"] = Relationship(
        back_populates="comment",
        sa_relationship_kwargs={"primaryjoin": "and_(Comment.id == Like.likeable_id, Like.likeable_type == 'comment')", "foreign_keys": "[Like.likeable_id]", "overlaps": "likes"}
    ) 