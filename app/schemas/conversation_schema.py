import uuid
from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel

from app.models.conversation_model import ConversationStatus

class ConversationBase(BaseModel):
    title: str = "New Conversation"
    context_data: Optional[Dict[str, Any]] = None

class ConversationCreate(ConversationBase):
    bot_id: uuid.UUID

class ConversationUpdate(BaseModel):
    title: Optional[str] = None
    status: Optional[ConversationStatus] = None
    context_data: Optional[Dict[str, Any]] = None

class Conversation(ConversationBase):
    id: uuid.UUID
    user_id: uuid.UUID
    bot_id: uuid.UUID
    status: ConversationStatus
    summary: Optional[str] = None
    message_count: int
    last_message_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class ConversationSummary(BaseModel):
    id: uuid.UUID
    title: str
    status: ConversationStatus
    message_count: int
    last_message_at: Optional[datetime] = None
    created_at: datetime
    bot_name: Optional[str] = None
    bot_type: Optional[str] = None

    class Config:
        from_attributes = True

class ConversationWithMessages(Conversation):
    messages: List["ConversationMessageResponse"] = []
    
    class Config:
        from_attributes = True

from app.schemas.conversation_message_schema import ConversationMessageResponse
ConversationWithMessages.model_rebuild() 