from pydantic import EmailStr
from sqlmodel import SQLModel


class SendVerificationCodeRequest(SQLModel):
    """
    Request Schema For Sending Email Verification Code
    """
    email: EmailStr


class SendVerificationCodeResponse(SQLModel):
    """
    Response Schema For Sending Email Verification Code
    """
    message: str
    expires_in_minutes: int


class VerifyEmailCodeRequest(SQLModel):
    """
    Request Schema For Verifying Email Code
    """
    email: EmailStr
    code: str


class VerifyEmailCodeResponse(SQLModel):
    """
    Response Schema For Verifying Email Code
    """
    message: str
    verified: bool


class CheckUsernameRequest(SQLModel):
    """
    Request Schema For Checking Username Availability
    """
    username: str


class CheckUsernameResponse(SQLModel):
    """
    Response Schema For Checking Username Availability
    """
    available: bool
    message: str