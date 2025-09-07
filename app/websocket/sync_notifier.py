import uuid
import logging
import threading
import asyncio
from typing import Optional
from concurrent.futures import ThreadPoolExecutor

from app.schemas.notification_schema import NotificationRead, WebSocketNotification
from app.websocket.connection_manager import connection_manager

logger = logging.getLogger(__name__)

# Global Thread Pool For Async Operations
_thread_pool = ThreadPoolExecutor(max_workers=2)


def _run_async_in_thread(coro):
    """Run An Async Coroutine In A Background Thread With Its Own Event Loop"""
    def run_in_thread():
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                return loop.run_until_complete(coro)
            finally:
                loop.close()
        except Exception as e:
            logger.error(f"Error in async thread: {e}")
            return None
    
    future = _thread_pool.submit(run_in_thread)
    # Don't Wait For The Result To Avoid Blocking
    return future


async def _send_websocket_message_async(message: dict, user_id: uuid.UUID):
    """Actually Send The WebSocket Message (Async)"""
    try:
        await connection_manager.send_personal_message(message, user_id)
        logger.info(f"========= Sent WebSocket Notification To User {user_id} ==========")
    except Exception as e:
        logger.error(f"========= Failed To Send WebSocket Message: {e} ==========")


def send_websocket_notification_sync(notification: NotificationRead):
    """
    Send A Notification Via WebSocket From A Synchronous Context
    """
    try:
        # Check If User Is Online
        if connection_manager.is_user_online(notification.user_id):
            logger.info(f"========= User {notification.user_id} Is Online, Sending WebSocket Notification: {notification.title} ==========")
            
            # Create WebSocket Message 
            websocket_message = WebSocketNotification(
                type="notification",
                data=notification
            ).model_dump(mode='json')
            
            # Send The Message In A Background Thread
            _run_async_in_thread(
                _send_websocket_message_async(websocket_message, notification.user_id)
            )
            
        else:
            logger.info(f"========= User {notification.user_id} Is Offline, Notification Saved To Database ==========")
            
    except Exception as e:
        logger.error(f"========= Failed To Send WebSocket Notification: {e} ==========")


def create_and_send_follow_notification(
    db,
    follower_id: uuid.UUID,
    following_id: uuid.UUID,
    follower_name: str,
    follower_username: str,
    is_private_account: bool
):
    """
    Create And Send A Follow Notification Synchronously
    """
    try:
        from app.services.notification_service import notification_crud
        from app.models.notification_model import NotificationType
        from app.schemas.notification_schema import NotificationCreate
        
        # Create Notification In Database
        if is_private_account:
            title = "New Follow Request"
            message = f"{follower_name} (@{follower_username}) wants to follow you"
            notification_type = NotificationType.FOLLOW_REQUEST
        else:
            title = "New Follower"
            message = f"{follower_name} (@{follower_username}) started following you"
            notification_type = NotificationType.FOLLOW_ACCEPTED
        
        notification_create = NotificationCreate(
            user_id=following_id,
            type=notification_type,
            title=title,
            message=message,
            related_user_id=follower_id,
            related_entity_type="follow",
            extra_data={
                "follower_username": follower_username,
                "follower_name": follower_name,
                "is_private_account": is_private_account
            }
        )
        
        notification = notification_crud.create(db, notification_create)
        logger.info(f"========= Created Follow Notification: {notification.id} ==========")
        
        # Convert To Read Schema
        notification_read = NotificationRead(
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
        
        # Try To Send Via WebSocket
        send_websocket_notification_sync(notification_read)
        
        return notification
        
    except Exception as e:
        logger.error(f"========= Failed To Create Follow Notification: {e} ==========")
        return None 