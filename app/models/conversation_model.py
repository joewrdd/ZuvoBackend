import uuid
from datetime import datetime
from typing import Optional, List, TYPE_CHECKING, Dict, Any
from enum import Enum

from sqlmodel import Field, SQLModel, Relationship, JSON, Column

if TYPE_CHECKING:
    from app.models.user_model import User
    from app.models.bot_model import Bot
    from app.models.conversation_message_model import ConversationMessage

class ConversationStatus(str, Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"
    DELETED = "deleted"

class Conversation(SQLModel, table=True):
    # Core fields
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(foreign_key="user.id", index=True)
    bot_id: uuid.UUID = Field(foreign_key="bot.id", index=True)
    
    # Conversation metadata
    title: str = Field(default="New Conversation", max_length=200)  # Auto-generated or user-set
    status: ConversationStatus = Field(default=ConversationStatus.ACTIVE)
    
    # Conversation summary and context
    summary: Optional[str] = Field(default=None)  # AI-generated summary of the conversation
    context_data: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))  # Additional context for the bot
    
    # Statistics
    message_count: int = Field(default=0)
    last_message_at: Optional[datetime] = Field(default=None)
    
    # Retention policy
    expires_at: Optional[datetime] = Field(default=None)  # Auto-cleanup after 90 days 
    
    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    deleted_at: Optional[datetime] = Field(default=None)  # Soft delete
    
    # Relationships
    user: "User" = Relationship(back_populates="conversations")
    bot: "Bot" = Relationship(back_populates="conversations")
    messages: List["ConversationMessage"] = Relationship(back_populates="conversation", sa_relationship_kwargs={"order_by": "ConversationMessage.created_at"}) 