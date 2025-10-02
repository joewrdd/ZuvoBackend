from typing import Optional, Any, Dict
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel
import uuid

from app.payment.models import PaymentStatus, PaymentProvider

class PaymentRequest(BaseModel):
    avatar_id: uuid.UUID
    return_url: Optional[str] = None

class PaymentResponse(BaseModel):
    transaction_id: uuid.UUID
    payment_link: str
    amount: Decimal
    currency: str
    status: PaymentStatus

class PaymentStatusResponse(BaseModel):
    transaction_id: uuid.UUID
    status: PaymentStatus
    amount: Decimal
    currency: str
    avatar_id: uuid.UUID
    created_at: datetime
    completed_at: Optional[datetime]
    failure_reason: Optional[str]

class DodoPaymentLinkRequest(BaseModel):
    payment_link: bool = True
    billing: Dict[str, Any]
    customer: Dict[str, str]
    product_cart: list[Dict[str, Any]]
    return_url: str

class DodoPaymentLinkResponse(BaseModel):
    id: str
    payment_link: str
    status: str

class WebhookPayload(BaseModel):
    id: str
    type: str
    data: Dict[str, Any]
    created_at: str

class PaymentWebhookEvent(BaseModel):
    event_id: str
    event_type: str
    payment_id: Optional[str] = None
    status: Optional[str] = None
    amount: Optional[float] = None
    currency: Optional[str] = None
    customer_email: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None