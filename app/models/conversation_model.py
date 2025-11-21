import uuid
from datetime import datetime, UTC
from typing import Optional, List, TYPE_CHECKING, Dict, Any
from enum import Enum

from sqlmodel import Field, SQLModel, Relationship, JSON, Column
from sqlalchemy import CheckConstraint, ForeignKey

if TYPE_CHECKING:
    from app.models.user_model import User
    from app.models.bot_model import Bot
    from app.models.conversation_message_model import ConversationMessage

class ConversationStatus(str, Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"
    DELETED = "deleted"

class ConversationBotType(str, Enum):
    BUDDY = "buddy"
    RECOMMENDATION = "recommendation"

class Conversation(SQLModel, table=True):
    
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(sa_column=Column(ForeignKey("user.id", ondelete="CASCADE"), index=True))
    bot_id: uuid.UUID = Field(sa_column=Column(ForeignKey("bot.id", ondelete="CASCADE"), index=True))
    
    title: str = Field(default="New Conversation", max_length=200)  
    status: ConversationStatus = Field(default=ConversationStatus.ACTIVE)
    bot_type: ConversationBotType = Field(default=ConversationBotType.BUDDY)
    
    summary: Optional[str] = Field(default=None)  
    context_data: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))  
    
    message_count: int = Field(default=0)
    last_message_at: Optional[datetime] = Field(default=None)
    
    expires_at: Optional[datetime] = Field(default=None)  
    
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    deleted_at: Optional[datetime] = Field(default=None)  
    
    user: "User" = Relationship(back_populates="conversations")
    bot: "Bot" = Relationship(back_populates="conversations")
    messages: List["ConversationMessage"] = Relationship(back_populates="conversation", sa_relationship_kwargs={"order_by": "ConversationMessage.created_at"}) 