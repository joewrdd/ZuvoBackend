import uuid
from datetime import datetime
from typing import Optional, List

from sqlmodel import Session, select, func, and_

from app.models.post_model import Post, PostVisibility
from app.models.user_model import User
from app.models.like_model import Like, LikeableType
from app.models.comment_model import Comment
from app.models.follow_model import Follow, FollowStatus
from app.schemas.post_schema import PostCreate, PostUpdate

class PostCRUD:
    def __init__(self):
        self.model = Post

    # --- Create Post ---
    def create(self, db: Session, obj_in: PostCreate, user_id: uuid.UUID) -> Post:
        """Create A New Post"""
        post_data = obj_in.model_dump()
        db_obj = self.model(
            **post_data,
            user_id=user_id
        )
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    # --- Get Post ---
    def get(self, db: Session, post_id: uuid.UUID, current_user_id: Optional[uuid.UUID] = None) -> Optional[Post]:
        """Get A Single Post By ID With Access Control"""
        post = db.get(self.model, post_id)
        if not post or post.deleted_at:
            return None
        
        # --- Check Visibility Permissions ---
        if not self.can_view_post(db, post, current_user_id):
            return None
            
        return post

    # --- Get Multiple Posts ---
    def get_multiple(
        self, 
        db: Session, 
        current_user_id: Optional[uuid.UUID] = None,
        user_id: Optional[uuid.UUID] = None,
        skip: int = 0, 
        limit: int = 20
    ) -> List[Post]:
        """Get Multiple Posts With Pagination And Filtering"""
        query = select(self.model).where(self.model.deleted_at.is_(None))
        
        # --- Filter By User If Specified (For Viewing Someone's Profile) ---
        if user_id:
            query = query.where(self.model.user_id == user_id)
        
        # --- Visibility Filters ---
        if current_user_id:
            if user_id:
                # --- Viewing A Specific User's Profile - Apply Profile Visibility Rules ---
                query = query.where(
                    self._get_profile_visibility_filter(db, current_user_id, user_id)
                )
            else:
                # --- Home Feed - ONLY Show Posts From Followed Users + Own Posts ---
                query = query.where(
                    self._get_feed_visibility_filter(db, current_user_id)
                )
        else:
            # --- Anonymous Users Can Only See Public Posts When Visiting Profiles ---
            query = query.where(self.model.visibility == PostVisibility.PUBLIC)
        
        query = query.order_by(self.model.created_at.desc()).offset(skip).limit(limit)
        
        results = db.exec(query)
        return results.all()
    
    # --- Get Feed Visibility Filter ---
    def _get_feed_visibility_filter(self, db: Session, current_user_id: uuid.UUID):
        """Get Feed Visibility Filter - ONLY Followed Users + Own Posts"""
        # --- Get List Of Users That Current User Follows ---
        followed_users_query = select(Follow.following_id).where(
            and_(
                Follow.follower_id == current_user_id,
                Follow.status == FollowStatus.ACCEPTED
            )
        )
        followed_users = db.exec(followed_users_query).all()
        
        # --- Create Filter: Own Posts OR Posts From Followed Users ---
        if followed_users:
            feed_filter = (
                (self.model.user_id == current_user_id) |  
                (self.model.user_id.in_(followed_users))   
            )
        else:
            # --- No Followed Users - Only Show Own Posts ---
            feed_filter = (self.model.user_id == current_user_id)
        
        return feed_filter
    
    # --- Get Profile Visibility Filter ---
    def _get_profile_visibility_filter(self, db: Session, current_user_id: uuid.UUID, profile_user_id: uuid.UUID):
        """Get Profile Visibility Filter - For Viewing Someone's Profile"""
        # --- Always Show If Viewing Own Profile ---
        if current_user_id == profile_user_id:
            return True
        
        # --- Check If Profile User Is Private ---
        profile_user = db.get(User, profile_user_id)
        if not profile_user:
            return False
        
        if profile_user.private_account:
            # --- Private Account - Only Show If Following ---
            follow_relationship = db.exec(
                select(Follow).where(
                    and_(
                        Follow.follower_id == current_user_id,
                        Follow.following_id == profile_user_id,
                        Follow.status == FollowStatus.ACCEPTED
                    )
                )
            ).first()
            
            if follow_relationship:
                # --- Following - Show All Their Posts (Public, Friends_Only, Private) ---
                return True
            else:
                # --- Not Following Private Account - Show Nothing ---
                return False
        else:
            # --- Public Account - Show Public Posts And Friends_Only If Following ---
            follow_relationship = db.exec(
                select(Follow).where(
                    and_(
                        Follow.follower_id == current_user_id,
                        Follow.following_id == profile_user_id,
                        Follow.status == FollowStatus.ACCEPTED
                    )
                )
            ).first()
            
            if follow_relationship:
                # --- Following Public Account - Show All Posts ---
                return True
            else:
                # --- Not Following Public Account - Only Show Public Posts ---
                return (self.model.visibility == PostVisibility.PUBLIC)

    # --- Update Post ---
    def update(self, db: Session, db_obj: Post, obj_in: PostUpdate) -> Post:
        """Update A Post"""
        update_data = obj_in.model_dump(exclude_unset=True)
        
        for field, value in update_data.items():
            setattr(db_obj, field, value)
        
        db_obj.updated_at = datetime.utcnow()
        
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    # --- Remove Post ---
    def remove(self, db: Session, post_id: uuid.UUID) -> bool:
        """Soft Delete A Post"""
        db_obj = db.get(self.model, post_id)
        if not db_obj:
            return False
        
        db_obj.deleted_at = datetime.utcnow()
        db.add(db_obj)
        db.commit()
        return True

    # --- Get Like Count ---
    def get_like_count(self, db: Session, post_id: uuid.UUID) -> int:
        """Get The Number Of Likes For A Post"""
        result = db.exec(
            select(func.count(Like.id)).where(
                and_(
                    Like.likeable_id == post_id,
                    Like.likeable_type == LikeableType.POST
                )
            )
        )
        return result.first() or 0

    # --- Get Comment Count ---
    def get_comment_count(self, db: Session, post_id: uuid.UUID) -> int:
        """Get The Number Of Comments For A Post"""
        result = db.exec(
            select(func.count(Comment.id)).where(
                and_(
                    Comment.post_id == post_id,
                    Comment.deleted_at.is_(None)
                )
            )
        )
        return result.first() or 0

    # --- Is Liked By User ---
    def is_liked_by_user(self, db: Session, post_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Check If A Post Is Liked By A Specific User"""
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

    # --- Can View Post ---
    def can_view_post(self, db: Session, post: Post, user_id: Optional[uuid.UUID]) -> bool:
        """Check If A User Can View A Specific Post With DB Session"""
        # --- Anonymous Users Can Only See Public Posts ---
        if user_id is None:
            return post.visibility == PostVisibility.PUBLIC
        
        # --- Users Can Always View Their Own Posts ---
        if post.user_id == user_id:
            return True
        
        # --- Check Post Visibility Level ---
        if post.visibility == PostVisibility.PRIVATE:
            # --- Private Posts Only Visible To Post Owner ---
            return False
        elif post.visibility == PostVisibility.PUBLIC:
            # --- Public Posts Visible To Anyone (When Viewing Profiles) ---
            return True
        elif post.visibility == PostVisibility.FRIENDS_ONLY:
            # --- Friends-Only Posts Visible To Followers ---
            follow_relationship = db.exec(
                select(Follow).where(
                    and_(
                        Follow.follower_id == user_id,
                        Follow.following_id == post.user_id,
                        Follow.status == FollowStatus.ACCEPTED
                    )
                )
            ).first()
            return follow_relationship is not None
        
        return False

    # --- Get User Posts ---
    def get_user_posts(
        self, 
        db: Session, 
        user_id: uuid.UUID, 
        current_user_id: Optional[uuid.UUID] = None,
        skip: int = 0, 
        limit: int = 20
    ) -> List[Post]:
        """Get Posts By A Specific User"""
        return self.get_multiple(db, current_user_id, user_id, skip, limit)

post_crud = PostCRUD() 