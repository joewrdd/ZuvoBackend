import uuid
from datetime import datetime, UTC
from typing import Optional, Dict, Any, TYPE_CHECKING
from enum import Enum

from sqlmodel import Field, SQLModel, Relationship, JSON, Column
from sqlalchemy import CheckConstraint, ForeignKey

if TYPE_CHECKING:
    from app.models.user_model import User

class NotificationType(str, Enum):
    FOLLOW_REQUEST = "follow_request"
    FOLLOW_ACCEPTED = "follow_accepted"
    POST_LIKED = "post_liked"
    POST_COMMENTED = "post_commented"
    COMMENT_REPLIED = "comment_replied"
    COMMENT_LIKED = "comment_liked"
    BOT_MESSAGE = "bot_message"
    CONVERSATION_UPDATE = "conversation_update"

class Notification(SQLModel, table=True):
    
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    
    user_id: uuid.UUID = Field(sa_column=Column(ForeignKey("user.id", ondelete="CASCADE"), index=True))  
    type: NotificationType = Field(index=True)
    title: str = Field(max_length=255)
    message: str = Field(max_length=1000)
    
    related_user_id: Optional[uuid.UUID] = Field(default=None, sa_column=Column(ForeignKey("user.id", ondelete="SET NULL"))) 
    related_entity_id: Optional[uuid.UUID] = Field(default=None)  
    related_entity_type: Optional[str] = Field(default=None, max_length=50) 
    extra_data: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON)) 
    
    read: bool = Field(default=False, index=True)
    read_at: Optional[datetime] = Field(default=None)
    
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    
    user: Optional["User"] = Relationship(
        back_populates="notifications",
        sa_relationship_kwargs={"foreign_keys": "[Notification.user_id]"}
    )
    related_user: Optional["User"] = Relationship(
        sa_relationship_kwargs={"foreign_keys": "[Notification.related_user_id]"}
    ) 