import uuid
import httpx
import json
from typing import Optional, List, Dict, Any
from decimal import Decimal
from sqlmodel import Session, select
from datetime import datetime, UTC

from app.core.config import settings
from app.payment.models import PaymentTransaction, PaymentStatus, PaymentProvider, WebhookEvent
from app.payment.schemas import (
    PaymentRequest, PaymentResponse, PaymentStatusResponse,
    DodoPaymentLinkRequest, DodoPaymentLinkResponse, PaymentWebhookEvent
)
from app.services.avatar_service import avatar_crud
from app.models.user_model import User


class PaymentService:
    def __init__(self):
        self.base_url = settings.DODO_PAYMENTS_BASE_URL
        self.api_key = settings.DODO_PAYMENTS_API
        self.webhook_secret = settings.DODO_PAYMENTS_WEBHOOK

    async def create_payment_link(
        self,
        db: Session,
        user: User,
        payment_request: PaymentRequest
    ) -> PaymentResponse:
        # Get Avatar Details From Database
        avatar = avatar_crud.get(db, payment_request.avatar_id)
        if not avatar:
            raise ValueError("Avatar Not Found")
        
        if avatar.available <= 0:
            raise ValueError("Avatar Is Not Available")

        # Check If User Already Owns This Avatar
        existing = db.exec(
            select(PaymentTransaction).where(
                PaymentTransaction.user_id == user.id,
                PaymentTransaction.avatar_id == payment_request.avatar_id,
                PaymentTransaction.status == PaymentStatus.SUCCEEDED
            )
        ).first()

        if existing:
            raise ValueError("You Already Own This Avatar")

        # Create Payment Transaction Record
        transaction = PaymentTransaction(
            user_id=user.id,
            avatar_id=payment_request.avatar_id,
            amount=avatar.price,
            currency="USD",
            status=PaymentStatus.PENDING,
            provider=PaymentProvider.DODO_PAYMENTS
        )

        db.add(transaction)
        db.commit()
        db.refresh(transaction)

        # Create Payment Link Via Dodo Payments API
        try:
            payment_link = await self._create_dodo_payment_link(
                avatar=avatar,
                user=user,
                transaction_id=transaction.id,
                return_url=payment_request.return_url or "zuvo://payment-status"
            )

            # Update Transaction With Payment Link Details
            transaction.payment_link_id = payment_link.id
            transaction.dodo_payment_id = payment_link.id
            db.add(transaction)
            db.commit()

            return PaymentResponse(
                transaction_id=transaction.id,
                payment_link=payment_link.payment_link,
                amount=transaction.amount,
                currency=transaction.currency,
                status=transaction.status
            )

        except Exception as e:
            # Update Transaction Status To Failed
            transaction.status = PaymentStatus.FAILED
            transaction.failure_reason = str(e)
            db.add(transaction)
            db.commit()
            raise

    async def _create_dodo_payment_link(
        self,
        avatar,
        user: User,
        transaction_id: uuid.UUID,
        return_url: str
    ) -> DodoPaymentLinkResponse:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        # Prepare The Payment Request Data (based on Dodo Payments API docs)
        payment_data = {
            "payment_link": True,
            "billing": {
                "city": "Default City",
                "country": "US",
                "state": "Default State",
                "street": "Default Street",
                "zipcode": "10001"
            },
            "customer": {
                "email": user.email,
                "name": f"{user.first_name} {user.last_name}"
            },
            "product_cart": [{
                "product_id": settings.DODO_PAYMENTS_PRODUCT_ID,  # Pay What You Want Product
                "quantity": 1,
                "amount": int(avatar.price * 100)  # Convert Decimal to cents 
            }],
            "return_url": return_url,
            "metadata": {
                "transaction_id": str(transaction_id),
                "user_id": str(user.id),
                "avatar_id": str(avatar.id)
            }
        }
        api_url = f"{self.base_url}/payments"

        async with httpx.AsyncClient() as client:
            response = await client.post(
                api_url,
                headers=headers,
                json=payment_data
            )

            if response.status_code != 200:
                raise Exception(f"Failed To Create Payment Link: {response.text}")

            response_data = response.json()
            return DodoPaymentLinkResponse(
                id=response_data.get("id", ""),
                payment_link=response_data.get("payment_link", ""),
                status=response_data.get("status", "")
            )

    def get_payment_status(self, db: Session, transaction_id: uuid.UUID) -> Optional[PaymentStatusResponse]:
        transaction = db.get(PaymentTransaction, transaction_id)
        if not transaction:
            return None

        return PaymentStatusResponse(
            transaction_id=transaction.id,
            status=transaction.status,
            amount=transaction.amount,
            currency=transaction.currency,
            avatar_id=transaction.avatar_id,
            created_at=transaction.created_at,
            completed_at=transaction.completed_at,
            failure_reason=transaction.failure_reason
        )

    async def verify_payment_with_provider(self, db: Session, transaction_id: uuid.UUID, user_id: uuid.UUID) -> Optional[PaymentStatusResponse]:
        """Check payment status directly with Dodo Payments API (no webhook needed)"""
        transaction = db.get(PaymentTransaction, transaction_id)
        if not transaction or transaction.user_id != user_id:
            return None

        if transaction.status in [PaymentStatus.SUCCEEDED, PaymentStatus.FAILED]:
            return self.get_payment_status(db, transaction_id)

        if transaction.dodo_payment_id:
            try:
                url = f"{self.base_url}/payments/{transaction.dodo_payment_id}"
                print(f"=== VERIFYING WITH DODO: {url} ===")
                
                async with httpx.AsyncClient() as client:
                    response = await client.get(url, headers={"Authorization": f"Bearer {self.api_key}"})
                    
                print(f"Dodo Response: {response.status_code} - {response.text[:200]}")
                
                if response.status_code == 200:
                    data = response.json()
                    dodo_status = data.get("status", "").lower()
                    
                    if dodo_status == "succeeded":
                        print("=== PAYMENT SUCCEEDED - GRANTING AVATAR ===")
                        transaction.status = PaymentStatus.SUCCEEDED
                        transaction.completed_at = datetime.now(UTC)
                        transaction.payment_metadata = json.dumps(data)
                        avatar_crud.purchase_avatar(db, transaction.user_id, transaction.avatar_id)
                        db.add(transaction)
                        db.commit()
                    elif dodo_status == "failed":
                        transaction.status = PaymentStatus.FAILED
                        transaction.failure_reason = data.get("failure_reason", "Payment failed")
                        db.add(transaction)
                        db.commit()
            except Exception as e:
                print(f"Error verifying with Dodo: {e}")

        return self.get_payment_status(db, transaction_id)

    def get_user_payments(self, db: Session, user_id: uuid.UUID) -> List[PaymentStatusResponse]:
        statement = select(PaymentTransaction).where(
            PaymentTransaction.user_id == user_id
        ).order_by(PaymentTransaction.created_at.desc())

        transactions = db.exec(statement).all()

        return [
            PaymentStatusResponse(
                transaction_id=t.id,
                status=t.status,
                amount=t.amount,
                currency=t.currency,
                avatar_id=t.avatar_id,
                created_at=t.created_at,
                completed_at=t.completed_at,
                failure_reason=t.failure_reason
            )
            for t in transactions
        ]

    def process_webhook_event(self, db: Session, event_data: Dict[str, Any]) -> bool:
        try:
            # Create Webhook Record
            webhook_event = WebhookEvent(
                event_id=event_data.get("id", str(uuid.uuid4())),
                event_type=event_data.get("type", "unknown"),
                payload=json.dumps(event_data),
                processed=False
            )
            db.add(webhook_event)
            db.commit()
            db.refresh(webhook_event)

            # Extract Payment Info
            data = event_data.get("data", {})
            status = data.get("status")

            # Get Transaction ID From Metadata
            metadata = data.get("metadata", {})
            transaction_id_str = metadata.get("transaction_id")

            if not transaction_id_str:
                webhook_event.processing_error = "No transaction_id in webhook metadata"
                db.add(webhook_event)
                db.commit()
                return False

            transaction = db.get(PaymentTransaction, uuid.UUID(transaction_id_str))
            if not transaction:
                webhook_event.processing_error = f"No transaction found for transaction_id: {transaction_id_str}"
                db.add(webhook_event)
                db.commit()
                return False

            # Link Webhook To Transaction
            webhook_event.payment_transaction_id = transaction.id
            webhook_event.dodo_payment_id = data.get("id")

            # Process Event Type
            if event_data.get("type") == "payment.succeeded" and status == "succeeded":
                return self._handle_payment_success(db, transaction, webhook_event, data)
            elif event_data.get("type") == "payment.failed" and status == "failed":
                return self._handle_payment_failure(db, transaction, webhook_event, data)
            else:
                if status in ["processing", "pending", "cancelled"]:
                    transaction.status = PaymentStatus(status)
                    transaction.updated_at = datetime.now(UTC)
                    db.add(transaction)

                webhook_event.processed = True
                webhook_event.processed_at = datetime.now(UTC)
                db.add(webhook_event)
                db.commit()
                return True

        except Exception as e:
            if 'webhook_event' in locals():
                webhook_event.processing_error = str(e)
                webhook_event.processed_at = datetime.now(UTC)
                db.add(webhook_event)
                db.commit()
            return False


    def _handle_payment_success(
        self,
        db: Session,
        transaction: PaymentTransaction,
        webhook_event: WebhookEvent,
        payment_data: Dict[str, Any]
    ) -> bool:
        try:
            # Update Transaction Status
            transaction.status = PaymentStatus.SUCCEEDED
            transaction.completed_at = datetime.now(UTC)
            transaction.updated_at = datetime.now(UTC)
            transaction.payment_metadata = json.dumps(payment_data)

            # Purchase The Avatar For The User
            avatar_crud.purchase_avatar(db, transaction.user_id, transaction.avatar_id)

            # Mark webhook as processed
            webhook_event.processed = True
            webhook_event.processed_at = datetime.now(UTC)

            db.add(transaction)
            db.add(webhook_event)
            db.commit()

            return True

        except Exception as e:
            webhook_event.processing_error = f"Error processing payment success: {str(e)}"
            webhook_event.processed_at = datetime.now(UTC)
            db.add(webhook_event)
            db.commit()
            return False

    def _handle_payment_failure(
        self,
        db: Session,
        transaction: PaymentTransaction,
        webhook_event: WebhookEvent,
        payment_data: Dict[str, Any]
    ) -> bool:
        try:
            # Update Transaction Status
            transaction.status = PaymentStatus.FAILED
            transaction.updated_at = datetime.now(UTC)
            transaction.failure_reason = payment_data.get("failure_reason", "Payment failed")
            transaction.payment_metadata = json.dumps(payment_data)

            # Mark Webhook As Processed
            webhook_event.processed = True
            webhook_event.processed_at = datetime.now(UTC)

            db.add(transaction)
            db.add(webhook_event)
            db.commit()

            return True

        except Exception as e:
            webhook_event.processing_error = f"Error processing payment failure: {str(e)}"
            webhook_event.processed_at = datetime.now(UTC)
            db.add(webhook_event)
            db.commit()
            return False


payment_service = PaymentService()