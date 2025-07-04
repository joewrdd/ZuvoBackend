import uuid
from datetime import datetime
from typing import Optional

from sqlmodel import Session, select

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


# Create a single instance to be used throughout the application
user_crud = UserCRUD()