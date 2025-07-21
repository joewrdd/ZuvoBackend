import uuid
from datetime import datetime
from typing import Optional, List, TYPE_CHECKING

from sqlmodel import Field, SQLModel, Relationship

if TYPE_CHECKING:
    from app.models.post_model import Post
    from app.models.comment_model import Comment
    from app.models.like_model import Like
    from app.models.follow_model import Follow
    from app.models.bot_model import Bot
    from app.models.conversation_model import Conversation
    from app.models.notification_model import Notification

class User(SQLModel, table=True):
    # Core identity fields
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    username: str = Field(unique=True, index=True, max_length=50)
    email: str = Field(unique=True, index=True, max_length=255)
    password_hash: str = Field(alias="hashed_password")
    
    # Personal information
    first_name: str = Field(max_length=100)
    last_name: str = Field(max_length=100)
    bio: Optional[str] = Field(default=None, max_length=500)
    date_of_birth: Optional[datetime] = Field(default=None)
    location: Optional[str] = Field(default=None, max_length=100)
    website: Optional[str] = Field(default=None, max_length=255)
    
    # Media URLs
    profile_picture_url: Optional[str] = Field(default=None, max_length=500)
    cover_photo_url: Optional[str] = Field(default=None, max_length=500)
    
    # Account settings
    verified: bool = Field(default=False)
    private_account: bool = Field(default=False)
    
    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    last_active_at: Optional[datetime] = Field(default=None)
    deleted_at: Optional[datetime] = Field(default=None)  # For soft deletes
    
    # Relationships
    posts: List["Post"] = Relationship(back_populates="user")
    comments: List["Comment"] = Relationship(back_populates="user")
    likes: List["Like"] = Relationship(back_populates="user")
    
    # Follow relationships
    following_relationships: List["Follow"] = Relationship(
        back_populates="follower",
        sa_relationship_kwargs={"foreign_keys": "Follow.follower_id"}
    )
    follower_relationships: List["Follow"] = Relationship(
        back_populates="following",
        sa_relationship_kwargs={"foreign_keys": "Follow.following_id"}
    )
    
    bot: Optional["Bot"] = Relationship(back_populates="user", sa_relationship_kwargs={"uselist": False})
    conversations: List["Conversation"] = Relationship(back_populates="user")
    
    # Notifications
    notifications: List["Notification"] = Relationship(
        back_populates="user",
        sa_relationship_kwargs={"foreign_keys": "Notification.user_id"}
    )