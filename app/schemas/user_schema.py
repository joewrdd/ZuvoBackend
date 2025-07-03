import uuid
from typing import Optional

from pydantic import EmailStr
from sqlmodel import SQLModel, Field


# Shared base for create/read/update
class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255, nullable=False)
    name: str = Field(default=None, max_length=255, nullable=False)


# For user registration
class UserCreate(SQLModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=40)
    confirm_password: str = Field(min_length=8, max_length=40)
    name: str = Field(default=None, max_length=255)


# For reading user data (output)
class UserRead(UserBase):
    id: uuid.UUID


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