import uuid
from datetime import datetime
from typing import Optional, Dict, Any, List
from pydantic import BaseModel

from app.models.bot_model import BotMode, BotStatus

# Base Bot schema
class BotBase(BaseModel):
    name: str
    current_mode: BotMode = BotMode.BUDDY
    buddy_personality: Optional[Dict[str, Any]] = None
    recommendation_personality: Optional[Dict[str, Any]] = None
    buddy_system_prompt: Optional[str] = None
    recommendation_system_prompt: Optional[str] = None
    ai_model: str = "deepseek/deepseek-chat-v3-0324"
    max_context_length: int = 10

# Create Bot request
class BotCreate(BotBase):
    pass

# Update Bot request
class BotUpdate(BaseModel):
    name: Optional[str] = None
    status: Optional[BotStatus] = None
    current_mode: Optional[BotMode] = None
    buddy_personality: Optional[Dict[str, Any]] = None
    recommendation_personality: Optional[Dict[str, Any]] = None
    buddy_preferences: Optional[Dict[str, Any]] = None
    recommendation_preferences: Optional[Dict[str, Any]] = None
    buddy_system_prompt: Optional[str] = None
    recommendation_system_prompt: Optional[str] = None
    ai_model: Optional[str] = None
    max_context_length: Optional[int] = None

# Bot response schema
class Bot(BotBase):
    id: uuid.UUID
    user_id: uuid.UUID
    status: BotStatus
    buddy_preferences: Optional[Dict[str, Any]] = None
    recommendation_preferences: Optional[Dict[str, Any]] = None
    total_conversations: int
    total_messages: int
    last_interaction_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

# Bot summary (for lists)
class BotSummary(BaseModel):
    id: uuid.UUID
    name: str
    current_mode: BotMode
    status: BotStatus
    total_conversations: int
    total_messages: int
    last_interaction_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True

# Bot with conversation count
class BotWithStats(Bot):
    active_conversations: int
    recent_activity: bool  # True if interacted with in last 24 hours
    
    class Config:
        from_attributes = True 