import uuid
from typing import Optional

from sqlmodel import Session, select

from app.core.security import get_password_hash, verify_password
from app.models.user_model import User
from app.schemas.user_schema import UserCreate


class UserCRUD:
    def __init__(self):
        self.model = User

    def create(self, db: Session, obj_in: UserCreate) -> User:
        # Create a dict without confirm_password
        user_data = obj_in.model_dump(exclude={"confirm_password"})

        # Replace password with hashed_password
        hashed_password = get_password_hash(user_data.pop("password"))

        # Create the user object
        db_obj = self.model(
            **user_data,
            hashed_password=hashed_password,
        )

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
        if not verify_password(password, user.hashed_password):
            return None
        return user


# Create a single instance to be used throughout the application
user_crud = UserCRUD()