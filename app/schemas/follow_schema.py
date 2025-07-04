import uuid
from datetime import datetime
from typing import Optional, List

from sqlmodel import SQLModel
from app.models.follow_model import FollowStatus

# Base follow response
class FollowResponse(SQLModel):
    success: bool
    message: str
    status: Optional[FollowStatus] = None

# Follow relationship read schema
class FollowRead(SQLModel):
    id: uuid.UUID
    follower_id: uuid.UUID
    following_id: uuid.UUID
    status: FollowStatus
    created_at: datetime
    
    # User info (nested)
    follower: Optional["UserFollowInfo"] = None
    following: Optional["UserFollowInfo"] = None

# Minimal user info for follow lists
class UserFollowInfo(SQLModel):
    id: uuid.UUID
    username: str
    first_name: str
    last_name: str
    profile_picture_url: Optional[str] = None
    verified: bool = False
    private_account: bool = False

# Follow request (for pending requests)
class FollowRequestRead(SQLModel):
    id: uuid.UUID
    follower_id: uuid.UUID
    created_at: datetime
    follower: UserFollowInfo

# Follow counts
class FollowCounts(SQLModel):
    followers_count: int
    following_count: int
    pending_requests_count: Optional[int] = None  # Only for private accounts

# Followers/Following list response
class FollowListResponse(SQLModel):
    users: List[UserFollowInfo]
    total: int
    page: int
    has_more: bool

# Follow request list response
class FollowRequestListResponse(SQLModel):
    requests: List[FollowRequestRead]
    total: int
    page: int
    has_more: bool

# Follow action response (follow/unfollow/accept/decline)
class FollowActionResponse(SQLModel):
    success: bool
    message: str
    action: str  # "followed", "unfollowed", "request_sent", "accepted", "declined"
    status: Optional[FollowStatus] = None
    counts: Optional[FollowCounts] = None

# Forward references
FollowRead.model_rebuild() 