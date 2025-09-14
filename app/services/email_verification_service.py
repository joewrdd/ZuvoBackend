from datetime import datetime, UTC, timedelta
from typing import Optional

from sqlmodel import Session, select

from app.models.email_verification_model import EmailVerification
from app.services.email_service import email_service


class EmailVerificationService:
    """
    Service For Managing Email Verification Codes
    """
    
    def send_verification_code(self, db: Session, email: str) -> bool:
        """
        Send A Verification Code To The Specified Email
        
        Args:
            db: Database Session
            email: Email Address To Send Code To
            
        Returns:
            bool: True If Code Sent Successfully, False Otherwise
        """
        try:
            # --- Generate Verification Code ---
            code = email_service.generate_verification_code()
            expires_at = datetime.now(UTC) + timedelta(minutes=10)  # 10 Minutes Expiry
            
            # --- Check If There's An Existing Verification For This Email ---
            existing_verification = db.exec(
                select(EmailVerification).where(EmailVerification.email == email)
            ).first()
            
            if existing_verification:
                # --- Update Existing Verification ---
                existing_verification.verification_code = code
                existing_verification.expires_at = expires_at
                existing_verification.verified = False
                existing_verification.attempts = 0
                existing_verification.updated_at = datetime.now(UTC)
                db.add(existing_verification)
            else:
                # --- Create New Verification ---
                verification = EmailVerification(
                    email=email,
                    verification_code=code,
                    expires_at=expires_at
                )
                db.add(verification)
            
            db.commit()
            
            # --- Send Email ---
            email_sent = email_service.send_verification_email(email, code)
            
            if not email_sent:
                print(f"Failed To Send Email To: {email}")
                return False
            
            return True
            
        except Exception as e:
            print(f"Error Sending Verification Code: {str(e)}")
            db.rollback()
            return False
    
    def verify_code(self, db: Session, email: str, code: str) -> tuple[bool, str]:
        """
        Verify The Email Verification Code
        
        Args:
            db: Database Session
            email: Email Address
            code: Verification Code To Verify
            
        Returns:
            tuple[bool, str]: (Success, Message)
        """
        try:
            # --- Get Verification Record ---
            verification = db.exec(
                select(EmailVerification).where(EmailVerification.email == email)
            ).first()
            
            if not verification:
                return False, "No verification code found for this email"
            
            # --- Check If Already Verified ---
            if verification.verified:
                return False, "Email already verified"
            
            # --- Check If Code Expired ---
            current_time = datetime.now(UTC)
            expires_at = verification.expires_at
            
            # --- Ensure Both Datetimes Are UTC-Aware For Comparison ---
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=UTC)
            
            if current_time > expires_at:
                return False, "Verification code has expired. Please request a new one"
            
            # --- Check Attempts Limit (Max 5 Attempts) ---
            if verification.attempts >= 5:
                return False, "Too many failed attempts. Please request a new verification code"
            
            # --- Verify Code ---
            if verification.verification_code != code:
                # --- Increment Failed Attempts ---
                verification.attempts += 1
                verification.updated_at = datetime.now(UTC)
                db.add(verification)
                db.commit()
                
                remaining_attempts = 5 - verification.attempts
                return False, f"Invalid verification code. {remaining_attempts} attempts remaining"
            
            # --- Code Is Correct - Mark As Verified ---
            verification.verified = True
            verification.updated_at = datetime.now(UTC)
            db.add(verification)
            db.commit()
            
            return True, "Email verified successfully"
            
        except Exception as e:
            print(f"Error Verifying Code: {str(e)}")
            db.rollback()
            return False, "An error occurred while verifying the code"
    
    def is_email_verified(self, db: Session, email: str) -> bool:
        """
        Check If Email Is Verified
        
        Args:
            db: Database Session
            email: Email Address To Check
            
        Returns:
            bool: True If Email Is Verified, False Otherwise
        """
        verification = db.exec(
            select(EmailVerification).where(
                EmailVerification.email == email,
                EmailVerification.verified == True
            )
        ).first()
        
        return verification is not None
    
    def cleanup_expired_codes(self, db: Session) -> int:
        """
        Remove Expired Verification Codes From Database
        
        Args:
            db: Database Session
            
        Returns:
            int: Number Of Records Cleaned Up
        """
        try:
            current_time = datetime.now(UTC)
            expired_verifications = db.exec(
                select(EmailVerification).where(
                    EmailVerification.expires_at < current_time.replace(tzinfo=None)
                )
            ).all()
            
            count = len(expired_verifications)
            
            for verification in expired_verifications:
                db.delete(verification)
            
            db.commit()
            return count
            
        except Exception as e:
            print(f"Error Cleaning Up Expired Codes: {str(e)}")
            db.rollback()
            return 0


# --- Create Global Email Verification Service Instance ---
email_verification_service = EmailVerificationService()