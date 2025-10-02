import uuid
from datetime import datetime, UTC
from typing import Optional, TYPE_CHECKING
from enum import Enum

from sqlmodel import Field, SQLModel, Relationship
from sqlalchemy import CheckConstraint, ForeignKey, Column

if TYPE_CHECKING:
    from app.models.comment_model import Comment
    from app.models.post_model import Post
    from app.models.user_model import User

class LikeableType(str, Enum):
    POST = "post"
    COMMENT = "comment"

class Like(SQLModel, table=True):
    
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(sa_column=Column(ForeignKey("user.id", ondelete="CASCADE")))
    likeable_id: uuid.UUID = Field()  
    likeable_type: LikeableType = Field() 
    
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    
    user: Optional["User"] = Relationship(back_populates="likes")
    
    post: Optional["Post"] = Relationship(
        back_populates="likes",
        sa_relationship_kwargs={"primaryjoin": "and_(Like.likeable_id == Post.id, Like.likeable_type == 'post')", "foreign_keys": "[Like.likeable_id]", "viewonly": True}
    )
    comment: Optional["Comment"] = Relationship(
        back_populates="likes", 
        sa_relationship_kwargs={"primaryjoin": "and_(Like.likeable_id == Comment.id, Like.likeable_type == 'comment')", "foreign_keys": "[Like.likeable_id]", "viewonly": True}
    ) 