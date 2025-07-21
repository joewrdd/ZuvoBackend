import uuid
import logging
from typing import Any, List

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException, status, Query
from sqlmodel import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user_model import User
from app.schemas.notification_schema import NotificationList, NotificationRead, NotificationUpdate
from app.services.notification_service import notification_crud
from app.services.realtime_notification_service import realtime_notification_service
from app.websocket.auth import authenticate_websocket_connection
from app.websocket.connection_manager import connection_manager

logger = logging.getLogger(__name__)

# Create router WebSocket endpoints
websocket_router = APIRouter(
    prefix="/ws",
    tags=["websocket", "notifications"]
)

# HTTP endpoints for notifications
notification_router = APIRouter(
    prefix="/notifications",
    tags=["notifications"]
)


@websocket_router.websocket("/notifications")
async def websocket_notifications_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for real-time notifications
    
    Connection URL: ws://localhost:8000/ws/notifications?token=your_jwt_token
    """
    user = None
    try:
        # Authenticate the WebSocket connection
        user = await authenticate_websocket_connection(websocket)
        
        if not user:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Authentication failed")
            return
        
        # Connect user to WebSocket manager
        await connection_manager.connect(websocket, user.id)
        
        logger.info(f"WebSocket connection established for user {user.id}")
        
        # Keep connection alive and handle incoming messages
        try:
            while True:
                # Wait for messages from client
                data = await websocket.receive_json()
                
                # Handle different message types
                await handle_websocket_message(websocket, user, data)
                
        except WebSocketDisconnect:
            logger.info(f"WebSocket disconnected for user {user.id}")
        
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected during setup for user {user.id if user else 'unknown'}")
    except Exception as e:
        logger.error(f"WebSocket error for user {user.id if user else 'unknown'}: {e}")
        try:
            await websocket.close(code=status.WS_1011_INTERNAL_ERROR, reason="Internal server error")
        except:
            pass
    finally:
        # Clean up connection
        if user:
            await connection_manager.disconnect(websocket)
            logger.info(f"WebSocket cleanup completed for user {user.id}")


async def handle_websocket_message(websocket: WebSocket, user: User, message: dict):
    """Handle incoming WebSocket messages from client"""
    try:
        message_type = message.get("type")
        
        if message_type == "ping":
            # Handle ping/pong for connection health
            await connection_manager.handle_ping_pong(websocket, message)
            
        elif message_type == "mark_notification_read":
            # Handle marking notifications as read
            notification_id = message.get("data", {}).get("notification_id")
            if notification_id:
                # Create a database session for this operation
                from app.db.session import engine
                with Session(bind=engine) as db:
                    notification_crud.mark_as_read(db, uuid.UUID(notification_id), user.id)
                    logger.debug(f"Marked notification {notification_id} as read for user {user.id}")
            
        elif message_type == "get_connection_stats":
            # Send connection statistics
            stats = connection_manager.get_connection_stats()
            await websocket.send_json({
                "type": "connection_stats",
                "data": stats
            })
            
        else:
            # Unknown message type
            await connection_manager.send_error(
                websocket, 
                "unknown_message_type", 
                f"Unknown message type: {message_type}"
            )
            
    except Exception as e:
        logger.error(f"Error handling WebSocket message: {e}")
        await connection_manager.send_error(websocket, "message_processing_error", str(e))


# HTTP Notification endpoints

@notification_router.get("/", response_model=NotificationList)
def get_notifications(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    unread_only: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get notifications for the current user with pagination"""
    notifications = notification_crud.get_user_notifications(
        db=db,
        user_id=current_user.id,
        skip=skip,
        limit=limit,
        unread_only=unread_only
    )
    
    # Convert to NotificationRead objects
    notification_reads = [
        NotificationRead(
            id=n.id,
            user_id=n.user_id,
            type=n.type,
            title=n.title,
            message=n.message,
            related_user_id=n.related_user_id,
            related_entity_id=n.related_entity_id,
            related_entity_type=n.related_entity_type,
            metadata=n.metadata,
            read=n.read,
            read_at=n.read_at,
            created_at=n.created_at,
            updated_at=n.updated_at
        )
        for n in notifications
    ]
    
    # Get total count for unread notifications
    total = notification_crud.get_unread_count(db=db, user_id=current_user.id) if unread_only else len(notifications)
    
    return NotificationList(
        notifications=notification_reads,
        total=total,
        skip=skip,
        limit=limit
    )


@notification_router.get("/unread-count", response_model=dict)
def get_unread_count(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get count of unread notifications for current user"""
    count = notification_crud.get_unread_count(db=db, user_id=current_user.id)
    return {"unread_count": count}


@notification_router.put("/{notification_id}/read", response_model=NotificationRead)
def mark_notification_as_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Mark a specific notification as read"""
    notification = notification_crud.mark_as_read(
        db=db, 
        notification_id=notification_id, 
        user_id=current_user.id
    )
    
    if not notification:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found"
        )
    
    return NotificationRead(
        id=notification.id,
        user_id=notification.user_id,
        type=notification.type,
        title=notification.title,
        message=notification.message,
        related_user_id=notification.related_user_id,
                    related_entity_id=notification.related_entity_id,
            related_entity_type=notification.related_entity_type,
            extra_data=notification.extra_data,
        read=notification.read,
        read_at=notification.read_at,
        created_at=notification.created_at,
        updated_at=notification.updated_at
    )


@notification_router.put("/mark-all-read", response_model=dict)
def mark_all_notifications_as_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Mark all notifications as read for current user"""
    count = notification_crud.mark_all_as_read(db=db, user_id=current_user.id)
    return {"marked_read_count": count}


@notification_router.delete("/{notification_id}")
def delete_notification(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Delete a specific notification"""
    success = notification_crud.delete(
        db=db, 
        notification_id=notification_id, 
        user_id=current_user.id
    )
    
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found"
        )
    
    return {"message": "Notification deleted successfully"}


@notification_router.get("/stats", response_model=dict)
def get_notification_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get notification statistics for current user"""
    unread_count = notification_crud.get_unread_count(db=db, user_id=current_user.id)
    
    # Get counts by notification type (last 30 days)
    from datetime import datetime, timedelta
    from sqlmodel import select, func, and_
    from app.models.notification_model import Notification
    
    thirty_days_ago = datetime.utcnow() - timedelta(days=30)
    
    type_counts = {}
    for notif_type in ["follow_request", "follow_accepted", "post_liked", "post_commented", "comment_replied", "comment_liked", "bot_message"]:
        count = db.exec(
            select(func.count(Notification.id)).where(
                and_(
                    Notification.user_id == current_user.id,
                    Notification.type == notif_type,
                    Notification.created_at > thirty_days_ago
                )
            )
        ).one() or 0
        type_counts[notif_type] = count
    
    return {
        "unread_count": unread_count,
        "type_counts_last_30_days": type_counts,
        "user_online": connection_manager.is_user_online(current_user.id),
        "connection_count": connection_manager.get_user_connection_count(current_user.id)
    }


# Admin/System endpoints (for system monitoring)

@websocket_router.get("/system/stats", response_model=dict)
def get_websocket_system_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get WebSocket system statistics (admin only - can be enhanced with role checking later)"""
    
    stats = connection_manager.get_connection_stats()
    online_count = len(connection_manager.get_online_users())
    
    return {
        **stats,
        "online_users_count": online_count,
        "requesting_user": str(current_user.id)
    } 