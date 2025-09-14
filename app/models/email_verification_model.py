import uuid
from datetime import datetime, UTC
from typing import Optional

from sqlmodel import SQLModel, Field


class EmailVerification(SQLModel, table=True):
    __tablename__ = "emailverifications"
    
    id: Optional[uuid.UUID] = Field(default_factory=uuid.uuid4, primary_key=True)
    email: str = Field(index=True, max_length=255)
    verification_code: str = Field(max_length=6)
    expires_at: datetime = Field()
    verified: bool = Field(default=False)
    attempts: int = Field(default=0, ge=0)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))