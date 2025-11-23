import uuid
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlmodel import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user_model import User
from app.schemas.user_schema import UserPublic, UserStats, UserPreferencesResponse
from app.services.user_service import user_crud

user_router = APIRouter(
    prefix="/users",
    tags=["users"]
)

# --- Search For Users By Username, First Name, Or Last Name ---
@user_router.get("/search", response_model=List[UserPublic])
def search_users(
    query: str = Query(..., min_length=2, max_length=50, description="Search query for users"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=50),
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    Search For Users By Username, First Name, Or Last Name.
    Returns Public User Profiles Only.
    """
    current_user_id = current_user.id if current_user else None
    
    # --- Get Users From Service ---
    users = user_crud.search_users(db, query, current_user_id, skip, limit)
    
    # --- Filter Out Private Accounts That The Current User Can't View ---
    visible_users = user_crud.filter_visible_users(db, users, current_user_id)
    
    return visible_users


# --- Get Recommended Users For The Current User ---
@user_router.get("/recommended", response_model=List[UserPublic])
def get_recommended_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=20),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    Get Recommended Users For The Current User.
    Based On Mutual Connections And Popular Users.
    """
    recommended_users = user_crud.get_recommended_users(db, current_user.id, skip, limit)
    return recommended_users


# --- Get Popular Users ---
@user_router.get("/popular", response_model=List[UserPublic])
def get_popular_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=20),
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    Get Popular Users (Verified Users And Those With High Engagement).
    """
    current_user_id = current_user.id if current_user else None
    popular_users = user_crud.get_popular_users(db, current_user_id, skip, limit)
    return popular_users


# --- Get Users By Location ---
@user_router.get("/by-location", response_model=List[UserPublic])
def get_users_by_location(
    location: str = Query(..., min_length=2, max_length=100, description="Location to search for"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=50),
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    Find Users By Location.
    """
    current_user_id = current_user.id if current_user else None
    users = user_crud.get_users_by_location(db, location, current_user_id, skip, limit)
    return users


# --- Get User Preferences (MUST BE BEFORE /{user_id} route) ---
@user_router.get("/me/liked-posts", response_model=UserPreferencesResponse)
def get_user_liked_posts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get List Of Post IDs That The Current User Has Liked.
    """
    liked_posts = user_crud.get_user_liked_posts(db, current_user.id)
    return UserPreferencesResponse(items=liked_posts)


@user_router.get("/me/bookmarked-posts", response_model=UserPreferencesResponse)
def get_user_bookmarked_posts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get List Of Post IDs That The Current User Has Bookmarked.
    """
    bookmarked_posts = user_crud.get_user_bookmarked_posts(db, current_user.id)
    return UserPreferencesResponse(items=bookmarked_posts)


@user_router.get("/my/following-list", response_model=UserPreferencesResponse)
def get_my_following_list(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get List Of User IDs That The Current User Is Following.
    """
    following_users = user_crud.get_user_following_ids(db, current_user.id)
    return UserPreferencesResponse(items=following_users)


# --- Get User By ID ---
@user_router.get("/{user_id}", response_model=UserPublic)
def get_user_by_id(
    user_id: uuid.UUID,
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    Get A User's Public Profile By User ID.
    """
    current_user_id = current_user.id if current_user else None
    user = user_crud.get_with_privacy_check(db, user_id, current_user_id)
    
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    
    # --- Additional Privacy Check For Private Accounts Without Authentication ---
    if user.private_account and not current_user:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is private")
    
    return user


# --- Get User Statistics ---
@user_router.get("/{user_id}/stats", response_model=UserStats)
def get_user_stats(
    user_id: uuid.UUID,
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    Get User Statistics (Posts, Followers, Following Counts).
    """
    current_user_id = current_user.id if current_user else None
    
    # --- Check If User Exists And Is Viewable ---
    user = user_crud.get_with_privacy_check(db, user_id, current_user_id)
    
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    
    # --- Additional Privacy Check For Private Accounts Without Authentication ---
    if user.private_account and not current_user:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is private")
    
    # --- Get User Statistics ---
    stats = user_crud.get_user_stats(db, user_id)
    
    return stats



# --- Get User Stats Overview ---
@user_router.get("/stats/overview", response_model=dict)
def get_user_stats_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    Get Overview Statistics For Users (Total Users, New Users, Etc.).
    """
    stats = user_crud.get_user_stats(db)
    
    # --- Add Requesting User Info ---
    stats["requesting_user_id"] = str(current_user.id)
    
    return stats 