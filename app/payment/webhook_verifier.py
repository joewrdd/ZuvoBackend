import hmac
import hashlib
import time
import base64
import json
from typing import Optional, Dict, Any
from fastapi import HTTPException, Request

from app.core.config import settings

class WebhookVerificationError(Exception):
    """Custom Exception For Webhook Verification Failures"""
    pass

def verify_webhook_signature(
    payload: str,
    headers: Dict[str, str],
    webhook_secret: Optional[str] = None
) -> bool:
    """
    Verify Webhook Signature Using Dodo Payments Standard Webhook Verification
    Similar to standardwebhooks library implementation
    """
    secret = webhook_secret or settings.DODO_PAYMENTS_WEBHOOK
    
    # Remove whsec_ prefix if present
    if secret.startswith('whsec_'):
        secret = secret[6:]  # Remove 'whsec_' prefix
    
    if not secret:
        raise WebhookVerificationError("Webhook Secret Not Configured")
    
    # Extract Headers
    webhook_id = headers.get("webhook-id")
    webhook_timestamp = headers.get("webhook-timestamp") 
    webhook_signature = headers.get("webhook-signature")
    
    if not all([webhook_id, webhook_timestamp, webhook_signature]):
        raise WebhookVerificationError("Missing Required Webhook Headers")
    
    # Verify Timestamp (Prevent Replay Attacks)
    try:
        timestamp = int(webhook_timestamp)
        current_time = int(time.time())
        
        # Allow 5 Minutes Tolerance For Clock Skew
        if abs(current_time - timestamp) > 300:
            raise WebhookVerificationError("Webhook Timestamp Too Old")
            
    except ValueError:
        raise WebhookVerificationError("Invalid Webhook Timestamp Format")
    
    # Create Signed Payload
    signed_payload = f"{webhook_id}.{webhook_timestamp}.{payload}"
    
    # Parse Signature Header (Format: "v1,signature1 v1,signature2")
    signatures = []
    for sig_pair in webhook_signature.split(" "):
        if "," in sig_pair:
            version, signature = sig_pair.split(",", 1)
            if version == "v1":
                signatures.append(signature)
    
    if not signatures:
        raise WebhookVerificationError("No Valid Signatures Found")
        
    # Verify At Least One Signature Matches
    expected_signature = base64.b64encode(
        hmac.new(
            secret.encode('utf-8'),
            signed_payload.encode('utf-8'),
            hashlib.sha256
        ).digest()
    ).decode('utf-8')
    
    # Use Constant Time Comparison To Prevent Timing Attacks
    valid_signature = any(
        hmac.compare_digest(expected_signature, sig) 
        for sig in signatures
    )
    
    if not valid_signature:
        raise WebhookVerificationError("Invalid Webhook Signature")
    
    return True

async def verify_dodo_webhook(request: Request) -> Dict[str, Any]:
    """
    Verify Dodo Payments Webhook using Standard Webhooks approach
    """
    try:
        # Get Raw Body
        body = await request.body()
        payload_str = body.decode('utf-8')
        
        # Extract Headers  
        webhook_id = request.headers.get("webhook-id", "")
        webhook_timestamp = request.headers.get("webhook-timestamp", "")
        webhook_signature = request.headers.get("webhook-signature", "")
        
        if not all([webhook_id, webhook_timestamp, webhook_signature]):
            raise WebhookVerificationError("Missing required webhook headers")
        
        secret = settings.DODO_PAYMENTS_WEBHOOK
        if secret.startswith('whsec_'):
            secret = secret[6:]
        
        try:
            secret_bytes = base64.b64decode(secret)
        except Exception as e:
            secret_bytes = secret.encode('utf-8')
        
        signed_payload = f"{webhook_id}.{webhook_timestamp}.{payload_str}"
        
        expected_signature = base64.b64encode(
            hmac.new(
                secret_bytes,  
                signed_payload.encode('utf-8'),
                hashlib.sha256
            ).digest()
        ).decode('utf-8')
        
        if "," in webhook_signature:
            version, received_signature = webhook_signature.split(",", 1)
            if version != "v1":
                raise WebhookVerificationError(f"Unsupported signature version: {version}")
        else:
            raise WebhookVerificationError("Invalid signature format")
        
        if not hmac.compare_digest(expected_signature, received_signature):
            raise WebhookVerificationError("Signature verification failed")
                
        # Parse JSON Payload
        payload = json.loads(payload_str)
        
        return payload
        
    except WebhookVerificationError as e:
        print(f"Webhook verification error: {str(e)}")
        raise HTTPException(
            status_code=400,
            detail=f"Webhook Verification Failed: {str(e)}"
        )
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=400,
            detail="Invalid JSON Payload"
        )
    except Exception as e:
        print(f"Unexpected webhook error: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Webhook Processing Error: {str(e)}"
        )

def create_test_webhook_signature(payload: str, webhook_id: str, timestamp: int) -> str:
    """
    Create A Test Webhook Signature For Development/Testing
    """
    secret = settings.DODO_PAYMENTS_WEBHOOK
    signed_payload = f"{webhook_id}.{timestamp}.{payload}"
    
    signature = base64.b64encode(
        hmac.new(
            secret.encode('utf-8'),
            signed_payload.encode('utf-8'),
            hashlib.sha256
        ).digest()
    ).decode('utf-8')
    
    return f"v1,{signature}"