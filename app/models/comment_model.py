import uuid
from datetime import datetime
from typing import Optional, List, TYPE_CHECKING

from sqlmodel import Field, SQLModel, Relationship
from sqlalchemy import Text, Column

if TYPE_CHECKING:
    from app.models.post_model import Post
    from app.models.user_model import User
    from app.models.like_model import Like

class Comment(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    post_id: uuid.UUID = Field(foreign_key="post.id")
    user_id: uuid.UUID = Field(foreign_key="user.id")
    parent_comment_id: Optional[uuid.UUID] = Field(default=None, foreign_key="comment.id")
    content: str = Field(sa_column=Column(Text))
    
    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    deleted_at: Optional[datetime] = Field(default=None)
    
    # Relationships
    post: Optional["Post"] = Relationship(back_populates="comments") 
    user: Optional["User"] = Relationship(back_populates="comments")
    
    # Self-referencing relationship for nested comments
    parent_comment: Optional["Comment"] = Relationship(
        back_populates="replies",
        sa_relationship_kwargs={"remote_side": "Comment.id"}
    )
    replies: List["Comment"] = Relationship(back_populates="parent_comment")
    
    # Likes on comments
    likes: List["Like"] = Relationship(
        back_populates="comment",
        sa_relationship_kwargs={"primaryjoin": "and_(Comment.id == Like.likeable_id, Like.likeable_type == 'comment')", "foreign_keys": "[Like.likeable_id]"}
    ) 