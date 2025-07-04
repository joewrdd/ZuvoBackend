import uuid
from datetime import datetime
from typing import Optional, TYPE_CHECKING
from enum import Enum

from sqlmodel import Field, SQLModel, Relationship

if TYPE_CHECKING:
    from app.models.comment_model import Comment
    from app.models.post_model import Post
    from app.models.user_model import User

class LikeableType(str, Enum):
    POST = "post"
    COMMENT = "comment"

class Like(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(foreign_key="user.id")
    likeable_id: uuid.UUID = Field()  # Can be post_id or comment_id
    likeable_type: LikeableType = Field()  # "post" or "comment"
    
    # Timestamp
    created_at: datetime = Field(default_factory=datetime.utcnow)
    
    # Relationships
    user: Optional["User"] = Relationship(back_populates="likes")
    
    # Polymorphic relationships (these will be populated based on likeable_type)
    post: Optional["Post"] = Relationship(
        back_populates="likes",
        sa_relationship_kwargs={"primaryjoin": "and_(Like.likeable_id == Post.id, Like.likeable_type == 'post')", "foreign_keys": "[Like.likeable_id]", "viewonly": True}
    )
    comment: Optional["Comment"] = Relationship(
        back_populates="likes", 
        sa_relationship_kwargs={"primaryjoin": "and_(Like.likeable_id == Comment.id, Like.likeable_type == 'comment')", "foreign_keys": "[Like.likeable_id]", "viewonly": True}
    ) 