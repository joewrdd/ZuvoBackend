import uuid
from datetime import datetime
from typing import Optional, List, TYPE_CHECKING, Dict, Any
from enum import Enum

from sqlmodel import Field, SQLModel, Relationship, JSON, Column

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
    # Core fields
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(foreign_key="user.id", index=True)
    current_mode: BotMode = Field(default=BotMode.BUDDY, index=True)  # Current active mode
    
    # Bot configuration
    name: str = Field(default="AI Assistant", max_length=100)
    status: BotStatus = Field(default=BotStatus.ACTIVE)
    
    # Bot personality and settings for each mode
    buddy_personality: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))  # Buddy mode settings
    recommendation_personality: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))  # Recommendation mode settings
    buddy_preferences: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))  # User preferences for buddy mode
    recommendation_preferences: Optional[Dict[str, Any]] = Field(default=None, sa_column=Column(JSON))  # User preferences for recommendation mode
    buddy_system_prompt: Optional[str] = Field(default=None)  # Custom system prompt for buddy mode
    recommendation_system_prompt: Optional[str] = Field(default=None)  # Custom system prompt for recommendation mode
    
    # Usage tracking
    total_conversations: int = Field(default=0)
    total_messages: int = Field(default=0)
    last_interaction_at: Optional[datetime] = Field(default=None)
    
    # Model configuration
    ai_model: str = Field(default="deepseek/deepseek-chat-v3-0324", max_length=100)
    max_context_length: int = Field(default=10)  # Number of previous messages to keep in context
    
    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    deleted_at: Optional[datetime] = Field(default=None)  # Soft delete
    
    # Relationships - ONE-TO-ONE with User
    user: "User" = Relationship(back_populates="bot")
    conversations: List["Conversation"] = Relationship(back_populates="bot") 