import uuid
from datetime import datetime
from typing import Optional, Dict, Any

from sqlmodel import SQLModel, Field
from app.models.notification_model import NotificationType


# Base notification schema
class NotificationBase(SQLModel):
    type: NotificationType
    title: str = Field(max_length=255)
    message: str = Field(max_length=1000)
    related_entity_id: Optional[uuid.UUID] = None
    related_entity_type: Optional[str] = Field(default=None, max_length=50)
    extra_data: Optional[Dict[str, Any]] = None


# For creating notifications 
class NotificationCreate(NotificationBase):
    user_id: uuid.UUID
    related_user_id: Optional[uuid.UUID] = None


# For reading notifications
class NotificationRead(NotificationBase):
    id: uuid.UUID
    user_id: uuid.UUID
    related_user_id: Optional[uuid.UUID] = None
    read: bool
    read_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


# For WebSocket messages
class WebSocketMessage(SQLModel):
    type: str  
    data: Dict[str, Any]


# WebSocket notification message
class WebSocketNotification(SQLModel):
    type: str = "notification"
    data: NotificationRead


class NotificationUpdate(SQLModel):
    read: Optional[bool] = None


class NotificationList(SQLModel):
    notifications: list[NotificationRead]
    total: int
    skip: int
    limit: int


class ConnectionStatus(SQLModel):
    type: str = "connection_status" 
    data: Dict[str, Any]


class ErrorMessage(SQLModel):
    type: str = "error"
    data: Dict[str, str] 