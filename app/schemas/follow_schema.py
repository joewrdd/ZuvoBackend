import uuid
from datetime import datetime
from typing import Optional, List

from sqlmodel import SQLModel
from app.models.follow_model import FollowStatus

class FollowResponse(SQLModel):
    success: bool
    message: str
    status: Optional[FollowStatus] = None

class FollowRead(SQLModel):
    id: uuid.UUID
    follower_id: uuid.UUID
    following_id: uuid.UUID
    status: FollowStatus
    created_at: datetime
    
    follower: Optional["UserFollowInfo"] = None
    following: Optional["UserFollowInfo"] = None

class UserFollowInfo(SQLModel):
    id: uuid.UUID
    username: str
    first_name: str
    last_name: str
    profile_picture_url: Optional[str] = None
    verified: bool = False
    private_account: bool = False

class FollowRequestRead(SQLModel):
    id: uuid.UUID
    follower_id: uuid.UUID
    created_at: datetime
    follower: UserFollowInfo

class FollowCounts(SQLModel):
    followers_count: int
    following_count: int
    pending_requests_count: Optional[int] = None  

class FollowListResponse(SQLModel):
    users: List[UserFollowInfo]
    total: int
    page: int
    has_more: bool

class FollowRequestListResponse(SQLModel):
    requests: List[FollowRequestRead]
    total: int
    page: int
    has_more: bool

class FollowActionResponse(SQLModel):
    success: bool
    message: str
    action: str  
    status: Optional[FollowStatus] = None
    counts: Optional[FollowCounts] = None

FollowRead.model_rebuild() 