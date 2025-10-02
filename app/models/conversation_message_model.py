import uuid
from datetime import datetime, UTC
from typing import Optional, TYPE_CHECKING, Dict, Any
from enum import Enum

from sqlmodel import Field, SQLModel, Relationship, JSON, Column
from sqlalchemy import Text, CheckConstraint, ForeignKey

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
    
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    conversation_id: uuid.UUID = Field(sa_column=Column(ForeignKey("conversation.id", ondelete="CASCADE"), index=True))
    
    role: MessageRole = Field()  
    content: str = Field(sa_column=Column(Text))
    
    status: MessageStatus = Field(default=MessageStatus.SENT)
    edited: bool = Field(default=False)
    original_content: Optional[str] = Field(default=None)  
    
    ai_model_used: Optional[str] = Field(default=None, max_length=100)  
    tokens_used: Optional[int] = Field(default=None)  
    response_time_ms: Optional[int] = Field(default=None)  
    
    message_metadata: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))  
    
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    deleted_at: Optional[datetime] = Field(default=None)  
    
    conversation: "Conversation" = Relationship(back_populates="messages") 