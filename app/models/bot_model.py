import uuid
from datetime import datetime, UTC
from typing import Optional, List, TYPE_CHECKING, Dict, Any
from enum import Enum

from sqlmodel import Field, SQLModel, Relationship, JSON, Column
from sqlalchemy import CheckConstraint, ForeignKey

if TYPE_CHECKING:
    from app.models.user_model import User
    from app.models.conversation_model import Conversation

class BotMode(str, Enum):
    BUDDY = "buddy"
    RECOMMENDATION = "recommendation"

class BotStatus(str, Enum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    DISABLED = "disabled"

class Bot(SQLModel, table=True):
    
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(sa_column=Column(ForeignKey("user.id", ondelete="CASCADE"), index=True))
    current_mode: BotMode = Field(default=BotMode.BUDDY, index=True)  
    
    name: str = Field(default="AI Assistant", max_length=100)
    status: BotStatus = Field(default=BotStatus.ACTIVE)
    
    buddy_personality: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))  
    recommendation_personality: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))  
    buddy_preferences: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))  
    recommendation_preferences: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))  
    buddy_system_prompt: Optional[str] = Field(default=None)  
    recommendation_system_prompt: Optional[str] = Field(default=None)  
    
    total_conversations: int = Field(default=0)
    total_messages: int = Field(default=0)
    last_interaction_at: Optional[datetime] = Field(default=None)
    
    ai_model: str = Field(default="deepseek/deepseek-chat-v3-0324", max_length=100)
    max_context_length: int = Field(default=10)  
    
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    deleted_at: Optional[datetime] = Field(default=None)  
    
    user: "User" = Relationship(back_populates="bot")
    conversations: List["Conversation"] = Relationship(back_populates="bot") 