import uuid
from datetime import datetime, UTC
from typing import Optional, TYPE_CHECKING
from enum import Enum
from decimal import Decimal

from sqlmodel import Field, SQLModel, Relationship
from sqlalchemy import Column, Numeric, CheckConstraint, ForeignKey

if TYPE_CHECKING:
    from app.models.user_model import User
    from app.models.avatar_model import Avatar

class PaymentStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"

class PaymentProvider(str, Enum):
    DODO_PAYMENTS = "dodo_payments"

class PaymentTransaction(SQLModel, table=True):
    
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    
    user_id: uuid.UUID = Field(sa_column=Column(ForeignKey("user.id", ondelete="CASCADE")))
    avatar_id: uuid.UUID = Field(sa_column=Column(ForeignKey("avatar.id", ondelete="RESTRICT")))
    
    payment_link_id: Optional[str] = Field(default=None, max_length=255)
    dodo_payment_id: Optional[str] = Field(default=None, max_length=255, index=True)
    amount: Decimal = Field(sa_column=Column(Numeric(10, 2)), description="Amount in USD")
    currency: str = Field(default="USD", max_length=3)
    
    status: PaymentStatus = Field(default=PaymentStatus.PENDING)
    provider: PaymentProvider = Field(default=PaymentProvider.DODO_PAYMENTS)
    
    payment_metadata: Optional[str] = Field(default=None, description="JSON metadata from provider")
    failure_reason: Optional[str] = Field(default=None, max_length=500)
    
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    completed_at: Optional[datetime] = Field(default=None)
    
    user: "User" = Relationship()
    avatar: "Avatar" = Relationship()

class WebhookEvent(SQLModel, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    
    event_id: str = Field(max_length=255, unique=True, index=True, description="Webhook event ID from provider")
    event_type: str = Field(max_length=100, description="Type of webhook event")
    dodo_payment_id: Optional[str] = Field(default=None, max_length=255, index=True)
    
    payload: str = Field(description="Raw webhook payload JSON")
    processed: bool = Field(default=False)
    processing_error: Optional[str] = Field(default=None, max_length=1000)
    
    payment_transaction_id: Optional[uuid.UUID] = Field(
        default=None, 
        sa_column=Column(ForeignKey("paymenttransaction.id", ondelete="SET NULL"))
    )
    
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    processed_at: Optional[datetime] = Field(default=None)
    
    payment_transaction: Optional[PaymentTransaction] = Relationship()