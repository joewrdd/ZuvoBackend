import uuid
from datetime import datetime
from typing import Optional

from sqlmodel import SQLModel
from app.models.like_model import LikeableType

# For creating likes
class LikeCreate(SQLModel):
    likeable_id: uuid.UUID
    likeable_type: LikeableType

# For reading likes
class LikeRead(SQLModel):
    id: uuid.UUID
    user_id: uuid.UUID
    likeable_id: uuid.UUID
    likeable_type: LikeableType
    created_at: datetime
    
    # User info (nested)
    user: Optional["UserPublicMinimal"] = None

# Response for like/unlike actions
class LikeResponse(SQLModel):
    success: bool
    message: str
    is_liked: bool
    like_count: int

# Import user schema to avoid circular imports
from app.schemas.post_schema import UserPublicMinimal
LikeRead.model_rebuild() 