import uuid
import logging
from typing import Optional
from urllib.parse import parse_qs

from fastapi import WebSocket, WebSocketException, status
from jose import JWTError, jwt
from pydantic import ValidationError
from sqlmodel import Session

from app.core.config import settings
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user_model import User
from app.schemas.user_schema import TokenPayload

logger = logging.getLogger(__name__)


class WebSocketAuth:
    """WebSocket Authentication Handler"""
    
    @staticmethod
    def get_token_from_websocket(websocket: WebSocket) -> Optional[str]:
        """Extract JWT Token From WebSocket Connection
        
        Token Can Be Provided In:
        1. Query parameters: ?token=your_token_here
        2. Headers: Authorization: Bearer your_token_here (if supported by client)
        """
        # Try To Get Token From Query Parameters First
        query_params = parse_qs(str(websocket.url.query))
        
        if "token" in query_params:
            token = query_params["token"][0]
            if token:
                return token
        
        # Try To Get Token From Headers (Some WebSocket Clients Support This)
        if "authorization" in websocket.headers:
            auth_header = websocket.headers["authorization"]
            if auth_header.startswith("Bearer "):
                return auth_header[7:]  # Remove "Bearer " prefix
        
        return None
    
    @staticmethod
    def verify_token(token: str) -> Optional[TokenPayload]:
        """Verify And Decode JWT Token"""
        try:
            payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
            token_data = TokenPayload(**payload)
            return token_data
        except (JWTError, ValidationError) as e:
            logger.error(f"Token verification failed: {e}")
            return None
    
    @staticmethod
    def get_user_from_db(db: Session, user_id: uuid.UUID) -> Optional[User]:
        """Get User From Database By ID"""
        try:
            user = db.get(User, user_id)
            return user
        except Exception as e:
            logger.error(f"Failed to get user from database: {e}")
            return None


async def get_websocket_user(websocket: WebSocket) -> User:
    """
    WebSocket Dependency To Get Authenticated User
    Raises WebSocketException If Authentication Fails
    """
    # Extract Token From WebSocket Connection
    token = WebSocketAuth.get_token_from_websocket(websocket)
    
    if not token:
        logger.warning("No token provided in WebSocket connection")
        raise WebSocketException(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="Authentication token required"
        )
    
    # Verify Token
    token_data = WebSocketAuth.verify_token(token)
    
    if not token_data or not token_data.sub:
        logger.warning("Invalid token provided in WebSocket connection")
        raise WebSocketException(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="Invalid authentication token"
        )
    
    # Get User From Database
    # Note: We Need To Create A Database Session Here Since WebSocket Doesn't Use Regular Dependencies
    with Session(bind=engine) as db:
        user = WebSocketAuth.get_user_from_db(db, uuid.UUID(token_data.sub))
        
        if not user:
            logger.warning(f"User not found for token: {token_data.sub}")
            raise WebSocketException(
                code=status.WS_1008_POLICY_VIOLATION,
                reason="User not found"
            )
    
    logger.info(f"WebSocket authentication successful for user: {user.id}")
    return user


async def authenticate_websocket_connection(websocket: WebSocket) -> Optional[User]:
    """
    Authenticate WebSocket Connection Without Raising Exceptions
    Returns User If Authentication Successful, None Otherwise
    Used For Connections Where We Want To Handle Auth Failures Gracefully
    """
    try:
        return await get_websocket_user(websocket)
    except WebSocketException as e:
        logger.warning(f"WebSocket authentication failed: {e.reason}")
        return None
    except Exception as e:
        logger.error(f"Unexpected error during WebSocket authentication: {e}")
        return None


from app.db.session import engine 