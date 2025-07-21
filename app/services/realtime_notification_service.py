import uuid
import logging
from typing import Optional, Dict, Any, List
from datetime import datetime

from sqlmodel import Session

from app.models.notification_model import NotificationType
from app.schemas.notification_schema import NotificationCreate, NotificationRead, WebSocketNotification
from app.services.notification_service import notification_crud
from app.websocket.connection_manager import connection_manager
from app.models.user_model import User

logger = logging.getLogger(__name__)


class RealtimeNotificationService:
    """Service for handling real-time notifications via WebSocket and database persistence"""
    
    def __init__(self):
        self.notification_crud = notification_crud
        self.connection_manager = connection_manager
    
    async def create_and_send_notification(
        self,
        db: Session,
        user_id: uuid.UUID,
        notification_type: NotificationType,
        title: str,
        message: str,
        related_user_id: Optional[uuid.UUID] = None,
        related_entity_id: Optional[uuid.UUID] = None,
        related_entity_type: Optional[str] = None,
        extra_data: Optional[Dict[str, Any]] = None,
        skip_if_offline: bool = False
    ) -> Optional[NotificationRead]:
        """
        Create a notification in the database and send it via WebSocket if user is online
        
        Args:
            db: Database session
            user_id: ID of user receiving notification
            notification_type: Type of notification
            title: Notification title
            message: Notification message
            related_user_id: ID of user who triggered the notification
            related_entity_id: ID of related entity (post, comment, etc.)
            related_entity_type: Type of related entity
            extra_data: Additional metadata
            skip_if_offline: If True, don't persist notification if user is offline
            
        Returns:
            NotificationRead object if created, None otherwise
        """
        try:
            # Check if user is online
            user_online = self.connection_manager.is_user_online(user_id)
            
            # Skip notification if user is offline and skip_if_offline is True
            if skip_if_offline and not user_online:
                logger.debug(f"Skipping notification for offline user {user_id}")
                return None
            
            # Check for duplicate notifications to prevent spam
            if self._should_skip_duplicate_notification(
                db, user_id, notification_type, related_user_id, related_entity_id
            ):
                logger.debug(f"Skipping duplicate notification for user {user_id}")
                return None
            
            # Create notification in database
            notification_create = NotificationCreate(
                user_id=user_id,
                type=notification_type,
                title=title,
                message=message,
                related_user_id=related_user_id,
                related_entity_id=related_entity_id,
                related_entity_type=related_entity_type,
                extra_data=extra_data
            )
            
            notification = self.notification_crud.create(db, notification_create)
            
            # Convert to read schema for WebSocket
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
            
            # Send via WebSocket if user is online
            if user_online:
                await self._send_notification_via_websocket(notification_read)
            else:
                logger.debug(f"User {user_id} is offline, notification saved for later")
            
            logger.info(f"Notification created and sent: {notification.id} for user {user_id}")
            return notification_read
            
        except Exception as e:
            logger.error(f"Failed to create and send notification: {e}")
            return None
    
    async def send_follow_request_notification(
        self,
        db: Session,
        follower: User,
        following: User
    ):
        """Send notification when someone follows or requests to follow a user"""
        if following.private_account:
            title = "New Follow Request"
            message = f"{follower.first_name} {follower.last_name} (@{follower.username}) wants to follow you"
            notification_type = NotificationType.FOLLOW_REQUEST
        else:
            title = "New Follower"
            message = f"{follower.first_name} {follower.last_name} (@{follower.username}) started following you"
            notification_type = NotificationType.FOLLOW_ACCEPTED
        
        await self.create_and_send_notification(
            db=db,
            user_id=following.id,
            notification_type=notification_type,
            title=title,
            message=message,
            related_user_id=follower.id,
            related_entity_type="follow",
            extra_data={
                "follower_username": follower.username,
                "follower_name": f"{follower.first_name} {follower.last_name}",
                "is_private_account": following.private_account
            }
        )
    
    async def send_follow_accepted_notification(
        self,
        db: Session,
        follower: User,
        following: User
    ):
        """Send notification when a follow request is accepted"""
        await self.create_and_send_notification(
            db=db,
            user_id=follower.id,
            notification_type=NotificationType.FOLLOW_ACCEPTED,
            title="Follow Request Accepted",
            message=f"{following.first_name} {following.last_name} (@{following.username}) accepted your follow request",
            related_user_id=following.id,
            related_entity_type="follow",
            extra_data={
                "accepted_by_username": following.username,
                "accepted_by_name": f"{following.first_name} {following.last_name}"
            }
        )
    
    async def send_post_liked_notification(
        self,
        db: Session,
        post_owner: User,
        liker: User,
        post_id: uuid.UUID,
        post_content_preview: str = ""
    ):
        """Send notification when someone likes a post"""
        # Don't notify if user likes their own post
        if post_owner.id == liker.id:
            return
        
        await self.create_and_send_notification(
            db=db,
            user_id=post_owner.id,
            notification_type=NotificationType.POST_LIKED,
            title="Post Liked",
            message=f"{liker.first_name} {liker.last_name} liked your post",
            related_user_id=liker.id,
            related_entity_id=post_id,
            related_entity_type="post",
            extra_data={
                "liker_username": liker.username,
                "liker_name": f"{liker.first_name} {liker.last_name}",
                "post_preview": post_content_preview[:100] if post_content_preview else ""
            }
        )
    
    async def send_post_commented_notification(
        self,
        db: Session,
        post_owner: User,
        commenter: User,
        post_id: uuid.UUID,
        comment_id: uuid.UUID,
        comment_content: str
    ):
        """Send notification when someone comments on a post"""
        # Don't notify if user comments on their own post
        if post_owner.id == commenter.id:
            return
        
        await self.create_and_send_notification(
            db=db,
            user_id=post_owner.id,
            notification_type=NotificationType.POST_COMMENTED,
            title="New Comment",
            message=f"{commenter.first_name} {commenter.last_name} commented on your post",
            related_user_id=commenter.id,
            related_entity_id=comment_id,
            related_entity_type="comment",
            extra_data={
                "commenter_username": commenter.username,
                "commenter_name": f"{commenter.first_name} {commenter.last_name}",
                "comment_preview": comment_content[:100] if comment_content else "",
                "post_id": str(post_id)
            }
        )
    
    async def send_comment_replied_notification(
        self,
        db: Session,
        parent_comment_owner: User,
        replier: User,
        parent_comment_id: uuid.UUID,
        reply_id: uuid.UUID,
        reply_content: str
    ):
        """Send notification when someone replies to a comment"""
        # Don't notify if user replies to their own comment
        if parent_comment_owner.id == replier.id:
            return
        
        await self.create_and_send_notification(
            db=db,
            user_id=parent_comment_owner.id,
            notification_type=NotificationType.COMMENT_REPLIED,
            title="Comment Reply",
            message=f"{replier.first_name} {replier.last_name} replied to your comment",
            related_user_id=replier.id,
            related_entity_id=reply_id,
            related_entity_type="comment",
            extra_data={
                "replier_username": replier.username,
                "replier_name": f"{replier.first_name} {replier.last_name}",
                "reply_preview": reply_content[:100] if reply_content else "",
                "parent_comment_id": str(parent_comment_id)
            }
        )
    
    async def send_comment_liked_notification(
        self,
        db: Session,
        comment_owner: User,
        liker: User,
        comment_id: uuid.UUID,
        comment_content: str
    ):
        """Send notification when someone likes a comment"""
        # Don't notify if user likes their own comment
        if comment_owner.id == liker.id:
            return
        
        await self.create_and_send_notification(
            db=db,
            user_id=comment_owner.id,
            notification_type=NotificationType.COMMENT_LIKED,
            title="Comment Liked",
            message=f"{liker.first_name} {liker.last_name} liked your comment",
            related_user_id=liker.id,
            related_entity_id=comment_id,
            related_entity_type="comment",
            extra_data={
                "liker_username": liker.username,
                "liker_name": f"{liker.first_name} {liker.last_name}",
                "comment_preview": comment_content[:100] if comment_content else ""
            }
        )
    
    async def send_bot_message_notification(
        self,
        db: Session,
        user: User,
        bot_name: str,
        message_preview: str,
        conversation_id: uuid.UUID
    ):
        """Send notification for new bot messages"""
        await self.create_and_send_notification(
            db=db,
            user_id=user.id,
            notification_type=NotificationType.BOT_MESSAGE,
            title=f"New message from {bot_name}",
            message=message_preview[:100],
            related_entity_id=conversation_id,
            related_entity_type="conversation",
            extra_data={
                "bot_name": bot_name,
                "message_preview": message_preview[:200],
                "conversation_id": str(conversation_id)
            },
            skip_if_offline=True  # Don't persist bot notifications for offline users
        )
    
    async def _send_notification_via_websocket(self, notification: NotificationRead):
        """Send notification to user via WebSocket"""
        try:
            websocket_message = WebSocketNotification(
                type="notification",
                data=notification
            ).model_dump(mode='json')
            
            await self.connection_manager.send_personal_message(
                websocket_message, 
                notification.user_id
            )
            
            logger.debug(f"Sent WebSocket notification {notification.id} to user {notification.user_id}")
            
        except Exception as e:
            logger.error(f"Failed to send WebSocket notification: {e}")
    
    def _should_skip_duplicate_notification(
        self,
        db: Session,
        user_id: uuid.UUID,
        notification_type: NotificationType,
        related_user_id: Optional[uuid.UUID],
        related_entity_id: Optional[uuid.UUID],
        hours_threshold: int = 1
    ) -> bool:
        """Check if we should skip creating a duplicate notification"""
        # For certain notification types, check for recent duplicates
        spam_prone_types = {
            NotificationType.POST_LIKED,
            NotificationType.COMMENT_LIKED
        }
        
        if notification_type in spam_prone_types:
            return self.notification_crud.exists_similar_notification(
                db=db,
                user_id=user_id,
                notification_type=notification_type,
                related_user_id=related_user_id,
                related_entity_id=related_entity_id,
                hours_threshold=hours_threshold
            )
        
        return False
    
    async def get_online_users_count(self) -> int:
        """Get count of currently online users"""
        return len(self.connection_manager.get_online_users())
    
    async def broadcast_system_notification(
        self,
        title: str,
        message: str,
        extra_data: Optional[Dict[str, Any]] = None
    ):
        """Broadcast a system notification to all connected users"""
        system_message = {
            "type": "system_notification",
            "data": {
                "title": title,
                "message": message,
                "extra_data": extra_data or {},
                "timestamp": datetime.utcnow().isoformat()
            }
        }
        
        await self.connection_manager.send_broadcast(system_message)
        logger.info(f"Broadcast system notification: {title}")


# Global instance
realtime_notification_service = RealtimeNotificationService() 