import uuid
from datetime import datetime
from typing import Optional, List, Tuple

from sqlmodel import Session, select, and_, func

from app.models.follow_model import Follow, FollowStatus
from app.models.user_model import User
from app.schemas.follow_schema import UserFollowInfo, FollowCounts

class FollowService:
    
    def follow_user(self, db: Session, follower_id: uuid.UUID, following_id: uuid.UUID) -> Tuple[Follow, str]:
        """
        Follow a user or send follow request.
        Returns (Follow object, action_taken)
        """
        # Check if trying to follow themselves
        if follower_id == following_id:
            raise ValueError("Cannot follow yourself")
        
        # Check if users exist
        follower = db.get(User, follower_id)
        following = db.get(User, following_id)
        
        if not follower or not following:
            raise ValueError("User not found")
        
        # Check if already following or request exists
        existing_follow = db.exec(
            select(Follow).where(
                and_(
                    Follow.follower_id == follower_id,
                    Follow.following_id == following_id
                )
            )
        ).first()
        
        if existing_follow:
            if existing_follow.status == FollowStatus.ACCEPTED:
                raise ValueError("Already following this user")
            elif existing_follow.status == FollowStatus.PENDING:
                raise ValueError("Follow request already sent")
        
        # Create follow relationship
        if following.private_account:
            # Private account - create pending request
            follow = Follow(
                follower_id=follower_id,
                following_id=following_id,
                status=FollowStatus.PENDING
            )
            action = "request_sent"
        else:
            # Public account - immediate follow
            follow = Follow(
                follower_id=follower_id,
                following_id=following_id,
                status=FollowStatus.ACCEPTED
            )
            action = "followed"
        
        db.add(follow)
        db.commit()
        db.refresh(follow)
        
        try:
            from app.websocket.sync_notifier import create_and_send_follow_notification
            
            create_and_send_follow_notification(
                db=db,
                follower_id=follower.id,
                following_id=following.id,
                follower_name=f"{follower.first_name} {follower.last_name}",
                follower_username=follower.username,
                is_private_account=following.private_account
            )
                
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to send follow notification: {e}")
        
        return follow, action
    
    def unfollow_user(self, db: Session, follower_id: uuid.UUID, following_id: uuid.UUID) -> bool:
        """Unfollow a user or cancel follow request"""
        follow = db.exec(
            select(Follow).where(
                and_(
                    Follow.follower_id == follower_id,
                    Follow.following_id == following_id
                )
            )
        ).first()
        
        if not follow:
            raise ValueError("Not following this user")
        
        db.delete(follow)
        db.commit()
        return True
    
    def accept_follow_request(self, db: Session, request_id: uuid.UUID, user_id: uuid.UUID) -> Follow:
        """Accept a follow request (only if you're the one being followed)"""
        follow = db.get(Follow, request_id)
        
        if not follow:
            raise ValueError("Follow request not found")
        
        if follow.following_id != user_id:
            raise ValueError("Not authorized to accept this request")
        
        if follow.status != FollowStatus.PENDING:
            raise ValueError("Request is not pending")
        
        follow.status = FollowStatus.ACCEPTED
        follow.updated_at = datetime.utcnow()
        
        db.add(follow)
        db.commit()
        db.refresh(follow)
        
        # For now, let's skip the notification here to focus on the basic follow case
        # TODO: Add follow accepted notification
        
        return follow
    
    def decline_follow_request(self, db: Session, request_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Decline a follow request (only if you're the one being followed)"""
        follow = db.get(Follow, request_id)
        
        if not follow:
            raise ValueError("Follow request not found")
        
        if follow.following_id != user_id:
            raise ValueError("Not authorized to decline this request")
        
        if follow.status != FollowStatus.PENDING:
            raise ValueError("Request is not pending")
        
        db.delete(follow)
        db.commit()
        return True
    
    def get_followers(self, db: Session, user_id: uuid.UUID, skip: int = 0, limit: int = 20) -> List[User]:
        """Get followers of a user (only accepted follows)"""
        statement = (
            select(User)
            .join(Follow, Follow.follower_id == User.id)
            .where(
                and_(
                    Follow.following_id == user_id,
                    Follow.status == FollowStatus.ACCEPTED
                )
            )
            .offset(skip)
            .limit(limit)
        )
        
        return db.exec(statement).all()
    
    def get_following(self, db: Session, user_id: uuid.UUID, skip: int = 0, limit: int = 20) -> List[User]:
        """Get users that a user is following (only accepted follows)"""
        statement = (
            select(User)
            .join(Follow, Follow.following_id == User.id)
            .where(
                and_(
                    Follow.follower_id == user_id,
                    Follow.status == FollowStatus.ACCEPTED
                )
            )
            .offset(skip)
            .limit(limit)
        )
        
        return db.exec(statement).all()
    
    def get_follow_requests(self, db: Session, user_id: uuid.UUID, skip: int = 0, limit: int = 20) -> List[Follow]:
        """Get pending follow requests for a user"""
        statement = (
            select(Follow)
            .where(
                and_(
                    Follow.following_id == user_id,
                    Follow.status == FollowStatus.PENDING
                )
            )
            .offset(skip)
            .limit(limit)
        )
        
        follows = db.exec(statement).all()
        
        # Load follower data
        for follow in follows:
            follow.follower = db.get(User, follow.follower_id)
        
        return follows
    
    def get_follow_counts(self, db: Session, user_id: uuid.UUID) -> FollowCounts:
        """Get follow counts for a user"""
        # Count followers
        followers_count = db.exec(
            select(func.count(Follow.id)).where(
                and_(
                    Follow.following_id == user_id,
                    Follow.status == FollowStatus.ACCEPTED
                )
            )
        ).one()
        
        # Count following
        following_count = db.exec(
            select(func.count(Follow.id)).where(
                and_(
                    Follow.follower_id == user_id,
                    Follow.status == FollowStatus.ACCEPTED
                )
            )
        ).one()
        
        # Count pending requests (only for the user themselves)
        pending_requests_count = db.exec(
            select(func.count(Follow.id)).where(
                and_(
                    Follow.following_id == user_id,
                    Follow.status == FollowStatus.PENDING
                )
            )
        ).one()
        
        return FollowCounts(
            followers_count=followers_count,
            following_count=following_count,
            pending_requests_count=pending_requests_count
        )
    
    def is_following(self, db: Session, follower_id: uuid.UUID, following_id: uuid.UUID) -> bool:
        """Check if user A is following user B (accepted relationship)"""
        follow = db.exec(
            select(Follow).where(
                and_(
                    Follow.follower_id == follower_id,
                    Follow.following_id == following_id,
                    Follow.status == FollowStatus.ACCEPTED
                )
            )
        ).first()
        
        return follow is not None
    
    def get_follow_status(self, db: Session, follower_id: uuid.UUID, following_id: uuid.UUID) -> Optional[FollowStatus]:
        """Get the follow status between two users"""
        follow = db.exec(
            select(Follow).where(
                and_(
                    Follow.follower_id == follower_id,
                    Follow.following_id == following_id
                )
            )
        ).first()
        
        return follow.status if follow else None
    
    def can_view_user(self, db: Session, viewer_id: Optional[uuid.UUID], target_user_id: uuid.UUID) -> bool:
        """Check if a user can view another user's content"""
        if not viewer_id:
            # Not logged in - can only view public accounts
            user = db.get(User, target_user_id)
            return user and not user.private_account
        
        if viewer_id == target_user_id:
            # Can always view your own profile
            return True
        
        target_user = db.get(User, target_user_id)
        if not target_user:
            return False
        
        if not target_user.private_account:
            # Public account - anyone can view
            return True
        
        # Private account - only followers can view
        return self.is_following(db, viewer_id, target_user_id)

# Create instance
follow_crud = FollowService() 