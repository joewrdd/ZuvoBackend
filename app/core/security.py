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

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def create_access_token(subject: Union[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    """
    Create a JWT access token
    """
    expire = datetime.now(UTC) + expires_delta if expires_delta \
        else datetime.now(UTC) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode = {"exp": expire, "sub": str(subject)}
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a password against a hash
    """
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    """
    Hash a password
    """
    return pwd_context.hash(password)


async def get_current_user(db: Session = Depends(get_db), token: str = Depends(oauth2_scheme)) -> User:
    """
    Get the current user from the token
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


def validate_password(password: str, confirm_password: str) -> str | None:
    """
    Validate password complexity and matching.
    Returns None if valid, or an error message if invalid.
    """
    # Check if passwords match
    if password != confirm_password:
        return "Passwords do not match"

    # Define allowed special characters
    allowed_special_chars = "!@#$%^&*(),.?\":{}|<>-"

    # Check for complexity requirements
    has_uppercase = bool(re.search(r'[A-Z]', password))
    has_lowercase = bool(re.search(r'[a-z]', password))
    has_digit = bool(re.search(r'\d', password))
    has_special = bool(re.search(r'[!@#$%^&*(),.?":{}|<>-]', password))

    if not (has_uppercase and has_lowercase and has_digit and has_special):
        return "Password must contain at least one uppercase letter, one lowercase letter, one number, and one special character"

    # Check for non-allowed characters
    allowed_chars = set(allowed_special_chars + 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789')
    for char in password:
        if char not in allowed_chars:
            return f"Password contains invalid character: '{char}'. Only letters, numbers, and the following special characters are allowed: {allowed_special_chars}"

    return None