import uuid
from datetime import datetime
from typing import Optional

from pydantic import EmailStr
from sqlmodel import SQLModel, Field


# Base user fields (shared across schemas)
class UserBase(SQLModel):
    username: str = Field(max_length=50)
    email: EmailStr = Field(max_length=255)
    first_name: str = Field(max_length=100)
    last_name: str = Field(max_length=100)


# For user registration
class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=40)
    confirm_password: str = Field(min_length=8, max_length=40)
    # Optional fields for registration
    bio: Optional[str] = Field(default=None, max_length=500)
    date_of_birth: Optional[datetime] = Field(default=None)
    location: Optional[str] = Field(default=None, max_length=100)
    website: Optional[str] = Field(default=None, max_length=255)
    private_account: Optional[bool] = Field(default=False)


# For reading full user data (private profile)
class UserRead(UserBase):
    id: uuid.UUID
    bio: Optional[str] = None
    profile_picture_url: Optional[str] = None
    cover_photo_url: Optional[str] = None
    date_of_birth: Optional[datetime] = None
    location: Optional[str] = None
    website: Optional[str] = None
    verified: bool
    private_account: bool
    created_at: datetime
    updated_at: datetime
    last_active_at: Optional[datetime] = None


# For public profile views (limited info)
class UserPublic(SQLModel):
    id: uuid.UUID
    username: str
    first_name: str
    last_name: str
    bio: Optional[str] = None
    profile_picture_url: Optional[str] = None
    cover_photo_url: Optional[str] = None
    location: Optional[str] = None
    website: Optional[str] = None
    verified: bool
    created_at: datetime


# For updating user profile
class UserUpdate(SQLModel):
    username: Optional[str] = Field(default=None, max_length=50)
    first_name: Optional[str] = Field(default=None, max_length=100)
    last_name: Optional[str] = Field(default=None, max_length=100)
    bio: Optional[str] = Field(default=None, max_length=500)
    date_of_birth: Optional[datetime] = Field(default=None)
    location: Optional[str] = Field(default=None, max_length=100)
    website: Optional[str] = Field(default=None, max_length=255)
    profile_picture_url: Optional[str] = Field(default=None, max_length=500)
    cover_photo_url: Optional[str] = Field(default=None, max_length=500)
    private_account: Optional[bool] = Field(default=None)


# For token authentication
class Token(SQLModel):
    access_token: str
    token_type: str


# For token payload
class TokenPayload(SQLModel):
    sub: Optional[str] = None


# For login
class UserLogin(SQLModel):
    email: EmailStr
    password: str