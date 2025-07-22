import uuid
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any

from sqlmodel import Session, select, or_, and_, func

from app.core.security import get_password_hash, verify_password
from app.models.user_model import User
from app.schemas.user_schema import UserCreate, UserUpdate


class UserCRUD:
    def __init__(self):
        self.model = User

    def create(self, db: Session, obj_in: UserCreate) -> User:
        # Create a dict without confirm_password
        user_data = obj_in.model_dump(exclude={"confirm_password"})

        # Replace password with password_hash
        password_hash = get_password_hash(user_data.pop("password"))

        # Create the user object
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
        
        # Update the fields
        for field, value in update_data.items():
            setattr(db_obj, field, value)
        
        # Update the updated_at timestamp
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
        """Get user by username"""
        statement = select(self.model).where(self.model.username == username)
        results = db.exec(statement)
        return results.first()

    def update_last_active(self, db: Session, user: User) -> User:
        """Update user's last active timestamp"""
        user.last_active_at = datetime.utcnow()
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    # =====================
    # USER DISCOVERY METHODS
    # =====================

    def search_users(
        self, 
        db: Session, 
        query: str, 
        current_user_id: Optional[uuid.UUID] = None,
        skip: int = 0, 
        limit: int = 20
    ) -> List[User]:
        """Search for users by username, first name, or last name"""
        search_term = f"%{query.lower()}%"
        
        search_filters = or_(
            func.lower(self.model.username).like(search_term),
            func.lower(self.model.first_name).like(search_term),
            func.lower(self.model.last_name).like(search_term),
            func.lower(func.concat(self.model.first_name, " ", self.model.last_name)).like(search_term)
        )
        
        # Base query - exclude deleted accounts
        statement = select(self.model).where(
            and_(
                self.model.deleted_at.is_(None),
                search_filters
            )
        )
        
        # If there's a current user, exclude themselves from results
        if current_user_id:
            statement = statement.where(self.model.id != current_user_id)
        
        # Apply pagination and ordering
        statement = statement.order_by(
            self.model.verified.desc(),  # Verified users first
            self.model.username.asc()    # Then alphabetical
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
        """Get recommended users for the current user"""
        # Import here to avoid circular import
        from app.services.follow_service import follow_crud
        
        # Get users that current user is not following
        following_statement = select(follow_crud.model.following_id).where(
            follow_crud.model.follower_id == current_user_id
        )
        following_ids = db.exec(following_statement).all()
        following_ids.append(current_user_id)  # Exclude self
        
        # Find users that current user doesn't follow
        statement = (
            select(self.model)
            .where(
                and_(
                    self.model.deleted_at.is_(None),
                    self.model.id.not_in(following_ids),
                    self.model.private_account == False  # Only recommend public accounts
                )
            )
            .order_by(self.model.verified.desc())  # Prioritize verified users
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
        """Get popular users (verified users and those with high engagement)"""
        statement = (
            select(self.model)
            .where(
                and_(
                    self.model.deleted_at.is_(None),
                    self.model.private_account == False  # Only show public accounts
                )
            )
            .order_by(
                self.model.verified.desc(),    # Verified first
                self.model.created_at.desc()   # Then newest
            )
            .offset(skip)
            .limit(limit)
        )
        
        # Exclude current user if logged in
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
        """Find users by location"""
        location_search = f"%{location.lower()}%"
        
        statement = (
            select(self.model)
            .where(
                and_(
                    self.model.deleted_at.is_(None),
                    self.model.private_account == False,  # Only public accounts
                    func.lower(self.model.location).like(location_search)
                )
            )
            .order_by(self.model.verified.desc(), self.model.username.asc())
            .offset(skip)
            .limit(limit)
        )
        
        # Exclude current user if logged in
        if current_user_id:
            statement = statement.where(self.model.id != current_user_id)
        
        users = db.exec(statement).all()
        return users

    def get_user_stats(self, db: Session) -> Dict[str, Any]:
        """Get overview statistics for users"""
        # Get total user count
        total_users = db.exec(
            select(func.count(self.model.id)).where(self.model.deleted_at.is_(None))
        ).one()
        
        # Get new users in last 7 days
        week_ago = datetime.utcnow() - timedelta(days=7)
        new_users_week = db.exec(
            select(func.count(self.model.id)).where(
                and_(
                    self.model.deleted_at.is_(None),
                    self.model.created_at >= week_ago
                )
            )
        ).one()
        
        # Get verified users count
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
        """Get user by ID with privacy checks"""
        user = db.get(self.model, user_id)
        if not user or user.deleted_at:
            return None
        
        # Check if account is private and current user can view it
        if user.private_account and current_user_id:
            # Import here to avoid circular import
            from app.services.follow_service import follow_crud
            
            # User can view their own private account
            if current_user_id != user.id:
                # Check if current user follows this private user
                if not follow_crud.can_view_user(db, current_user_id, user.id):
                    return None
        elif user.private_account and not current_user_id:
            # Anonymous users can't view private accounts
            return None
        
        return user

    def filter_visible_users(
        self, 
        db: Session, 
        users: List[User], 
        current_user_id: Optional[uuid.UUID] = None
    ) -> List[User]:
        """Filter out private accounts that the current user can't view"""
        if not current_user_id:
            # Anonymous users can only see public accounts
            return [user for user in users if not user.private_account]
        
        # Import here to avoid circular import
        from app.services.follow_service import follow_crud
        
        visible_users = []
        for user in users:
            # Public accounts are always visible
            if not user.private_account:
                visible_users.append(user)
            # For private accounts, check if current user follows them
            elif follow_crud.can_view_user(db, current_user_id, user.id):
                visible_users.append(user)
        
        return visible_users


# Create a single instance to be used throughout the application
user_crud = UserCRUD()