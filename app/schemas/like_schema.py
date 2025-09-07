import uuid
from datetime import datetime
from typing import Optional

from sqlmodel import SQLModel
from app.models.like_model import LikeableType

class LikeCreate(SQLModel):
    likeable_id: uuid.UUID
    likeable_type: LikeableType

class LikeRead(SQLModel):
    id: uuid.UUID
    user_id: uuid.UUID
    likeable_id: uuid.UUID
    likeable_type: LikeableType
    created_at: datetime
    
    user: Optional["UserPublicMinimal"] = None

class LikeResponse(SQLModel):
    success: bool
    message: str
    is_liked: bool
    like_count: int

from app.schemas.post_schema import UserPublicMinimal
LikeRead.model_rebuild() 