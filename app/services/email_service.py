import random
import resend
from typing import Optional

from app.core.config import settings


class EmailService:
    """
    Email Service For Sending Verification Codes And Other Email Communications
    """
    
    def __init__(self):
        # --- Resend Configuration (Add RESEND_API_KEY To Your .env File) ---
        self.resend_api_key = getattr(settings, 'RESEND_API_KEY', '')
        self.from_email = getattr(settings, 'FROM_EMAIL', 'noreply@zuvo.app')
        
        # --- Set Resend API Key ---
        if self.resend_api_key:
            resend.api_key = self.resend_api_key
    
    def generate_verification_code(self) -> str:
        """
        Generate A Random 6-Digit Verification Code
        """
        return str(random.randint(100000, 999999))
    
    def send_verification_email(self, email: str, code: str) -> bool:
        """
        Send Verification Email With OTP Code Using Resend
        
        Args:
            email: Recipient Email Address
            code: 6-Digit Verification Code
            
        Returns:
            bool: True If Email Sent Successfully, False Otherwise
        """
        try:
            # --- HTML Email Template ---
            html_content = f"""
            <!DOCTYPE html>
            <html>
              <body style="font-family: -apple-system, BlinkMacSystemFont, 'SF Pro Display', 'Segoe UI', Roboto, sans-serif; line-height: 1.6; color: #1a1a1a; max-width: 600px; margin: 0 auto; padding: 20px; background-color: #ffffff;">
                <div style="text-align: center; margin-bottom: 40px;">
                  <h1 style="color: #89C7EB; margin-bottom: 10px; font-weight: 600; font-size: 28px;">Welcome to Zuvo!</h1>
                  <p style="color: #666666; font-size: 16px; margin: 0; font-weight: 400;">Verify your email to get started</p>
                </div>
                
                <div style="background: #89C7EB; padding: 40px 30px; border-radius: 16px; text-align: center; margin: 30px 0; box-shadow: 0 4px 20px rgba(137, 199, 235, 0.15);">
                  <p style="color: white; font-size: 18px; margin-bottom: 24px; font-weight: 500;">Your verification code is:</p>
                  <div style="background: rgba(255,255,255,0.95); color: #1a1a1a; padding: 24px; border-radius: 12px; display: inline-block; box-shadow: 0 2px 12px rgba(0,0,0,0.1);">
                    <span style="font-size: 36px; font-weight: 700; letter-spacing: 8px; font-family: 'SF Mono', Monaco, 'Cascadia Code', 'Roboto Mono', Consolas, 'Courier New', monospace;">{code}</span>
                  </div>
                  <p style="color: rgba(255,255,255,0.9); font-size: 14px; margin-top: 20px; font-weight: 400;">This code expires in 10 minutes</p>
                </div>
                
                <div style="background: #f8fafc; padding: 20px; border-radius: 12px; border-left: 4px solid #89C7EB; margin: 30px 0;">
                  <p style="margin: 0; font-size: 14px; color: #374151;">
                    <strong style="color: #1a1a1a;">Security tip:</strong> Never share this code with anyone. Zuvo will never ask for your verification code via phone or email.
                  </p>
                </div>
                
                <div style="text-align: center; margin-top: 50px; padding-top: 30px; border-top: 1px solid #e5e7eb;">
                  <p style="color: #9ca3af; font-size: 12px; margin: 5px 0;">If you didn't request this code, please ignore this email.</p>
                  <p style="color: #9ca3af; font-size: 12px; margin: 5px 0;">© 2025 Zuvo Team. All rights reserved.</p>
                </div>
              </body>
            </html>
            """
            
            # --- Text Version For Email Clients That Don't Support HTML ---
            text_content = f"""
            Welcome to Zuvo!
            
            Your verification code is: {code}
            
            This code will expire in 10 minutes.
            
            If you didn't request this code, please ignore this email.
            
            Security tip: Never share this code with anyone.
            
            The Zuvo Team
            """
            
            # --- Check If Resend API Key Is Configured ---
            if self.resend_api_key:
                # --- Production: Use Resend SDK ---
                try:
                    print(f"========== Sending Email From: {self.from_email} ==========")
                    print(f"========== Resend API Key Present: {bool(self.resend_api_key)} ==========")
                    params: resend.Emails.SendParams = {
                        "from": self.from_email,
                        "to": [email],
                        "subject": "Zuvo - Email Verification Code",
                        "html": html_content,
                        "text": text_content
                    }
                    
                    email_result: resend.Email = resend.Emails.send(params)
                    print(f"========== Email Sent Successfully Via Resend To: {email} =========")
                    print(f"========== Email ID: {email_result.get('id', 'Unknown')} ==========")
                    return True
                    
                except Exception as resend_error:
                    print(f"Resend SDK Error: {str(resend_error)}")
                    if hasattr(resend_error, '__dict__'):
                        print(f"Error Details: {resend_error.__dict__}")
                    return False
            else:
                # --- Development: Log Email Instead Of Sending ---
                print("=" * 60)
                print("EMAIL VERIFICATION CODE (DEV MODE - NO RESEND KEY)")
                print("=" * 60)
                print(f"To: {email}")
                print(f"Subject: Zuvo - Email Verification Code")
                print(f"Code: {code}")
                print(f"Expires: 10 minutes from now")
                print("=" * 60)
                print("Add RESEND_API_KEY to .env to send real emails")
                print("=" * 60)
                return True
            
        except Exception as e:
            print(f"General Error Sending Email: {str(e)}")
            return False
        except Exception as e:
            print(f"Failed To Send Verification Email: {str(e)}")
            return False


# --- Create Global Email Service Instance ---
email_service = EmailService()