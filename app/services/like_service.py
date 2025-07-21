import uuid
from typing import Optional, Tuple

from sqlmodel import Session, select, func, and_

from app.models.like_model import Like, LikeableType
from app.models.post_model import Post
from app.models.comment_model import Comment
from app.schemas.like_schema import LikeCreate

class LikeCRUD:
    def __init__(self):
        self.model = Like

    def toggle_like(
        self, 
        db: Session, 
        likeable_id: uuid.UUID, 
        likeable_type: LikeableType, 
        user_id: uuid.UUID
    ) -> Tuple[bool, int]:
        """
        Toggle like on a post or comment.
        Returns (is_liked, total_like_count)
        """
        # Check if the target exists
        if not self._target_exists(db, likeable_id, likeable_type):
            raise ValueError(f"{likeable_type.value.title()} not found")
        
        # Check if like already exists
        existing_like = self.get_user_like(db, likeable_id, likeable_type, user_id)
        
        if existing_like:
            # Unlike - remove the like
            db.delete(existing_like)
            db.commit()
            is_liked = False
        else:
            # Like - create new like
            like_data = LikeCreate(
                likeable_id=likeable_id,
                likeable_type=likeable_type
            )
            new_like = self.model(
                **like_data.model_dump(),
                user_id=user_id
            )
            db.add(new_like)
            db.commit()
            is_liked = True
            
            try:
                self._send_like_notification(db, likeable_id, likeable_type, user_id)
            except Exception as e:
                import logging
                logger = logging.getLogger(__name__)
                logger.error(f"Failed to send like notification: {e}")
        
        # Get updated like count
        like_count = self.get_like_count(db, likeable_id, likeable_type)
        
        return is_liked, like_count

    def get_user_like(
        self, 
        db: Session, 
        likeable_id: uuid.UUID, 
        likeable_type: LikeableType, 
        user_id: uuid.UUID
    ) -> Optional[Like]:
        """Get a specific user's like on a post or comment"""
        result = db.exec(
            select(self.model).where(
                and_(
                    self.model.likeable_id == likeable_id,
                    self.model.likeable_type == likeable_type,
                    self.model.user_id == user_id
                )
            )
        )
        return result.first()

    def get_like_count(
        self, 
        db: Session, 
        likeable_id: uuid.UUID, 
        likeable_type: LikeableType
    ) -> int:
        """Get total like count for a post or comment"""
        result = db.exec(
            select(func.count(self.model.id)).where(
                and_(
                    self.model.likeable_id == likeable_id,
                    self.model.likeable_type == likeable_type
                )
            )
        )
        return result.first() or 0

    def is_liked_by_user(
        self, 
        db: Session, 
        likeable_id: uuid.UUID, 
        likeable_type: LikeableType, 
        user_id: uuid.UUID
    ) -> bool:
        """Check if a user has liked a specific post or comment"""
        return self.get_user_like(db, likeable_id, likeable_type, user_id) is not None

    def get_user_likes(
        self, 
        db: Session, 
        user_id: uuid.UUID, 
        likeable_type: Optional[LikeableType] = None,
        skip: int = 0, 
        limit: int = 50
    ) -> list[Like]:
        """Get all likes by a user, optionally filtered by type"""
        query = select(self.model).where(self.model.user_id == user_id)
        
        if likeable_type:
            query = query.where(self.model.likeable_type == likeable_type)
        
        query = query.order_by(self.model.created_at.desc()).offset(skip).limit(limit)
        
        results = db.exec(query)
        return results.all()

    def get_post_likes(
        self, 
        db: Session, 
        post_id: uuid.UUID, 
        skip: int = 0, 
        limit: int = 50
    ) -> list[Like]:
        """Get all likes for a specific post"""
        query = select(self.model).where(
            and_(
                self.model.likeable_id == post_id,
                self.model.likeable_type == LikeableType.POST
            )
        ).order_by(self.model.created_at.desc()).offset(skip).limit(limit)
        
        results = db.exec(query)
        return results.all()

    def get_comment_likes(
        self, 
        db: Session, 
        comment_id: uuid.UUID, 
        skip: int = 0, 
        limit: int = 50
    ) -> list[Like]:
        """Get all likes for a specific comment"""
        query = select(self.model).where(
            and_(
                self.model.likeable_id == comment_id,
                self.model.likeable_type == LikeableType.COMMENT
            )
        ).order_by(self.model.created_at.desc()).offset(skip).limit(limit)
        
        results = db.exec(query)
        return results.all()

    def remove_all_user_likes(self, db: Session, user_id: uuid.UUID) -> int:
        """Remove all likes by a user (for account deletion)"""
        user_likes = db.exec(
            select(self.model).where(self.model.user_id == user_id)
        ).all()
        
        count = len(user_likes)
        for like in user_likes:
            db.delete(like)
        
        db.commit()
        return count

    def _target_exists(
        self, 
        db: Session, 
        likeable_id: uuid.UUID, 
        likeable_type: LikeableType
    ) -> bool:
        """Check if the target post or comment exists"""
        if likeable_type == LikeableType.POST:
            post = db.get(Post, likeable_id)
            return post is not None and post.deleted_at is None
        elif likeable_type == LikeableType.COMMENT:
            comment = db.get(Comment, likeable_id)
            return comment is not None and comment.deleted_at is None
        return False

    def get_engagement_stats(
        self, 
        db: Session, 
        likeable_id: uuid.UUID, 
        likeable_type: LikeableType,
        user_id: Optional[uuid.UUID] = None
    ) -> dict:
        """Get engagement statistics for a post or comment"""
        like_count = self.get_like_count(db, likeable_id, likeable_type)
        is_liked = False
        
        if user_id:
            is_liked = self.is_liked_by_user(db, likeable_id, likeable_type, user_id)
        
        return {
            "like_count": like_count,
            "is_liked_by_user": is_liked
        }

    def _send_like_notification(
        self, 
        db: Session, 
        likeable_id: uuid.UUID, 
        likeable_type: LikeableType, 
        liker_user_id: uuid.UUID
    ):
        """Send real-time notification for likes"""
        import asyncio
        from app.services.realtime_notification_service import realtime_notification_service
        from app.models.user_model import User

        # Get liker user
        liker = db.get(User, liker_user_id)
        if not liker:
            return
        
        if likeable_type == LikeableType.POST:
            # Post liked notification
            post = db.get(Post, likeable_id)
            if post and post.user_id != liker_user_id:  # Don't notify self-likes
                post_owner = db.get(User, post.user_id)
                if post_owner:
                    asyncio.create_task(
                        realtime_notification_service.send_post_liked_notification(
                            db=db,
                            post_owner=post_owner,
                            liker=liker,
                            post_id=post.id,
                            post_content_preview=post.content[:100] if post.content else ""
                        )
                    )
        
        elif likeable_type == LikeableType.COMMENT:
            # Comment liked notification
            comment = db.get(Comment, likeable_id)
            if comment and comment.user_id != liker_user_id:  # Don't notify self-likes
                comment_owner = db.get(User, comment.user_id)
                if comment_owner:
                    asyncio.create_task(
                        realtime_notification_service.send_comment_liked_notification(
                            db=db,
                            comment_owner=comment_owner,
                            liker=liker,
                            comment_id=comment.id,
                            comment_content=comment.content
                        )
                    )

# Create a single instance to be used throughout the application
like_crud = LikeCRUD() 