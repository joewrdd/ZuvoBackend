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

    # --- Toggle Like ---
    def toggle_like(
        self, 
        db: Session, 
        likeable_id: uuid.UUID, 
        likeable_type: LikeableType, 
        user_id: uuid.UUID
    ) -> Tuple[bool, int]:
        """
        Toggle Like On A Post Or Comment.
        Returns (is_liked, total_like_count)
        """
        # --- Check If The Target Exists ---
        if not self._target_exists(db, likeable_id, likeable_type):
            raise ValueError(f"{likeable_type.value.title()} not found")
        
        # --- Check If Like Already Exists ---
        existing_like = self.get_user_like(db, likeable_id, likeable_type, user_id)
        
        if existing_like:
            # --- Unlike - Remove The Like ---
            db.delete(existing_like)
            db.commit()
            is_liked = False
        else:
            # --- Like - Create New Like ---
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
        
        # --- Get Updated Like Count ---
        like_count = self.get_like_count(db, likeable_id, likeable_type)
        
        return is_liked, like_count

    # --- Get User Like ---
    def get_user_like(
        self, 
        db: Session, 
        likeable_id: uuid.UUID, 
        likeable_type: LikeableType, 
        user_id: uuid.UUID
    ) -> Optional[Like]:
        """Get A Specific User's Like On A Post Or Comment"""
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

    # --- Get Like Count ---
    def get_like_count(
        self, 
        db: Session, 
        likeable_id: uuid.UUID, 
        likeable_type: LikeableType
    ) -> int:
        """Get Total Like Count For A Post Or Comment"""
        result = db.exec(
            select(func.count(self.model.id)).where(
                and_(
                    self.model.likeable_id == likeable_id,
                    self.model.likeable_type == likeable_type
                )
            )
        )
        return result.first() or 0

    # --- Is Liked By User ---
    def is_liked_by_user(
        self, 
        db: Session, 
        likeable_id: uuid.UUID, 
        likeable_type: LikeableType, 
        user_id: uuid.UUID
    ) -> bool:
        """Check If A User Has Liked A Specific Post Or Comment"""
        return self.get_user_like(db, likeable_id, likeable_type, user_id) is not None

    # --- Get User Likes ---
    def get_user_likes(
        self, 
        db: Session, 
        user_id: uuid.UUID, 
        likeable_type: Optional[LikeableType] = None,
        skip: int = 0, 
        limit: int = 50
    ) -> list[Like]:
        """Get All Likes By A User, Optionally Filtered By Type"""
        query = select(self.model).where(self.model.user_id == user_id)
        
        if likeable_type:
            query = query.where(self.model.likeable_type == likeable_type)
        
        query = query.order_by(self.model.created_at.desc()).offset(skip).limit(limit)
        
        results = db.exec(query)
        return results.all()

    # --- Get Post Likes ---
    def get_post_likes(
        self, 
        db: Session, 
        post_id: uuid.UUID, 
        skip: int = 0, 
        limit: int = 50
    ) -> list[Like]:
        """Get All Likes For A Specific Post"""
        query = select(self.model).where(
            and_(
                self.model.likeable_id == post_id,
                self.model.likeable_type == LikeableType.POST
            )
        ).order_by(self.model.created_at.desc()).offset(skip).limit(limit)
        
        results = db.exec(query)
        return results.all()

    # --- Get Comment Likes ---
    def get_comment_likes(
        self, 
        db: Session, 
        comment_id: uuid.UUID, 
        skip: int = 0, 
        limit: int = 50
    ) -> list[Like]:
        """Get All Likes For A Specific Comment"""
        query = select(self.model).where(
            and_(
                self.model.likeable_id == comment_id,
                self.model.likeable_type == LikeableType.COMMENT
            )
        ).order_by(self.model.created_at.desc()).offset(skip).limit(limit)
        
        results = db.exec(query)
        return results.all()

    # --- Remove All User Likes ---
    def remove_all_user_likes(self, db: Session, user_id: uuid.UUID) -> int:
        """Remove All Likes By A User (For Account Deletion)"""
        user_likes = db.exec(
            select(self.model).where(self.model.user_id == user_id)
        ).all()
        
        count = len(user_likes)
        for like in user_likes:
            db.delete(like)
        
        db.commit()
        return count

    # --- Target Exists ---
    def _target_exists(
        self, 
        db: Session, 
        likeable_id: uuid.UUID, 
        likeable_type: LikeableType
    ) -> bool:
        """Check If The Target Post Or Comment Exists"""
        if likeable_type == LikeableType.POST:
            post = db.get(Post, likeable_id)
            return post is not None and post.deleted_at is None
        elif likeable_type == LikeableType.COMMENT:
            comment = db.get(Comment, likeable_id)
            return comment is not None and comment.deleted_at is None
        return False

    # --- Get Engagement Stats ---
    def get_engagement_stats(
        self, 
        db: Session, 
        likeable_id: uuid.UUID, 
        likeable_type: LikeableType,
        user_id: Optional[uuid.UUID] = None
    ) -> dict:
        """Get Engagement Statistics For A Post Or Comment"""
        like_count = self.get_like_count(db, likeable_id, likeable_type)
        is_liked = False
        
        if user_id:
            is_liked = self.is_liked_by_user(db, likeable_id, likeable_type, user_id)
        
        return {
            "like_count": like_count,
            "is_liked_by_user": is_liked
        }

    # --- Send Like Notification ---
    def _send_like_notification(
        self, 
        db: Session, 
        likeable_id: uuid.UUID, 
        likeable_type: LikeableType, 
        liker_user_id: uuid.UUID
    ):
        """Send Real-Time Notification For Likes"""
        import asyncio
        from app.services.realtime_notification_service import realtime_notification_service
        from app.models.user_model import User

        # --- Get Liker User ---
        liker = db.get(User, liker_user_id)
        if not liker:
            return
        
        if likeable_type == LikeableType.POST:
            # --- Post Liked Notification ---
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
                            post_content_preview=post.content[:100] if post.content else "",
                            post_media_urls=post.media_urls
                        )
                    )
        
        elif likeable_type == LikeableType.COMMENT:
            # --- Comment Liked Notification ---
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

like_crud = LikeCRUD() 