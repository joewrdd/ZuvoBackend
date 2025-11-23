import uuid
from datetime import datetime
from typing import Optional, List

from sqlmodel import Session, select, func, and_

from app.models.comment_model import Comment
from app.models.post_model import Post
from app.models.like_model import Like, LikeableType
from app.schemas.comment_schema import CommentCreate, CommentUpdate

class CommentCRUD:
    def __init__(self):
        self.model = Comment

    # --- Create Comment ---
    def create(self, db: Session, obj_in: CommentCreate, user_id: uuid.UUID) -> Comment:
        """Create A New Comment"""
        # --- Verify The Post Exists ---
        post = db.get(Post, obj_in.post_id)
        if not post or post.deleted_at:
            raise ValueError("Post not found or deleted")
        
        # --- If It's A Reply, Verify The Parent Comment Exists ---
        if obj_in.parent_comment_id:
            parent_comment = db.get(Comment, obj_in.parent_comment_id)
            if not parent_comment or parent_comment.deleted_at:
                raise ValueError("Parent comment not found or deleted")
            if parent_comment.post_id != obj_in.post_id:
                raise ValueError("Parent comment must be on the same post")
        
        comment_data = obj_in.model_dump()
        db_obj = self.model(
            **comment_data,
            user_id=user_id
        )
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        
        try:
            self._send_comment_notification(db, db_obj, user_id)
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to send comment notification: {e}")
        
        return db_obj

    # --- Get Comment By ID ---
    def get(self, db: Session, comment_id: uuid.UUID) -> Optional[Comment]:
        """Get A Single Comment By ID"""
        comment = db.get(self.model, comment_id)
        if not comment or comment.deleted_at:
            return None
        return comment

    # --- Get Comments By Post ID ---
    def get_by_post(
        self, 
        db: Session, 
        post_id: uuid.UUID, 
        skip: int = 0, 
        limit: int = 50,
        include_replies: bool = True
    ) -> List[Comment]:
        """Get Comments For A Specific Post"""
        query = select(self.model).where(
            and_(
                self.model.post_id == post_id,
                self.model.deleted_at.is_(None)
            )
        )
        
        if not include_replies:
            # --- Only Get Top-Level Comments (No Parent) ---
            query = query.where(self.model.parent_comment_id.is_(None))
        
        query = query.order_by(self.model.created_at.asc()).offset(skip).limit(limit)
        
        results = db.exec(query)
        return results.all()

    # --- Get Replies To A Specific Comment ---
    def get_replies(
        self, 
        db: Session, 
        parent_comment_id: uuid.UUID, 
        skip: int = 0, 
        limit: int = 20
    ) -> List[Comment]:
        """Get Replies To A Specific Comment"""
        query = select(self.model).where(
            and_(
                self.model.parent_comment_id == parent_comment_id,
                self.model.deleted_at.is_(None)
            )
        ).order_by(self.model.created_at.asc()).offset(skip).limit(limit)
        
        results = db.exec(query)
        return results.all()

    # --- Update Comment ---
    def update(self, db: Session, db_obj: Comment, obj_in: CommentUpdate) -> Comment:
        """Update A Comment"""
        update_data = obj_in.model_dump(exclude_unset=True)
        
        for field, value in update_data.items():
            setattr(db_obj, field, value)
        
        db_obj.updated_at = datetime.utcnow()
        
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    # --- Remove Comment ---
    def remove(self, db: Session, comment_id: uuid.UUID) -> bool:
        """Soft Delete A Comment"""
        db_obj = db.get(self.model, comment_id)
        if not db_obj:
            return False
        
        db_obj.deleted_at = datetime.utcnow()
        db.add(db_obj)
        db.commit()
        return True

    # --- Get Like Count ---
    def get_like_count(self, db: Session, comment_id: uuid.UUID) -> int:
        """Get The Number Of Likes For A Comment"""
        result = db.exec(
            select(func.count(Like.id)).where(
                and_(
                    Like.likeable_id == comment_id,
                    Like.likeable_type == LikeableType.COMMENT
                )
            )
        )
        return result.first() or 0

    # --- Is Liked By User ---
    def is_liked_by_user(self, db: Session, comment_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Check If A Comment Is Liked By A Specific User"""
        result = db.exec(
            select(Like).where(
                and_(
                    Like.likeable_id == comment_id,
                    Like.likeable_type == LikeableType.COMMENT,
                    Like.user_id == user_id
                )
            )
        )
        return result.first() is not None

    # --- Get Comment Tree ---
    def get_comment_tree(self, db: Session, post_id: uuid.UUID) -> List[Comment]:
        """Get All Comments For A Post In A Tree Structure"""
        # Get all comments for the post
        all_comments = self.get_by_post(db, post_id, limit=1000)
        
        # --- Build The Tree Structure ---
        comment_dict = {comment.id: comment for comment in all_comments}
        tree = []
        
        for comment in all_comments:
            if comment.parent_comment_id is None:
                # --- Top-Level Comment ---
                tree.append(comment)
            else:
                # --- Reply - Add To Parent's Replies ---
                parent = comment_dict.get(comment.parent_comment_id)
                if parent:
                    if not hasattr(parent, 'replies'):
                        parent.replies = []
                    parent.replies.append(comment)
        
        return tree

    # --- Can Edit Comment ---
    def can_edit_comment(self, comment: Comment, user_id: uuid.UUID) -> bool:
        """Check If A User Can Edit A Comment"""
        return comment.user_id == user_id

    # --- Can Delete Comment ---
    def can_delete_comment(self, comment: Comment, user_id: uuid.UUID) -> bool:
        """Check If A User Can Delete A Comment"""
        # --- User Can Delete Their Own Comments ---
        # TODO: Add Admin/Moderator Permissions Here
        return comment.user_id == user_id

    # --- Send Comment Notification ---
    def _send_comment_notification(self, db: Session, comment: Comment, commenter_user_id: uuid.UUID):
        """Send Real-Time Notification For New Comments"""
        import asyncio
        from app.services.realtime_notification_service import realtime_notification_service
        from app.models.user_model import User

        # --- Get Commenter User ---
        commenter = db.get(User, commenter_user_id)
        if not commenter:
            return

        if comment.parent_comment_id:
            # --- This Is A Reply To Another Comment ---
            parent_comment = db.get(Comment, comment.parent_comment_id)
            if parent_comment and parent_comment.user_id != commenter_user_id:  # --- Don't Notify Self-Replies ---
                parent_comment_owner = db.get(User, parent_comment.user_id)
                if parent_comment_owner:
                    asyncio.create_task(
                        realtime_notification_service.send_comment_replied_notification(
                            db=db,
                            parent_comment_owner=parent_comment_owner,
                            replier=commenter,
                            parent_comment_id=parent_comment.id,
                            reply_id=comment.id,
                            reply_content=comment.content
                        )
                    )
        else:
            # --- This Is A Top-Level Comment On A Post ---
            post = db.get(Post, comment.post_id)
            if post and post.user_id != commenter_user_id:  # --- Don't Notify Self-Comments ---
                post_owner = db.get(User, post.user_id)
                if post_owner:
                    asyncio.create_task(
                        realtime_notification_service.send_post_commented_notification(
                            db=db,
                            post_owner=post_owner,
                            commenter=commenter,
                            post_id=post.id,
                            comment_id=comment.id,
                            comment_content=comment.content,
                            post_media_urls=post.media_urls
                        )
                    )

comment_crud = CommentCRUD() 