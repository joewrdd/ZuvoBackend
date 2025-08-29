from typing import Optional
from datetime import datetime
from pydantic import BaseModel
import uuid

from app.models.avatar_model import AvatarType

class AvatarBase(BaseModel):
    name: str
    image_url: str
    container_image_url: str
    price: float
    avatar_type: AvatarType
    available: int
    total: int

class AvatarCreate(AvatarBase):
    pass

class AvatarUpdate(BaseModel):
    name: Optional[str] = None
    image_url: Optional[str] = None
    container_image_url: Optional[str] = None
    price: Optional[float] = None
    avatar_type: Optional[AvatarType] = None
    available: Optional[int] = None
    total: Optional[int] = None

class AvatarRead(AvatarBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True

class UserAvatarRead(BaseModel):
    id: uuid.UUID
    avatar: AvatarRead
    purchased_at: datetime
    is_active: bool
    
    class Config:
        from_attributes = True