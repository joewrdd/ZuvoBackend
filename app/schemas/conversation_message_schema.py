import uuid
from datetime import datetime
from typing import Optional, Dict, Any
from pydantic import BaseModel

from app.models.conversation_message_model import MessageRole, MessageStatus

class ConversationMessageBase(BaseModel):
    content: str
    role: MessageRole = MessageRole.USER

class ConversationMessageCreate(ConversationMessageBase):
    conversation_id: uuid.UUID
    message_metadata: Optional[Dict[str, Any]] = None

class ConversationMessageUpdate(BaseModel):
    content: Optional[str] = None
    status: Optional[MessageStatus] = None
    message_metadata: Optional[Dict[str, Any]] = None

class ConversationMessageResponse(ConversationMessageBase):
    id: uuid.UUID
    conversation_id: uuid.UUID
    status: MessageStatus
    edited: bool
    original_content: Optional[str] = None
    ai_model_used: Optional[str] = None
    tokens_used: Optional[int] = None
    response_time_ms: Optional[int] = None
    message_metadata: Optional[Dict[str, Any]] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class ConversationMessageSummary(BaseModel):
    id: uuid.UUID
    role: MessageRole
    content_preview: str  
    created_at: datetime
    edited: bool

    class Config:
        from_attributes = True

class ChatMessage(BaseModel):
    message: str
    conversation_id: Optional[uuid.UUID] = None  
    context: Optional[Dict[str, Any]] = None

class ChatResponse(BaseModel):
    message_id: uuid.UUID
    conversation_id: uuid.UUID
    response: str
    bot_type: str
    tokens_used: Optional[int] = None
    response_time_ms: Optional[int] = None
    conversation_title: str
    message_count: int 