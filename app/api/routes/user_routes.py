import uuid
from typing import Any, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlmodel import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user_model import User
from app.schemas.user_schema import UserPublic
from app.services.user_service import user_crud

user_router = APIRouter(
    prefix="/users",
    tags=["users"]
)

@user_router.get("/search", response_model=List[UserPublic])
def search_users(
    query: str = Query(..., min_length=2, max_length=50, description="Search query for users"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=50),
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    Search for users by username, first name, or last name.
    Returns public user profiles only.
    """
    current_user_id = current_user.id if current_user else None
    
    # Get users from service
    users = user_crud.search_users(db, query, current_user_id, skip, limit)
    
    # Filter out private accounts that the current user can't view
    visible_users = user_crud.filter_visible_users(db, users, current_user_id)
    
    return visible_users


@user_router.get("/recommended", response_model=List[UserPublic])
def get_recommended_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=20),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    Get recommended users for the current user.
    Based on mutual connections and popular users.
    """
    recommended_users = user_crud.get_recommended_users(db, current_user.id, skip, limit)
    return recommended_users


@user_router.get("/popular", response_model=List[UserPublic])
def get_popular_users(
    skip: int = Query(0, ge=0),
    limit: int = Query(10, ge=1, le=20),
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    Get popular users (verified users and those with high engagement).
    """
    current_user_id = current_user.id if current_user else None
    popular_users = user_crud.get_popular_users(db, current_user_id, skip, limit)
    return popular_users


@user_router.get("/by-location", response_model=List[UserPublic])
def get_users_by_location(
    location: str = Query(..., min_length=2, max_length=100, description="Location to search for"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=50),
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    Find users by location.
    """
    current_user_id = current_user.id if current_user else None
    users = user_crud.get_users_by_location(db, location, current_user_id, skip, limit)
    return users


@user_router.get("/{user_id}", response_model=UserPublic)
def get_user_by_id(
    user_id: uuid.UUID,
    current_user: Optional[User] = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    Get a user's public profile by user ID.
    """
    current_user_id = current_user.id if current_user else None
    user = user_crud.get_with_privacy_check(db, user_id, current_user_id)
    
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    
    # Additional privacy check for private accounts without authentication
    if user.private_account and not current_user:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is private")
    
    return user


@user_router.get("/stats/overview", response_model=dict)
def get_user_stats_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    Get overview statistics for users (total users, new users, etc.)
    """
    stats = user_crud.get_user_stats(db)
    
    # Add requesting user info
    stats["requesting_user_id"] = str(current_user.id)
    
    return stats 