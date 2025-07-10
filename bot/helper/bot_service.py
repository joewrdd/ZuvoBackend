import uuid
from typing import List, Optional, Dict, Any
from sqlmodel import Session, select, and_, or_, func
from sqlalchemy import text

from app.db.session import engine
from app.models.post_model import Post, PostVisibility
from app.models.user_model import User
from app.models.like_model import Like, LikeableType
from app.models.comment_model import Comment  
from app.models.follow_model import Follow  


class BotDatabaseService:
    """Database service for the bot to interact with backend data"""
    
    def __init__(self):
        pass
    
    def _get_db(self) -> Session:
        """Get database session"""
        return Session(engine)
    
    def search_posts_by_location(self, location_keywords: List[str], limit: int = 20) -> List[Dict[str, Any]]:
        """Search posts by location keywords"""
        with self._get_db() as db:
            # Create case-insensitive search for location
            location_conditions = []
            for keyword in location_keywords:
                location_conditions.append(Post.location.ilike(f"%{keyword}%"))
                location_conditions.append(Post.content.ilike(f"%{keyword}%"))
            
            query = select(Post, User).join(User, Post.user_id == User.id).where(
                and_(
                    Post.deleted_at.is_(None),
                    Post.visibility == PostVisibility.PUBLIC,
                    or_(*location_conditions)
                )
            ).order_by(Post.created_at.desc()).limit(limit)
            
            results = db.exec(query).all()
            
            posts_data = []
            for post, user in results:
                posts_data.append({
                    "post_id": str(post.id),
                    "user_id": str(post.user_id),
                    "username": user.username,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "content": post.content,
                    "location": post.location,
                    "media_urls": post.media_urls or [],
                    "post_type": post.post_type,
                    "created_at": post.created_at,
                    "like_count": self._get_post_like_count(db, post.id),
                    "profile_picture": user.profile_picture_url
                })
            
            return posts_data
    
    def search_posts_by_content(self, keywords: List[str], limit: int = 20) -> List[Dict[str, Any]]:
        """Search posts by content keywords"""
        with self._get_db() as db:
            # Create case-insensitive search for content
            content_conditions = []
            for keyword in keywords:
                content_conditions.append(Post.content.ilike(f"%{keyword}%"))
            
            query = select(Post, User).join(User, Post.user_id == User.id).where(
                and_(
                    Post.deleted_at.is_(None),
                    Post.visibility == PostVisibility.PUBLIC,
                    or_(*content_conditions)
                )
            ).order_by(Post.created_at.desc()).limit(limit)
            
            results = db.exec(query).all()
            
            posts_data = []
            for post, user in results:
                posts_data.append({
                    "post_id": str(post.id),
                    "user_id": str(post.user_id),
                    "username": user.username,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "content": post.content,
                    "location": post.location,
                    "media_urls": post.media_urls or [],
                    "post_type": post.post_type,
                    "created_at": post.created_at,
                    "like_count": self._get_post_like_count(db, post.id),
                    "profile_picture": user.profile_picture_url
                })
            
            return posts_data
    
    def get_popular_posts_by_keywords(self, keywords: List[str], limit: int = 10) -> List[Dict[str, Any]]:
        """Get popular posts (high likes) matching keywords"""
        with self._get_db() as db:
            # Search conditions
            search_conditions = []
            for keyword in keywords:
                search_conditions.append(Post.content.ilike(f"%{keyword}%"))
                search_conditions.append(Post.location.ilike(f"%{keyword}%"))
            
            # Query with like count - use a simpler approach
            query = select(Post, User).join(User, Post.user_id == User.id).where(
                and_(
                    Post.deleted_at.is_(None),
                    Post.visibility == PostVisibility.PUBLIC,
                    or_(*search_conditions)
                )
            ).order_by(Post.created_at.desc()).limit(limit)
            
            results = db.exec(query).all()
            
            posts_data = []
            for post, user in results:
                posts_data.append({
                    "post_id": str(post.id),
                    "user_id": str(post.user_id),
                    "username": user.username,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "content": post.content,
                    "location": post.location,
                    "media_urls": post.media_urls or [],
                    "post_type": post.post_type,
                    "created_at": post.created_at,
                    "like_count": self._get_post_like_count(db, post.id),
                    "profile_picture": user.profile_picture_url
                })
            
            return posts_data
    
    def get_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        """Get user information by username"""
        with self._get_db() as db:
            user = db.exec(select(User).where(User.username == username)).first()
            if not user:
                return None
            
            return {
                "user_id": str(user.id),
                "username": user.username,
                "first_name": user.first_name,
                "last_name": user.last_name,
                "bio": user.bio,
                "location": user.location,
                "profile_picture": user.profile_picture_url,
                "verified": user.verified
            }
    
    def get_recent_posts_with_media(self, limit: int = 15) -> List[Dict[str, Any]]:
        """Get recent posts that have media (images/videos)"""
        with self._get_db() as db:
            query = select(Post, User).join(User, Post.user_id == User.id).where(
                and_(
                    Post.deleted_at.is_(None),
                    Post.visibility == PostVisibility.PUBLIC,
                    Post.media_urls.is_not(None),
                    text("json_array_length(post.media_urls) > 0")
                )
            ).order_by(Post.created_at.desc()).limit(limit)
            
            results = db.exec(query).all()
            
            posts_data = []
            for post, user in results:
                posts_data.append({
                    "post_id": str(post.id),
                    "user_id": str(post.user_id),
                    "username": user.username,
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                    "content": post.content,
                    "location": post.location,
                    "media_urls": post.media_urls or [],
                    "post_type": post.post_type,
                    "created_at": post.created_at,
                    "like_count": self._get_post_like_count(db, post.id),
                    "profile_picture": user.profile_picture_url
                })
            
            return posts_data
    
    def _get_post_like_count(self, db: Session, post_id: uuid.UUID) -> int:
        """Get like count for a post"""
        result = db.exec(
            select(func.count(Like.id)).where(
                and_(
                    Like.likeable_id == post_id,
                    Like.likeable_type == LikeableType.POST
                )
            )
        ).first()
        return result or 0


# Global instance
bot_db_service = BotDatabaseService() 