import uuid
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlmodel import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user_model import User
from app.models.follow_model import FollowStatus
from app.schemas.follow_schema import (
    FollowActionResponse,
    FollowListResponse,
    FollowRequestListResponse,
    UserFollowInfo,
    FollowRequestRead,
    FollowCounts
)
from app.services.follow_service import follow_crud

follow_router = APIRouter(
    prefix="/users",
    tags=["follows"]
)

# --- Follow A User Or Send Follow Request ---
@follow_router.post("/{user_id}/follow", response_model=FollowActionResponse)
def follow_user(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Follow A User Or Send Follow Request"""
    try:
        follow, action = follow_crud.follow_user(db, current_user.id, user_id)
        
        # --- Get Updated Counts ---
        counts = follow_crud.get_follow_counts(db, user_id)
        
        message = {
            "followed": "Successfully followed user",
            "request_sent": "Follow request sent"
        }.get(action, "Follow action completed")
        
        return FollowActionResponse(
            success=True,
            message=message,
            action=action,
            status=follow.status,
            counts=counts
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# --- Unfollow A User Or Cancel Follow Request ---

@follow_router.delete("/{user_id}/unfollow", response_model=FollowActionResponse)
def unfollow_user(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Unfollow A User Or Cancel Follow Request"""
    try:
        follow_crud.unfollow_user(db, current_user.id, user_id)
        
        # --- Get Updated Counts ---
        counts = follow_crud.get_follow_counts(db, user_id)
        
        return FollowActionResponse(
            success=True,
            message="Successfully unfollowed user",
            action="unfollowed",
            counts=counts
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# =====================
# FOLLOWERS/FOLLOWING LISTS
# =====================

# --- Get User's Followers ---

@follow_router.get("/{user_id}/followers", response_model=FollowListResponse)
def get_user_followers(
    user_id: uuid.UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get Followers List For A User"""
    current_user_id = current_user.id if current_user else None
    
    # --- Check If User Can View This Profile ---
    if not follow_crud.can_view_user(db, current_user_id, user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="Cannot view this user's followers"
        )
    
    followers = follow_crud.get_followers(db, user_id, skip, limit)
    
    # --- Convert To UserFollowInfo ---
    user_infos = []
    for follower in followers:
        user_info = UserFollowInfo(
            id=follower.id,
            username=follower.username,
            first_name=follower.first_name,
            last_name=follower.last_name,
            profile_picture_url=follower.profile_picture_url,
            verified=follower.verified,
            private_account=follower.private_account
        )
        user_infos.append(user_info)
    
    # --- Get Total Count ---
    counts = follow_crud.get_follow_counts(db, user_id)
    total = counts.followers_count
    
    return FollowListResponse(
        users=user_infos,
        total=total,
        page=(skip // limit) + 1,
        has_more=(skip + limit) < total
    )


# --- Get User's Following ---

@follow_router.get("/{user_id}/following", response_model=FollowListResponse)
def get_user_following(
    user_id: uuid.UUID,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get Following List For A User"""
    current_user_id = current_user.id if current_user else None
    
    # --- Check If User Can View This Profile ---
    if not follow_crud.can_view_user(db, current_user_id, user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, 
            detail="Cannot view this user's following"
        )
    
    following = follow_crud.get_following(db, user_id, skip, limit)
    
    # --- Convert To UserFollowInfo ---
    user_infos = []
    for followed_user in following:
        user_info = UserFollowInfo(
            id=followed_user.id,
            username=followed_user.username,
            first_name=followed_user.first_name,
            last_name=followed_user.last_name,
            profile_picture_url=followed_user.profile_picture_url,
            verified=followed_user.verified,
            private_account=followed_user.private_account
        )
        user_infos.append(user_info)
    
    # --- Get Total Count ---
    counts = follow_crud.get_follow_counts(db, user_id)
    total = counts.following_count
    
    return FollowListResponse(
        users=user_infos,
        total=total,
        page=(skip // limit) + 1,
        has_more=(skip + limit) < total
    )


# --- Get Follow Requests ---

@follow_router.get("/follow-requests", response_model=FollowRequestListResponse)
def get_follow_requests(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get Pending Follow Requests For The Current User"""
    # --- Only Private Accounts Receive Follow Requests ---
    if not current_user.private_account:
        return FollowRequestListResponse(
            requests=[],
            total=0,
            page=1,
            has_more=False
        )
    
    follow_requests = follow_crud.get_follow_requests(db, current_user.id, skip, limit)
    
    # --- Convert To FollowRequestRead ---
    request_reads = []
    for follow_request in follow_requests:
        follower_info = UserFollowInfo(
            id=follow_request.follower.id,
            username=follow_request.follower.username,
            first_name=follow_request.follower.first_name,
            last_name=follow_request.follower.last_name,
            profile_picture_url=follow_request.follower.profile_picture_url,
            verified=follow_request.follower.verified,
            private_account=follow_request.follower.private_account
        )
        
        request_read = FollowRequestRead(
            id=follow_request.id,
            follower_id=follow_request.follower_id,
            created_at=follow_request.created_at,
            follower=follower_info
        )
        request_reads.append(request_read)
    
    # --- Get Total Count ---
    counts = follow_crud.get_follow_counts(db, current_user.id)
    total = counts.pending_requests_count or 0
    
    return FollowRequestListResponse(
        requests=request_reads,
        total=total,
        page=(skip // limit) + 1,
        has_more=(skip + limit) < total
    )


# --- Accept A Follow Request ---

@follow_router.post("/follow-requests/{request_id}/accept", response_model=FollowActionResponse)
def accept_follow_request(
    request_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Accept A Follow Request"""
    try:
        follow = follow_crud.accept_follow_request(db, request_id, current_user.id)
        
        # --- Get Updated Counts ---
        counts = follow_crud.get_follow_counts(db, current_user.id)
        
        return FollowActionResponse(
            success=True,
            message="Follow request accepted",
            action="accepted",
            status=follow.status,
            counts=counts
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# --- Decline A Follow Request ---

@follow_router.post("/follow-requests/{request_id}/decline", response_model=FollowActionResponse)
def decline_follow_request(
    request_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Decline A Follow Request"""
    try:
        follow_crud.decline_follow_request(db, request_id, current_user.id)
        
        # --- Get Updated Counts ---
        counts = follow_crud.get_follow_counts(db, current_user.id)
        
        return FollowActionResponse(
            success=True,
            message="Follow request declined",
            action="declined",
            counts=counts
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# --- Get Follow Status Between Current User And Target User ---

@follow_router.get("/{user_id}/follow-status", response_model=dict)
def get_follow_status(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get Follow Status Between Current User And Target User"""
    
    # --- Get Follow Status From Current User To Target User ---
    following_status = follow_crud.get_follow_status(db, current_user.id, user_id)
    
    # --- Get Follow Status From Target User To Current User ---
    followed_by_status = follow_crud.get_follow_status(db, user_id, current_user.id)
    
    # --- Get Counts For Target User ---
    counts = follow_crud.get_follow_counts(db, user_id)
    
    return {
        "is_following": following_status == FollowStatus.ACCEPTED if following_status else False,
        "follow_status": following_status,
        "is_followed_by": followed_by_status == FollowStatus.ACCEPTED if followed_by_status else False,
        "followed_by_status": followed_by_status,
        "can_view_profile": follow_crud.can_view_user(db, current_user.id, user_id),
        "counts": counts
    } 