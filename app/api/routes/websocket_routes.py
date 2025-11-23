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
from app.services.redis_notification_broker import redis_notification_broker
from app.services.rate_limiter import rate_limiter
from app.websocket.auth import authenticate_websocket_connection
from app.websocket.connection_manager import connection_manager

logger = logging.getLogger(__name__)

# --- Create Router WebSocket Endpoints ---
websocket_router = APIRouter(
    prefix="/ws",
    tags=["websocket", "notifications"]
)

# --- HTTP Endpoints For Notifications ---
notification_router = APIRouter(
    prefix="/notifications",
    tags=["notifications"]
)

# --- WebSocket Endpoint For Real-Time Notifications ---
@websocket_router.websocket("/notifications")
async def websocket_notifications_endpoint(websocket: WebSocket):
    """
    WebSocket Endpoint For Real-Time Notifications 
    """
    user = None
    try:
        # --- Authenticate The WebSocket Connection ---
        user = await authenticate_websocket_connection(websocket)
        
        if not user:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Authentication failed")
            return
        
        # --- Connect User To WebSocket Manager ---
        await connection_manager.connect(websocket, user.id)
        
        logger.info(f"WebSocket connection established for user {user.id}")
        
        # --- Keep Connection Alive And Handle Incoming Messages ---
        try:
            while True:
                # --- Wait For Messages From Client ---
                data = await websocket.receive_json()
                
                # --- Handle Different Message Types ---
                await handle_websocket_message(websocket, user, data)
                
        except WebSocketDisconnect:
            logger.info(f"WebSocket Disconnected For User {user.id}") 
        
    except WebSocketDisconnect:
        logger.info(f"WebSocket Disconnected During Setup For User {user.id if user else 'unknown'}")
    except Exception as e:
        logger.error(f"WebSocket Error For User {user.id if user else 'unknown'}: {e}")
        try:
            await websocket.close(code=status.WS_1011_INTERNAL_ERROR, reason="Internal server error")
        except:
            pass
    finally:
        # --- Clean Up Connection ---
        if user:
            await connection_manager.disconnect(websocket)
            logger.info(f"WebSocket Cleanup Completed For User {user.id}")


async def handle_websocket_message(websocket: WebSocket, user: User, message: dict):
    """Handle Incoming WebSocket Messages From Client"""
    try:
        message_type = message.get("type")
        
        if message_type in ["ping", "heartbeat_response"]:
            # --- Handle Ping/Pong And Heartbeat For Connection Health ---
            await connection_manager.handle_ping_pong(websocket, message)
            
        elif message_type == "mark_notification_read":
            # --- Handle Marking Notifications As Read ---
            notification_id = message.get("data", {}).get("notification_id")
            if notification_id:
                # --- Create A Database Session For This Operation ---
                from app.db.session import engine
                with Session(bind=engine) as db:
                    notification_crud.mark_as_read(db, uuid.UUID(notification_id), user.id)
                    logger.debug(f"Marked Notification {notification_id} As Read For User {user.id}")
            
        elif message_type == "get_connection_stats":
            # --- Send Connection Statistics ---
            stats = connection_manager.get_connection_stats()
            await websocket.send_json({
                "type": "connection_stats",
                "data": stats
            })
            
        else:
            # --- Unknown Message Type ---
            await connection_manager.send_error(
                websocket, 
                "unknown_message_type", 
                f"Unknown message type: {message_type}"
            )
            
    except Exception as e:
        logger.error(f"Error Handling WebSocket Message: {e}")
        await connection_manager.send_error(websocket, "message_processing_error", str(e))


# --- HTTP Notification Endpoints ---

@notification_router.get("/", response_model=NotificationList)
def get_notifications(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    unread_only: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get Notifications For The Current User With Pagination"""
    notifications = notification_crud.get_user_notifications(
        db=db,
        user_id=current_user.id,
        skip=skip,
        limit=limit,
        unread_only=unread_only
    )
    
    # --- Convert To NotificationRead Objects ---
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
            extra_data=n.extra_data,
            read=n.read,
            read_at=n.read_at,
            created_at=n.created_at,
            updated_at=n.updated_at
        )
        for n in notifications
    ]
    
    # --- Get Total Count For Unread Notifications ---
    total = notification_crud.get_unread_count(db=db, user_id=current_user.id) if unread_only else len(notifications)
    
    return NotificationList(
        notifications=notification_reads,
        total=total,
        skip=skip,
        limit=limit
    )

# --- Get Count Of Unread Notifications For The Current User ---
@notification_router.get("/unread-count", response_model=dict)
def get_unread_count(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get Count Of Unread Notifications For The Current User"""
    count = notification_crud.get_unread_count(db=db, user_id=current_user.id)
    return {"unread_count": count}


# --- Mark A Specific Notification As Read ---
@notification_router.put("/{notification_id}/read", response_model=NotificationRead)
def mark_notification_as_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Mark A Specific Notification As Read"""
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


# --- Mark All Notifications As Read For The Current User ---
@notification_router.put("/mark-all-read", response_model=dict)
def mark_all_notifications_as_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Mark All Notifications As Read For The Current User"""
    count = notification_crud.mark_all_as_read(db=db, user_id=current_user.id)
    return {"marked_read_count": count}


# --- Delete A Specific Notification ---
@notification_router.delete("/{notification_id}")
def delete_notification(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Delete A Specific Notification"""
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


# --- Get Notification Stats For The Current User ---
@notification_router.get("/stats", response_model=dict)
def get_notification_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get Notification Stats For The Current User"""
    unread_count = notification_crud.get_unread_count(db=db, user_id=current_user.id)
    
    # --- Get Counts By Notification Type (Last 30 Days) ---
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


# --- Admin/System Endpoints (For System Monitoring) ---

@websocket_router.get("/system/stats", response_model=dict)
def get_websocket_system_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Get WebSocket System Statistics With Redis Pub/Sub Info"""
    
    stats = connection_manager.get_connection_stats()
    online_count = len(connection_manager.get_online_users())
    
    # --- Add Redis Pub/Sub Stats ---
    redis_stats = {
        "redis_connected": redis_notification_broker.is_connected,
        "redis_subscribed": redis_notification_broker.is_subscribed,
        "server_id": redis_notification_broker.server_id,
        "multi_server_mode": connection_manager.redis_enabled
    }
    
    return {
        **stats,
        "online_users_count": online_count,
        "redis_pubsub": redis_stats,
        "requesting_user": str(current_user.id)
    }

# --- Broadcast A System Message To All Connected Users Across All Servers ---
@websocket_router.post("/system/broadcast", response_model=dict)
async def broadcast_system_message(
    message_data: dict,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> Any:
    """Broadcast A System Message To All Connected Users Across All Servers"""
    
    title = message_data.get("title", "System Message")
    message = message_data.get("message", "")
    extra_data = message_data.get("extra_data", {})
    
    await realtime_notification_service.broadcast_system_notification(
        title=title,
        message=message,
        extra_data=extra_data
    )
    
    return {
        "success": True,
        "message": "System message broadcast to all servers",
        "title": title
    }

# --- Check Redis Pub/Sub Health Status ---
@websocket_router.get("/system/redis-health", response_model=dict)
async def check_redis_health(
    current_user: User = Depends(get_current_user)
) -> Any:
    """Check Redis Pub/Sub Health Status"""
    
    health_status = await redis_notification_broker.health_check()
    
    return {
        "redis_healthy": health_status,
        "redis_connected": redis_notification_broker.is_connected,
        "redis_subscribed": redis_notification_broker.is_subscribed,
        "server_id": redis_notification_broker.server_id,
        "multi_server_enabled": connection_manager.redis_enabled
    }

# --- Get Rate Limiting Information For The Current User ---
@websocket_router.get("/system/rate-limits", response_model=dict)
async def get_rate_limit_info(
    current_user: User = Depends(get_current_user)
) -> Any:
    """Get Rate Limiting Information For The Current User"""
    
    info = await rate_limiter.get_rate_limit_info(current_user.id)
    
    return {
        **info,
        "rate_limiting_enabled": connection_manager.rate_limiting_enabled,
        "requesting_user": str(current_user.id)
    }

# --- Reset Rate Limits For A User (Admin Function) ---
@websocket_router.post("/system/reset-rate-limits", response_model=dict)
async def reset_user_rate_limits(
    target_user_id: uuid.UUID,
    current_user: User = Depends(get_current_user)
) -> Any:
    """Reset Rate Limits For A User (Admin Function)"""
    
    # TODO: Add admin role check here 
    success = await rate_limiter.reset_user_limits(target_user_id)
    
    return {
        "success": success,
        "message": f"Rate Limits Reset For User {target_user_id}" if success else "Failed To Reset Rate Limits",
        "reset_by": str(current_user.id)
    } 