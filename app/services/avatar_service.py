import uuid
from typing import Optional, List
from sqlmodel import Session, select
from datetime import datetime, UTC
from app.models.avatar_model import Avatar, UserAvatar, AvatarType
from app.schemas.avatar_schema import AvatarCreate, AvatarUpdate

class AvatarCRUD:
    def __init__(self):
        self.model = Avatar

    def create(self, db: Session, obj_in: AvatarCreate) -> Avatar:
        db_obj = self.model(**obj_in.model_dump())
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def get(self, db: Session, avatar_id: uuid.UUID) -> Optional[Avatar]:
        return db.get(self.model, avatar_id)

    def get_all(self, db: Session, skip: int = 0, limit: int = 100) -> List[Avatar]:
        statement = select(self.model).where(self.model.deleted_at.is_(None)).offset(skip).limit(limit)
        return db.exec(statement).all()

    def get_by_type(self, db: Session, avatar_type: AvatarType) -> List[Avatar]:
        statement = select(self.model).where(
            self.model.avatar_type == avatar_type,
            self.model.deleted_at.is_(None)
        )
        return db.exec(statement).all()

    def get_available(self, db: Session) -> List[Avatar]:
        statement = select(self.model).where(
            self.model.available > 0,
            self.model.deleted_at.is_(None)
        )
        return db.exec(statement).all()

    def update(self, db: Session, db_obj: Avatar, obj_in: AvatarUpdate) -> Avatar:
        update_data = obj_in.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_obj, field, value)
        
        db_obj.updated_at = datetime.now(UTC)
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    def remove(self, db: Session, avatar_id: uuid.UUID) -> bool:
        db_obj = db.get(self.model, avatar_id)
        if not db_obj:
            return False
        db_obj.deleted_at = datetime.now(UTC)
        db.add(db_obj)
        db.commit()
        return True

    def get_user_avatars(self, db: Session, user_id: uuid.UUID) -> List[UserAvatar]:
        statement = select(UserAvatar).where(UserAvatar.user_id == user_id)
        return db.exec(statement).all()

    def purchase_avatar(self, db: Session, user_id: uuid.UUID, avatar_id: uuid.UUID) -> UserAvatar:
        """Purchase an avatar for a user"""
        # Check if user already owns this avatar
        existing = db.exec(
            select(UserAvatar).where(
                UserAvatar.user_id == user_id,
                UserAvatar.avatar_id == avatar_id
            )
        ).first()
        
        if existing:
            raise ValueError("User already owns this avatar")
        
        # Check if avatar exists and is available
        avatar = self.get(db, avatar_id)
        if not avatar:
            raise ValueError("Avatar not found")
        
        if avatar.available <= 0:
            raise ValueError("Avatar is not available")
        
        # Create user avatar
        user_avatar = UserAvatar(
            user_id=user_id,
            avatar_id=avatar_id
        )
        
        # Decrease availability
        avatar.available -= 1
        
        db.add(user_avatar)
        db.add(avatar)
        db.commit()
        db.refresh(user_avatar)
        
        return user_avatar

    def set_active_avatar(self, db: Session, user_id: uuid.UUID, avatar_id: uuid.UUID) -> bool:
        """Set an avatar as active for a user"""
        # First, deactivate all user's avatars
        user_avatars = self.get_user_avatars(db, user_id)
        for user_avatar in user_avatars:
            user_avatar.is_active = False
            db.add(user_avatar)
        
        # Find and activate the specified avatar
        target_avatar = db.exec(
            select(UserAvatar).where(
                UserAvatar.user_id == user_id,
                UserAvatar.avatar_id == avatar_id
            )
        ).first()
        
        if not target_avatar:
            return False
        
        target_avatar.is_active = True
        db.add(target_avatar)
        db.commit()
        
        return True

avatar_crud = AvatarCRUD()