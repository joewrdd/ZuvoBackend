import uuid
from typing import List, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlmodel import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user_model import User
from app.models.avatar_model import AvatarType
from app.schemas.avatar_schema import AvatarRead, UserAvatarRead
from app.services.avatar_service import avatar_crud

avatar_router = APIRouter(
    prefix="/avatars",
    tags=["avatars"]
)

@avatar_router.get("/", response_model=List[AvatarRead])
def get_avatars(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    avatar_type: Optional[AvatarType] = Query(None),
    available_only: bool = Query(False),
    db: Session = Depends(get_db)
) -> Any:
    """Get all avatars with optional filtering"""
    if avatar_type:
        avatars = avatar_crud.get_by_type(db, avatar_type)
    elif available_only:
        avatars = avatar_crud.get_available(db)
    else:
        avatars = avatar_crud.get_all(db, skip, limit)
    
    return avatars

@avatar_router.get("/{avatar_id}", response_model=AvatarRead)
def get_avatar(
    avatar_id: uuid.UUID,
    db: Session = Depends(get_db)
) -> Any:
    """Get specific avatar by ID"""
    avatar = avatar_crud.get(db, avatar_id)
    if not avatar:
        raise HTTPException(status_code=404, detail="Avatar not found")
    return avatar

@avatar_router.get("/user/my-avatars", response_model=List[UserAvatarRead])
def get_my_avatars(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get current user's owned avatars"""
    user_avatars = avatar_crud.get_user_avatars(db, current_user.id)
    return user_avatars

@avatar_router.post("/purchase/{avatar_id}", response_model=UserAvatarRead)
def purchase_avatar(
    avatar_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Purchase an avatar"""
    try:
        user_avatar = avatar_crud.purchase_avatar(db, current_user.id, avatar_id)
        return user_avatar
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@avatar_router.put("/activate/{avatar_id}")
def activate_avatar(
    avatar_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Set an avatar as the user's active avatar"""
    success = avatar_crud.set_active_avatar(db, current_user.id, avatar_id)
    if not success:
        raise HTTPException(status_code=404, detail="Avatar not found or not owned by user")
    
    return {"message": "Avatar activated successfully"}

@avatar_router.get("/types/", response_model=List[str])
def get_avatar_types() -> Any:
    """Get all available avatar types"""
    return [avatar_type.value for avatar_type in AvatarType]