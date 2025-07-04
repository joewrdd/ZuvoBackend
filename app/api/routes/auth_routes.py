from datetime import timedelta
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlmodel import Session

from app.core.config import settings
from app.core.security import create_access_token, get_current_user, validate_password
from app.db.session import get_db
from app.models.user_model import User
from app.schemas.user_schema import UserCreate, UserRead, UserUpdate, UserPublic, Token
from app.services.user_service import user_crud 

auth_router = APIRouter(
    prefix="/auth",
    tags=["auth"]
)


@auth_router.post("/signup", response_model=UserRead)
def signup(user_in: UserCreate, db: Session = Depends(get_db)) -> Any:
    """
    Create a new user 
    """
    # Check if a user with this email already exists
    existing_user = user_crud.get_by_email(db, email=user_in.email)
    if existing_user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")

    # Check if username is already taken
    existing_username = user_crud.get_by_username(db, username=user_in.username)
    if existing_username:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already taken")

    # Validate password
    error_message = validate_password(user_in.password, user_in.confirm_password)
    if error_message:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error_message)

    # Create a new user
    user = user_crud.create(db, obj_in=user_in)
    
    # Update last active timestamp
    user_crud.update_last_active(db, user)
    
    return user


@auth_router.post("/login", response_model=Token)
def login(db: Session = Depends(get_db), form_data: OAuth2PasswordRequestForm = Depends()) -> Any:
    """
    OAuth2 compatible token login, get an access token for future requests
    """
    user = user_crud.authenticate(db, email=form_data.username, password=form_data.password)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")

    # Update last active timestamp
    user_crud.update_last_active(db, user)

    # Create an access token
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return {
        "access_token": create_access_token(user.id, expires_delta=access_token_expires),
        "token_type": "bearer",
    }


@auth_router.get("/me", response_model=UserRead)
def read_users_me(current_user: User = Depends(get_current_user)) -> Any:
    """
    Get current user
    """
    return current_user


@auth_router.post("/logout", response_model=Dict[str, str])
def logout(current_user: User = Depends(get_current_user)) -> Dict[str, str]:
    """
    Logout endpoint. Since JWT is stateless, this endpoint simply acknowledges the logout request.
    The client should discard the token.
    """
    return {"message": "Successfully logged out"}


@auth_router.put("/update-profile", response_model=UserRead)
def update_profile(
    profile_update: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    Update the current user's profile information.
    """
    # Check if username is being updated and if it's already taken
    if profile_update.username and profile_update.username != current_user.username:
        existing_user = user_crud.get_by_username(db, username=profile_update.username)
        if existing_user:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already taken")
    
    # Update the user profile
    updated_user = user_crud.update(db, db_obj=current_user, obj_in=profile_update)
    
    return updated_user


@auth_router.get("/profile/{username}", response_model=UserPublic)
def get_public_profile(username: str, db: Session = Depends(get_db)) -> Any:
    """
    Get a user's public profile by username.
    """
    user = user_crud.get_by_username(db, username=username)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    
    # Check if account is private (you might want to add friendship logic here later)
    if user.private_account:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is private")
    
    return user


@auth_router.delete("/delete-account", response_model=Dict[str, str])
def delete_account(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Dict[str, str]:
    """
    Delete the current user's account permanently.
    This action cannot be undone.
    """
    # Delete the user from the database
    user_deleted = user_crud.remove(db, item_id=current_user.id)
    
    if not user_deleted:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to delete account")
    
    return {"message": "Account successfully deleted"}