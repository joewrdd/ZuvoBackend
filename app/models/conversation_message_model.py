import uuid
from datetime import datetime
from typing import Optional, TYPE_CHECKING, Dict, Any
from enum import Enum

from sqlmodel import Field, SQLModel, Relationship, JSON, Column
from sqlalchemy import Text

if TYPE_CHECKING:
    from app.models.conversation_model import Conversation

class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"

class MessageStatus(str, Enum):
    SENT = "sent"
    DELIVERED = "delivered"
    FAILED = "failed"
    EDITED = "edited"

class ConversationMessage(SQLModel, table=True):
    # Core fields
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    conversation_id: uuid.UUID = Field(foreign_key="conversation.id", index=True)
    
    # Message content
    role: MessageRole = Field()  # "user", "assistant", or "system"
    content: str = Field(sa_column=Column(Text))
    
    # Message metadata
    status: MessageStatus = Field(default=MessageStatus.SENT)
    edited: bool = Field(default=False)
    original_content: Optional[str] = Field(default=None)  # Store original if edited
    
    # AI-specific fields
    ai_model_used: Optional[str] = Field(default=None, max_length=100)  # Which AI model was used for this response
    tokens_used: Optional[int] = Field(default=None)  # Token count for this message
    response_time_ms: Optional[int] = Field(default=None)  # How long the AI took to respond
    
    # Additional metadata
    message_metadata: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))  # Extra context, attachments, etc.
    
    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    deleted_at: Optional[datetime] = Field(default=None)  # Soft delete
    
    # Relationships
    conversation: "Conversation" = Relationship(back_populates="messages") 