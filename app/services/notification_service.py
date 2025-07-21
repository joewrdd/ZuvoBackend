import uuid
from datetime import datetime, timedelta
from typing import Optional, List

from sqlmodel import Session, select, and_, func

from app.models.notification_model import Notification, NotificationType
from app.schemas.notification_schema import NotificationCreate, NotificationUpdate


class NotificationCRUD:
    def __init__(self):
        self.model = Notification

    def create(self, db: Session, obj_in: NotificationCreate) -> Notification:
        """Create a new notification"""
        notification_data = obj_in.model_dump()
        db_obj = self.model(**notification_data)
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def get(self, db: Session, notification_id: uuid.UUID) -> Optional[Notification]:
        """Get a notification by ID"""
        return db.get(self.model, notification_id)

    def get_user_notifications(
        self, 
        db: Session, 
        user_id: uuid.UUID, 
        skip: int = 0, 
        limit: int = 20,
        unread_only: bool = False
    ) -> List[Notification]:
        """Get notifications for a user with pagination"""
        query = select(self.model).where(self.model.user_id == user_id)
        
        if unread_only:
            query = query.where(self.model.read == False)
        
        query = query.order_by(self.model.created_at.desc()).offset(skip).limit(limit)
        
        results = db.exec(query)
        return results.all()

    def get_unread_count(self, db: Session, user_id: uuid.UUID) -> int:
        """Get count of unread notifications for a user"""
        result = db.exec(
            select(func.count(self.model.id)).where(
                and_(
                    self.model.user_id == user_id,
                    self.model.read == False
                )
            )
        )
        return result.first() or 0

    def mark_as_read(self, db: Session, notification_id: uuid.UUID, user_id: uuid.UUID) -> Optional[Notification]:
        """Mark a notification as read (only if it belongs to the user)"""
        notification = db.exec(
            select(self.model).where(
                and_(
                    self.model.id == notification_id,
                    self.model.user_id == user_id
                )
            )
        ).first()
        
        if not notification:
            return None
        
        notification.read = True
        notification.read_at = datetime.utcnow()
        notification.updated_at = datetime.utcnow()
        
        db.add(notification)
        db.commit()
        db.refresh(notification)
        return notification

    def mark_all_as_read(self, db: Session, user_id: uuid.UUID) -> int:
        """Mark all unread notifications as read for a user. Returns count of updated notifications."""
        notifications = db.exec(
            select(self.model).where(
                and_(
                    self.model.user_id == user_id,
                    self.model.read == False
                )
            )
        ).all()
        
        count = len(notifications)
        now = datetime.utcnow()
        
        for notification in notifications:
            notification.read = True
            notification.read_at = now
            notification.updated_at = now
            db.add(notification)
        
        db.commit()
        return count

    def delete(self, db: Session, notification_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Delete a notification (only if it belongs to the user)"""
        notification = db.exec(
            select(self.model).where(
                and_(
                    self.model.id == notification_id,
                    self.model.user_id == user_id
                )
            )
        ).first()
        
        if not notification:
            return False
        
        db.delete(notification)
        db.commit()
        return True

    def get_notifications_by_type(
        self, 
        db: Session, 
        user_id: uuid.UUID, 
        notification_type: NotificationType,
        skip: int = 0,
        limit: int = 20
    ) -> List[Notification]:
        """Get notifications of a specific type for a user"""
        query = select(self.model).where(
            and_(
                self.model.user_id == user_id,
                self.model.type == notification_type
            )
        ).order_by(self.model.created_at.desc()).offset(skip).limit(limit)
        
        results = db.exec(query)
        return results.all()

    def cleanup_old_notifications(self, db: Session, days_old: int = 30) -> int:
        """Delete notifications older than specified days. Returns count of deleted notifications."""
        cutoff_date = datetime.utcnow() - timedelta(days=days_old)
        
        old_notifications = db.exec(
            select(self.model).where(self.model.created_at < cutoff_date)
        ).all()
        
        count = len(old_notifications)
        
        for notification in old_notifications:
            db.delete(notification)
        
        db.commit()
        return count

    def exists_similar_notification(
        self, 
        db: Session, 
        user_id: uuid.UUID,
        notification_type: NotificationType,
        related_user_id: Optional[uuid.UUID] = None,
        related_entity_id: Optional[uuid.UUID] = None,
        hours_threshold: int = 1
    ) -> bool:
        """Check if a similar notification was created recently to avoid spam"""
        cutoff_time = datetime.utcnow() - timedelta(hours=hours_threshold)
        
        query = select(self.model).where(
            and_(
                self.model.user_id == user_id,
                self.model.type == notification_type,
                self.model.created_at > cutoff_time
            )
        )
        
        if related_user_id:
            query = query.where(self.model.related_user_id == related_user_id)
        
        if related_entity_id:
            query = query.where(self.model.related_entity_id == related_entity_id)
        
        result = db.exec(query).first()
        return result is not None


# Create a single instance to be used throughout the application
notification_crud = NotificationCRUD() 