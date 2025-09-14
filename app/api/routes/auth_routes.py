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
from app.schemas.email_verification_schema import (
    SendVerificationCodeRequest, SendVerificationCodeResponse,
    VerifyEmailCodeRequest, VerifyEmailCodeResponse,
    CheckUsernameRequest, CheckUsernameResponse
)
from app.services.user_service import user_crud
from app.services.email_verification_service import email_verification_service 

auth_router = APIRouter(
    prefix="/auth",
    tags=["auth"]
)


@auth_router.post("/send-verification-code", response_model=SendVerificationCodeResponse)
def send_verification_code(
    request: SendVerificationCodeRequest, 
    db: Session = Depends(get_db)
) -> Any:
    """
    Send Email Verification Code To The Specified Email Address
    """
    # --- Check If Email Is Already Registered ---
    existing_user = user_crud.get_by_email(db, email=request.email)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Email already registered"
        )
    
    # --- Send Verification Code ---
    success = email_verification_service.send_verification_code(db, request.email)
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to send verification code. Please try again"
        )
    
    return SendVerificationCodeResponse(
        message="Verification code sent successfully",
        expires_in_minutes=10
    )


@auth_router.post("/verify-email-code", response_model=VerifyEmailCodeResponse)
def verify_email_code(
    request: VerifyEmailCodeRequest,
    db: Session = Depends(get_db)
) -> Any:
    """
    Verify Email Verification Code
    """
    # --- Verify The Code ---
    success, message = email_verification_service.verify_code(
        db, request.email, request.code
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=message
        )
    
    return VerifyEmailCodeResponse(
        message=message,
        verified=True
    )


@auth_router.post("/check-username", response_model=CheckUsernameResponse)
def check_username(request: CheckUsernameRequest, db: Session = Depends(get_db)) -> Any:
    """
    Check If Username Is Available For Registration
    """
    # --- Check If Username Is Already Taken ---
    existing_user = user_crud.get_by_username(db, username=request.username)
    
    if existing_user:
        return CheckUsernameResponse(
            available=False,
            message="Username is already taken"
        )
    
    return CheckUsernameResponse(
        available=True,
        message="Username is available"
    )


@auth_router.post("/signup", response_model=UserRead)
def signup(user_in: UserCreate, db: Session = Depends(get_db)) -> Any:
    """
    Create A New User After Email Verification
    """
    # --- Check If Email Is Verified ---
    if not email_verification_service.is_email_verified(db, user_in.email):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Email not verified. Please verify your email first"
        )
    
    # --- Check If A User With This Email Already Exists ---
    existing_user = user_crud.get_by_email(db, email=user_in.email)
    if existing_user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")

    # --- Check If Username Is Already Taken ---
    existing_username = user_crud.get_by_username(db, username=user_in.username)
    if existing_username:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already taken")

    # --- Validate Password ---
    error_message = validate_password(user_in.password, user_in.confirm_password)
    if error_message:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error_message)

    # --- Create A New User ---
    user = user_crud.create(db, obj_in=user_in)
    
    # --- Update Last Active Timestamp ---
    user_crud.update_last_active(db, user)
    
    return user


@auth_router.post("/login", response_model=Token)
def login(db: Session = Depends(get_db), form_data: OAuth2PasswordRequestForm = Depends()) -> Any:
    """
    OAuth2 Compatible Token Login, Get An Access Token For Future Requests
    """
    user = user_crud.authenticate(db, email=form_data.username, password=form_data.password)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password")

    # --- Update Last Active Timestamp ---
    user_crud.update_last_active(db, user)

    # --- Create An Access Token ---
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return {
        "access_token": create_access_token(user.id, expires_delta=access_token_expires),
        "token_type": "bearer",
    }


@auth_router.get("/me", response_model=UserRead)
def read_users_me(current_user: User = Depends(get_current_user)) -> Any:
    """
    Get Current User
    """
    return current_user


@auth_router.post("/logout", response_model=Dict[str, str])
def logout(current_user: User = Depends(get_current_user)) -> Dict[str, str]:
    """
    Logout Endpoint. Since JWT Is Stateless, This Endpoint Simply Acknowledges The Logout Request.
    The Client Should Discard The Token.
    """
    return {"message": "Successfully logged out"}


@auth_router.put("/update-profile", response_model=UserRead)
def update_profile(
    profile_update: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """
    Update The Current User's Profile Information.
    """
    # --- Check If Username Is Being Updated And If It's Already Taken ---
    if profile_update.username and profile_update.username != current_user.username:
        existing_user = user_crud.get_by_username(db, username=profile_update.username)
        if existing_user:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Username already taken")
    
    # --- Update The User Profile ---
    updated_user = user_crud.update(db, db_obj=current_user, obj_in=profile_update)
    
    return updated_user


@auth_router.get("/profile/{username}", response_model=UserPublic)
def get_public_profile(username: str, db: Session = Depends(get_db)) -> Any:
    """
    Get A User's Public Profile By Username.
    """
    user = user_crud.get_by_username(db, username=username)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    
    # --- Check If Account Is Private (You Might Want To Add Friendship Logic Here Later) ---
    if user.private_account:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This account is private")
    
    return user


@auth_router.delete("/delete-account", response_model=Dict[str, str])
def delete_account(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Dict[str, str]:
    """
    Delete The Current User's Account Permanently.
    This Action Cannot Be Undone.
    """
    # --- Delete The User From The Database ---
    user_deleted = user_crud.remove(db, item_id=current_user.id)
    
    if not user_deleted:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to delete account")
    
    return {"message": "Account successfully deleted"}