import uuid
from datetime import datetime, UTC
from typing import Optional, TYPE_CHECKING
from enum import Enum

from sqlmodel import Field, SQLModel, Relationship

if TYPE_CHECKING:
    from app.models.user_model import User

class AvatarType(str, Enum):
    LIMITED = "limited"
    HOT = "hot"
    ALMOST_GONE = "almost_gone"
    NORMAL = "normal"

class Avatar(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(max_length=100)
    image_url: str = Field(max_length=500)  # Main avatar image
    container_image_url: str = Field(max_length=500)  # Container/background image
    price: float = Field(default=0.0)
    avatar_type: AvatarType = Field(default=AvatarType.NORMAL)
    available: int = Field(default=0)  # Current available quantity
    total: int = Field(default=100)  # Total quantity ever available
    
    # Timestamps
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    deleted_at: Optional[datetime] = Field(default=None)

# User ownership of avatars
class UserAvatar(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(foreign_key="user.id")
    avatar_id: uuid.UUID = Field(foreign_key="avatar.id")
    purchased_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    is_active: bool = Field(default=False)  # Currently selected avatar
    
    # Relationships
    user: "User" = Relationship()
    avatar: Avatar = Relationship()