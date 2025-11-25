import uuid
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

from sqlmodel import Session, select, or_, and_, func

from app.core.security import get_password_hash, verify_password
from app.models.user_model import User
from app.models.post_model import Post
from app.models.follow_model import Follow, FollowStatus
from app.schemas.user_schema import UserCreate, UserUpdate, UserStats


class UserCRUD:
    def __init__(self):
        self.model = User

    def create(self, db: Session, obj_in: UserCreate) -> User:
        # Create A Dict Without Confirm Password
        user_data = obj_in.model_dump(exclude={"confirm_password"})

        # Replace Password With Password Hash
        password_hash = get_password_hash(user_data.pop("password"))

        # Create The User Object
        db_obj = self.model(
            **user_data,
            password_hash=password_hash,
        )

        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def update(self, db: Session, db_obj: User, obj_in: UserUpdate) -> User:
        """Update user profile"""
        update_data = obj_in.model_dump(exclude_unset=True)
        
        # Update The Fields
        for field, value in update_data.items():
            setattr(db_obj, field, value)
        
        # Update The Updated At Timestamp
        db_obj.updated_at = datetime.utcnow()
        
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def get(self, db: Session, item_id: uuid.UUID) -> Optional[User]:
        return db.get(self.model, item_id)

    def get_by_email(self, db: Session, email: str) -> Optional[User]:
        statement = select(self.model).where(self.model.email == email)
        results = db.exec(statement)
        return results.first()

    def remove(self, db: Session, item_id: uuid.UUID) -> bool:
        db_obj = db.get(self.model, item_id)
        if not db_obj:
            return False
        db.delete(db_obj)
        db.commit()
        return True

    def authenticate(self, db: Session, email: str, password: str) -> Optional[User]:
        user = self.get_by_email(db=db, email=email)
        if not user:
            return None
        if not verify_password(password, user.password_hash):
            return None
        return user

    def get_by_username(self, db: Session, username: str) -> Optional[User]:
        """Get User By Username"""
        statement = select(self.model).where(self.model.username == username)
        results = db.exec(statement)
        return results.first()

    def update_last_active(self, db: Session, user: User) -> User:
        """Update User's Last Active Timestamp"""
        user.last_active_at = datetime.utcnow()
        db.add(user)
        db.commit()
        db.refresh(user)
        return user


    def search_users(
        self, 
        db: Session, 
        query: str, 
        current_user_id: Optional[uuid.UUID] = None,
        skip: int = 0, 
        limit: int = 20
    ) -> List[User]:
        """Search For Users By Username, First Name, Or Last Name"""
        search_term = f"%{query.lower()}%"
        
        search_filters = or_(
            func.lower(self.model.username).like(search_term),
            func.lower(self.model.first_name).like(search_term),
            func.lower(self.model.last_name).like(search_term),
            func.lower(func.concat(self.model.first_name, " ", self.model.last_name)).like(search_term)
        )
        
        # Base Query - Exclude Deleted Accounts
        statement = select(self.model).where(
            and_(
                self.model.deleted_at.is_(None),
                search_filters
            )
        )
        
        # If There's A Current User, Exclude Themselves From Results
        if current_user_id:
            statement = statement.where(self.model.id != current_user_id)
        
        # Apply Pagination And Ordering
        statement = statement.order_by(
            self.model.verified.desc(), 
            self.model.username.asc()   
        ).offset(skip).limit(limit)
        
        users = db.exec(statement).all()
        return users

    def get_recommended_users(
        self, 
        db: Session, 
        current_user_id: uuid.UUID,
        skip: int = 0, 
        limit: int = 10
    ) -> List[User]:
        """Get Recommended Users For The Current User"""
        # Import Here To Avoid Circular Import
        from app.services.follow_service import follow_crud
        
        # Get Users That Current User Is Not Following
        following_statement = select(follow_crud.model.following_id).where(
            follow_crud.model.follower_id == current_user_id
        )
        following_ids = db.exec(following_statement).all()
        following_ids.append(current_user_id)  # Exclude self
        
        # Find Users That Current User Doesn't Follow
        statement = (
            select(self.model)
            .where(
                and_(
                    self.model.deleted_at.is_(None),
                    self.model.id.not_in(following_ids)
                    # Removed private_account filter - all users should be discoverable
                )
            )
            .order_by(self.model.verified.desc())  
            .offset(skip)
            .limit(limit)
        )
        
        recommended_users = db.exec(statement).all()
        return recommended_users

    def get_popular_users(
        self, 
        db: Session, 
        current_user_id: Optional[uuid.UUID] = None,
        skip: int = 0, 
        limit: int = 10
    ) -> List[User]:
        """Get Popular Users (Verified Users And Those With High Engagement)"""
        statement = (
            select(self.model)
            .where(
                and_(
                    self.model.deleted_at.is_(None)
                    # Removed private_account filter - all users should be discoverable
                )
            )
            .order_by(
                self.model.verified.desc(),  
                self.model.created_at.desc()   
            )
            .offset(skip)
            .limit(limit)
        )
        
        # Exclude Current User If Logged In
        if current_user_id:
            statement = statement.where(self.model.id != current_user_id)
        
        popular_users = db.exec(statement).all()
        return popular_users

    def get_users_by_location(
        self, 
        db: Session, 
        location: str,
        current_user_id: Optional[uuid.UUID] = None,
        skip: int = 0, 
        limit: int = 20
    ) -> List[User]:
        """Find Users By Location"""
        location_search = f"%{location.lower()}%"
        
        statement = (
            select(self.model)
            .where(
                and_(
                    self.model.deleted_at.is_(None),
                    # Removed private_account filter - all users should be discoverable
                    func.lower(self.model.location).like(location_search)
                )
            )
            .order_by(self.model.verified.desc(), self.model.username.asc())
            .offset(skip)
            .limit(limit)
        )
        
        # Exclude Current User If Logged In
        if current_user_id:
            statement = statement.where(self.model.id != current_user_id)
        
        users = db.exec(statement).all()
        return users

    def get_user_stats(self, db: Session) -> Dict[str, Any]:
        """Get Overview Statistics For Users"""
        # Get total user count
        total_users = db.exec(
            select(func.count(self.model.id)).where(self.model.deleted_at.is_(None))
        ).one()
        
        # Get New Users In Last 7 Days
        week_ago = datetime.utcnow() - timedelta(days=7)
        new_users_week = db.exec(
            select(func.count(self.model.id)).where(
                and_(
                    self.model.deleted_at.is_(None),
                    self.model.created_at >= week_ago
                )
            )
        ).one()
        
        # Get Verified Users Count
        verified_users = db.exec(
            select(func.count(self.model.id)).where(
                and_(
                    self.model.deleted_at.is_(None),
                    self.model.verified == True
                )
            )
        ).one()
        
        return {
            "total_users": total_users,
            "new_users_this_week": new_users_week,
            "verified_users": verified_users
        }

    def get_with_privacy_check(
        self, 
        db: Session, 
        user_id: uuid.UUID, 
        current_user_id: Optional[uuid.UUID] = None
    ) -> Optional[User]:
        """Get User By ID With Privacy Checks"""
        user = db.get(self.model, user_id)
        if not user or user.deleted_at:
            return None
        
        # Check If Account Is Private And Current User Can View It
        if user.private_account and current_user_id:
            # Import Here To Avoid Circular Import
            from app.services.follow_service import follow_crud
            
            # User Can View Their Own Private Account
            if current_user_id != user.id:
                # Check If Current User Follows This Private User
                if not follow_crud.can_view_user(db, current_user_id, user.id):
                    return None
        elif user.private_account and not current_user_id:
            # Anonymous Users Can't View Private Accounts
            return None
        
        return user

    def filter_visible_users(
        self, 
        db: Session, 
        users: List[User], 
        current_user_id: Optional[uuid.UUID] = None
    ) -> List[User]:
        """Filter Out Private Accounts That The Current User Can't View"""
        if not current_user_id:
            # Anonymous Users Can Only See Public Accounts
            return [user for user in users if not user.private_account]
        
        # Import Here To Avoid Circular Import
        from app.services.follow_service import follow_crud
        
        visible_users = []
        for user in users:
            # Public Accounts Are Always Visible
            if not user.private_account:
                visible_users.append(user)
            # For Private Accounts, Check If Current User Follows Them
            elif follow_crud.can_view_user(db, current_user_id, user.id):
                visible_users.append(user)
        
        return visible_users

    def get_user_stats(self, db: Session, user_id: uuid.UUID) -> UserStats:
        """Get User Statistics Including Posts, Followers, And Following Counts"""
        
        # Count Posts
        posts_count = db.exec(
            select(func.count(Post.id))
            .where(
                and_(
                    Post.user_id == user_id,
                    Post.deleted_at.is_(None)
                )
            )
        ).first() or 0

        # Count Followers (Users Following This User)
        followers_count = db.exec(
            select(func.count(Follow.id))
            .where(
                and_(
                    Follow.following_id == user_id,
                    Follow.status == FollowStatus.ACCEPTED
                )
            )
        ).first() or 0

        # Count Following (Users This User Is Following)
        following_count = db.exec(
            select(func.count(Follow.id))
            .where(
                and_(
                    Follow.follower_id == user_id,
                    Follow.status == FollowStatus.ACCEPTED
                )
            )
        ).first() or 0

        return UserStats(
            posts_count=posts_count,
            followers_count=followers_count,
            following_count=following_count
        )

    def get_user_liked_posts(self, db: Session, user_id: uuid.UUID) -> List[str]:
        """Get List Of Post IDs That The User Has Liked"""
        from app.models.like_model import Like, LikeableType
        
        statement = select(Like.likeable_id).where(
            and_(
                Like.user_id == user_id,
                Like.likeable_type == LikeableType.POST
            )
        )
        
        liked_post_ids = db.exec(statement).all()
        return [str(post_id) for post_id in liked_post_ids]

    def get_user_bookmarked_posts(self, db: Session, user_id: uuid.UUID) -> List[str]:
        """Get List Of Post IDs That The User Has Bookmarked"""
        # TODO: Implement bookmark & functionality
        # Meantime return empty list as bookmark feature is not implemented
        return []

    def get_user_following_ids(self, db: Session, user_id: uuid.UUID) -> List[str]:
        """Get List Of User IDs That The User Is Following"""
        statement = select(Follow.following_id).where(
            and_(
                Follow.follower_id == user_id,
                Follow.status == FollowStatus.ACCEPTED
            )
        )
        
        following_user_ids = db.exec(statement).all()
        return [str(following_id) for following_id in following_user_ids]


user_crud = UserCRUD()