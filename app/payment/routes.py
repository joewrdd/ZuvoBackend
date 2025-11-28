import uuid
import json
from typing import List, Any, Dict
from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlmodel import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user_model import User
from app.payment.schemas import PaymentRequest, PaymentResponse, PaymentStatusResponse
from app.payment.service import payment_service
from app.payment.webhook_verifier import verify_dodo_webhook, create_test_webhook_signature

payment_router = APIRouter(
    prefix="/payments",
    tags=["payments"]
)

@payment_router.post("/create-payment-link", response_model=PaymentResponse)
async def create_payment_link(
    payment_request: PaymentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Create A Payment Link For Avatar Purchase"""
    try:
        payment_response = await payment_service.create_payment_link(
            db=db,
            user=current_user,
            payment_request=payment_request
        )
        return payment_response
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create payment link: {str(e)}")

@payment_router.get("/status/{transaction_id}", response_model=PaymentStatusResponse)
def get_payment_status(
    transaction_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get Payment Status For A Specific Transaction"""
    payment_status = payment_service.get_payment_status(db, transaction_id)
    if not payment_status:
        raise HTTPException(status_code=404, detail="Payment transaction not found")
    
    # Verify The Transaction Belongs To The Current User
    from app.payment.models import PaymentTransaction
    from sqlmodel import select
    
    transaction = db.exec(
        select(PaymentTransaction).where(PaymentTransaction.id == transaction_id)
    ).first()
    
    if not transaction or transaction.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Payment transaction not found")
    
    return payment_status

@payment_router.post("/verify/{transaction_id}", response_model=PaymentStatusResponse)
async def verify_payment(
    transaction_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Verify payment directly with Dodo API (no webhook needed)"""
    result = await payment_service.verify_payment_with_provider(db, transaction_id, current_user.id)
    if not result:
        raise HTTPException(status_code=404, detail="Payment transaction not found")
    return result

@payment_router.get("/my-payments", response_model=List[PaymentStatusResponse])
def get_my_payments(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get All Payment Transactions For The Current User"""
    return payment_service.get_user_payments(db, current_user.id)

@payment_router.post("/webhook/dodo-payments")
async def handle_dodo_payments_webhook(
    request: Request,
    db: Session = Depends(get_db)
) -> Any:
    """Handle Webhook Events From Dodo Payments"""
    try:
        # Verify Webhook Signature And Get Payload
        payload = await verify_dodo_webhook(request)
        
        # Process The Webhook Event
        print("=== PROCESSING WEBHOOK EVENT ===")
        print(f"Event type: {payload.get('type')}")
        print(f"Payment ID: {payload.get('data', {}).get('payment_id')}")
        print(f"Status: {payload.get('data', {}).get('status')}")
        print("===============================")
        
        success = payment_service.process_webhook_event(db, payload)
        
        if success:
            print("=============== Webhook Processed Successfully! ===============")
            return {"status": "success", "message": "Webhook processed successfully"}
        else:
            print("=============== Webhook Processing Failed! ===============")
            raise HTTPException(status_code=400, detail="Failed To Process Webhook")
            
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Webhook Processing Failed: {str(e)}")

@payment_router.get("/test-webhook")
async def test_webhook_endpoint(db: Session = Depends(get_db)) -> Any:
    """Test Endpoint To Simulate A Successful Payment Webhook - FOR TESTING ONLY"""
    import time
    
    test_payload = {
        "id": "test_webhook_123",
        "type": "payment.succeeded",
        "data": {
            "id": "pay_test_123",
            "status": "succeeded",
            "amount": 9.99,
            "currency": "USD",
            "customer": {
                "email": "test@example.com"
            }
        }
    }
    
    # Create Test Webhook Signature For Development
    webhook_id = "test_webhook_id_123"
    timestamp = int(time.time())
    payload_str = json.dumps(test_payload)
    signature = create_test_webhook_signature(payload_str, webhook_id, timestamp)
    
    success = payment_service.process_webhook_event(db, test_payload)
    
    return {
        "success": success, 
        "message": "Test Webhook Processed",
        "test_headers": {
            "webhook-id": webhook_id,
            "webhook-timestamp": str(timestamp),
            "webhook-signature": signature
        },
        "note": "curl/Postman Test"
    }