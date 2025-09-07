import re
from datetime import datetime, timedelta, UTC
from typing import Any, Optional, Union

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import ValidationError
from sqlmodel import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.user_model import User
from app.schemas.user_schema import TokenPayload

# --- Password Context ---
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


# --- Create Access Token ---
def create_access_token(subject: Union[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    """
    Create A JWT Access Token
    """
    expire = datetime.now(UTC) + expires_delta if expires_delta \
        else datetime.now(UTC) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode = {"exp": expire, "sub": str(subject)}
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt


# --- Verify Password ---
def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify A Password Against A Hash
    """
    return pwd_context.verify(plain_password, hashed_password)


# --- Get Password Hash ---
def get_password_hash(password: str) -> str:
    """
    Hash A Password
    """
    return pwd_context.hash(password)


# --- Get Current User ---
async def get_current_user(db: Session = Depends(get_db), token: str = Depends(oauth2_scheme)) -> User:
    """
    Get The Current User From The Token
    """
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        token_data = TokenPayload(**payload)

    except (JWTError, ValidationError):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Could not validate credentials")

    user = db.get(User, token_data.sub)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    return user  # noqa


# --- Validate Password ---
def validate_password(password: str, confirm_password: str) -> str | None:
    """
    Validate Password Complexity And Matching.
    Returns None If Valid, Or An Error Message If Invalid. 
    """
    # --- Check If Passwords Match ---
    if password != confirm_password:
        return "Passwords do not match"

    # --- Define Allowed Special Characters ---
    allowed_special_chars = "!@#$%^&*(),.?\":{}|<>-"

    # --- Check For Complexity Requirements ---
    has_uppercase = bool(re.search(r'[A-Z]', password))
    has_lowercase = bool(re.search(r'[a-z]', password))
    has_digit = bool(re.search(r'\d', password))
    has_special = bool(re.search(r'[!@#$%^&*(),.?":{}|<>-]', password))

    if not (has_uppercase and has_lowercase and has_digit and has_special):
        return "Password must contain at least one uppercase letter, one lowercase letter, one number, and one special character"

    # --- Check For Non-Allowed Characters ---
    allowed_chars = set(allowed_special_chars + 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789')
    for char in password:
        if char not in allowed_chars:
            return f"Password contains invalid character: '{char}'. Only letters, numbers, and the following special characters are allowed: {allowed_special_chars}"

    return None