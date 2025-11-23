import uuid
from datetime import datetime
from typing import Optional, List, Tuple

from sqlmodel import Session, select, and_, func

from app.models.follow_model import Follow, FollowStatus
from app.models.user_model import User
from app.schemas.follow_schema import UserFollowInfo, FollowCounts

class FollowService:
    def __init__(self):
        self.model = Follow
    
    # --- Follow User ---
    def follow_user(self, db: Session, follower_id: uuid.UUID, following_id: uuid.UUID) -> Tuple[Follow, str]:
        """
        Follow A User Or Send Follow Request.
        Returns (Follow object, action_taken)
        """
        # --- Check If Trying To Follow Themselves ---
        if follower_id == following_id:
            raise ValueError("Cannot follow yourself")
        
        # --- Check If Users Exist ---
        follower = db.get(User, follower_id)
        following = db.get(User, following_id)
        
        if not follower or not following:
            raise ValueError("User not found")
        
        # --- Check If Already Following Or Request Exists ---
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
        
        # --- Create Follow Relationship ---
        if following.private_account:
            # --- Private Account - Create Pending Request ---
            follow = Follow(
                follower_id=follower_id,
                following_id=following_id,
                status=FollowStatus.PENDING
            )
            action = "request_sent"
        else:
            # --- Public Account - Immediate Follow ---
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
            # --- Create Follow Notification In Database (Synchronously) ---
            from app.schemas.notification_schema import NotificationCreate
            from app.services.notification_service import notification_crud
            from app.models.notification_model import NotificationType
            
            # --- Determine Notification Type And Message ---
            if action == "request_sent":
                notification_type = NotificationType.FOLLOW_REQUEST
                title = "New Follow Request"
                message = f"{follower.username} wants to follow you"
            else:
                notification_type = NotificationType.FOLLOW_ACCEPTED
                title = "New Follower"
                message = f"{follower.username} started following you"
            
            # --- Create Notification ---
            notification_data = NotificationCreate(
                user_id=following.id,
                type=notification_type,
                title=title,
                message=message,
                related_user_id=follower.id,
                related_entity_id=None,
                related_entity_type="follow"
            )
            
            notification_crud.create(db=db, obj_in=notification_data)
            
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to create follow notification: {e}")
        
        return follow, action
    
    # --- Unfollow User ---
    def unfollow_user(self, db: Session, follower_id: uuid.UUID, following_id: uuid.UUID) -> bool:
        """Unfollow A User Or Cancel Follow Request"""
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
    
    # --- Accept Follow Request ---
    def accept_follow_request(self, db: Session, request_id: uuid.UUID, user_id: uuid.UUID) -> Follow:
        """Accept A Follow Request (Only If You're The One Being Followed)"""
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
        
        try:
            # --- Create Follow Accepted Notification In Database (Synchronously) ---
            from app.schemas.notification_schema import NotificationCreate
            from app.services.notification_service import notification_crud
            from app.models.notification_model import NotificationType
            
            follower = db.get(User, follow.follower_id)
            following = db.get(User, follow.following_id)
            
            if follower and following:
                notification_data = NotificationCreate(
                    user_id=follower.id,  # --- Notify The Follower That Their Request Was Accepted ---
                    type=NotificationType.FOLLOW_ACCEPTED,
                    title="Follow Request Accepted",
                    message=f"{following.username} accepted your follow request",
                    related_user_id=following.id,
                    related_entity_id=None,
                    related_entity_type="follow"
                )
                
                notification_crud.create(db=db, obj_in=notification_data)
                
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Failed to create follow accepted notification: {e}")
        
        return follow
    
    # --- Decline Follow Request ---
    def decline_follow_request(self, db: Session, request_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """Decline A Follow Request (Only If You're The One Being Followed)"""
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
    
    # --- Get Followers ---
    def get_followers(self, db: Session, user_id: uuid.UUID, skip: int = 0, limit: int = 20) -> List[User]:
        """Get Followers Of A User (Only Accepted Follows)"""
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
    
    # --- Get Following ---
    def get_following(self, db: Session, user_id: uuid.UUID, skip: int = 0, limit: int = 20) -> List[User]:
        """Get Users That A User Is Following (Only Accepted Follows)"""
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
    
    # --- Get Follow Requests ---
    def get_follow_requests(self, db: Session, user_id: uuid.UUID, skip: int = 0, limit: int = 20) -> List[Follow]:
        """Get Pending Follow Requests For A User"""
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
        
        # --- Load Follower Data ---
        for follow in follows:
            follow.follower = db.get(User, follow.follower_id)
        
        return follows
    
    # --- Get Follow Counts ---
    def get_follow_counts(self, db: Session, user_id: uuid.UUID) -> FollowCounts:
        """Get Follow Counts For A User"""
        # --- Count Followers ---
        followers_count = db.exec(
            select(func.count(Follow.id)).where(
                and_(
                    Follow.following_id == user_id,
                    Follow.status == FollowStatus.ACCEPTED
                )
            )
        ).one()
        
        # --- Count Following ---
        following_count = db.exec(
            select(func.count(Follow.id)).where(
                and_(
                    Follow.follower_id == user_id,
                    Follow.status == FollowStatus.ACCEPTED
                )
            )
        ).one()
        
        # --- Count Pending Requests (Only For The User Themselves) ---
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
    
    # --- Is Following ---
    def is_following(self, db: Session, follower_id: uuid.UUID, following_id: uuid.UUID) -> bool:
        """Check If User A Is Following User B (Accepted Relationship)"""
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
    
    # --- Get Follow Status ---
    def get_follow_status(self, db: Session, follower_id: uuid.UUID, following_id: uuid.UUID) -> Optional[FollowStatus]:
        """Get The Follow Status Between Two Users"""
        follow = db.exec(
            select(Follow).where(
                and_(
                    Follow.follower_id == follower_id,
                    Follow.following_id == following_id
                )
            )
        ).first()
        
        return follow.status if follow else None
    
    # --- Can View User ---
    def can_view_user(self, db: Session, viewer_id: Optional[uuid.UUID], target_user_id: uuid.UUID) -> bool:
        """Check If A User Can View Another User's Content"""
        if not viewer_id:
            # --- Not Logged In - Can Only View Public Accounts ---
            user = db.get(User, target_user_id)
            return user and not user.private_account
        
        if viewer_id == target_user_id:
            # --- Can Always View Your Own Profile ---
            return True
        
        target_user = db.get(User, target_user_id)
        if not target_user:
            return False
        
        if not target_user.private_account:
            # --- Public Account - Anyone Can View ---
            return True
        
        # --- Private Account - Only Followers Can View ---
        return self.is_following(db, viewer_id, target_user_id)

follow_crud = FollowService() 