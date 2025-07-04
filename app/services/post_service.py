import uuid
from datetime import datetime
from typing import Optional, List

from sqlmodel import Session, select, func, and_

from app.models.post_model import Post, PostVisibility
from app.models.user_model import User
from app.models.like_model import Like, LikeableType
from app.models.comment_model import Comment
from app.schemas.post_schema import PostCreate, PostUpdate

class PostCRUD:
    def __init__(self):
        self.model = Post

    def create(self, db: Session, obj_in: PostCreate, user_id: uuid.UUID) -> Post:
        """Create a new post"""
        post_data = obj_in.model_dump()
        db_obj = self.model(
            **post_data,
            user_id=user_id
        )
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def get(self, db: Session, post_id: uuid.UUID, current_user_id: Optional[uuid.UUID] = None) -> Optional[Post]:
        """Get a single post by ID with access control"""
        post = db.get(self.model, post_id)
        if not post or post.deleted_at:
            return None
        
        # Check visibility permissions
        if not self._can_view_post(post, current_user_id):
            return None
            
        return post

    def get_multiple(
        self, 
        db: Session, 
        current_user_id: Optional[uuid.UUID] = None,
        user_id: Optional[uuid.UUID] = None,
        skip: int = 0, 
        limit: int = 20
    ) -> List[Post]:
        """Get multiple posts with pagination and filtering"""
        query = select(self.model).where(self.model.deleted_at.is_(None))
        
        # Filter by user if specified
        if user_id:
            query = query.where(self.model.user_id == user_id)
        
        # Apply visibility filters
        if current_user_id:
            # User can see their own posts, public posts, and friend posts (if friends system exists)
            visibility_filter = (
                (self.model.user_id == current_user_id) |  # Own posts
                (self.model.visibility == PostVisibility.PUBLIC)  # Public posts
                # TODO: Add friends_only logic when friendship system is implemented
            )
            query = query.where(visibility_filter)
        else:
            # Anonymous users can only see public posts
            query = query.where(self.model.visibility == PostVisibility.PUBLIC)
        
        query = query.order_by(self.model.created_at.desc()).offset(skip).limit(limit)
        
        results = db.exec(query)
        return results.all()

    def update(self, db: Session, db_obj: Post, obj_in: PostUpdate) -> Post:
        """Update a post"""
        update_data = obj_in.model_dump(exclude_unset=True)
        
        for field, value in update_data.items():
            setattr(db_obj, field, value)
        
        db_obj.updated_at = datetime.utcnow()
        
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, post_id: uuid.UUID) -> bool:
        """Soft delete a post"""
        db_obj = db.get(self.model, post_id)
        if not db_obj:
            return False
        
        db_obj.deleted_at = datetime.utcnow()
        db.add(db_obj)
        db.commit()
        return True

    def get_like_count(self, db: Session, post_id: uuid.UUID) -> int:
        """Get the number of likes for a post"""
        result = db.exec(
            select(func.count(Like.id)).where(
                and_(
                    Like.likeable_id == post_id,
                    Like.likeable_type == LikeableType.POST
                )
            )
        )
        return result.first() or 0

    def get_comment_count(self, db: Session, post_id: uuid.UUID) -> int:
        """Get the number of comments for a post"""
        result = db.exec(
            select(func.count(Comment.id)).where(
                and_(
                    Comment.post_id == post_id,
                    Comment.deleted_at.is_(None)
                )
            )
        )
        return result.first() or 0

    def is_liked_by_user(self, db: Session, post_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Check if a post is liked by a specific user"""
        result = db.exec(
            select(Like).where(
                and_(
                    Like.likeable_id == post_id,
                    Like.likeable_type == LikeableType.POST,
                    Like.user_id == user_id
                )
            )
        )
        return result.first() is not None

    def _can_view_post(self, post: Post, user_id: Optional[uuid.UUID]) -> bool:
        """Check if a user can view a specific post"""
        if post.visibility == PostVisibility.PUBLIC:
            return True
        if post.visibility == PostVisibility.PRIVATE and post.user_id == user_id:
            return True
        if post.visibility == PostVisibility.FRIENDS_ONLY:
            # TODO: Implement friends check when friendship system exists
            return post.user_id == user_id
        return False

    def get_user_posts(
        self, 
        db: Session, 
        user_id: uuid.UUID, 
        current_user_id: Optional[uuid.UUID] = None,
        skip: int = 0, 
        limit: int = 20
    ) -> List[Post]:
        """Get posts by a specific user"""
        return self.get_multiple(db, current_user_id, user_id, skip, limit)

# Create a single instance to be used throughout the application
post_crud = PostCRUD() 