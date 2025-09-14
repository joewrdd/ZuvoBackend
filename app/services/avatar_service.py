import uuid
from typing import Optional, List
from sqlmodel import Session, select
from datetime import datetime, UTC
from app.models.avatar_model import Avatar, UserAvatar, AvatarType
from app.schemas.avatar_schema import AvatarCreate, AvatarUpdate

class AvatarCRUD:
    def __init__(self):
        self.model = Avatar

    # --- Create Avatar ---
    def create(self, db: Session, obj_in: AvatarCreate) -> Avatar:
        db_obj = self.model(**obj_in.model_dump())
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    # --- Get Avatar ---
    def get(self, db: Session, avatar_id: uuid.UUID) -> Optional[Avatar]:
        return db.get(self.model, avatar_id)

    # --- Get All Avatars ---
    def get_all(self, db: Session, skip: int = 0, limit: int = 100) -> List[Avatar]:
        statement = select(self.model).where(self.model.deleted_at.is_(None)).offset(skip).limit(limit)
        return db.exec(statement).all()

    # --- Get Avatar By Type ---
    def get_by_type(self, db: Session, avatar_type: AvatarType) -> List[Avatar]:
        statement = select(self.model).where(
            self.model.avatar_type == avatar_type,
            self.model.deleted_at.is_(None)
        )
        return db.exec(statement).all()

    # --- Get Available Avatars ---
    def get_available(self, db: Session) -> List[Avatar]:
        statement = select(self.model).where(
            self.model.available > 0,
            self.model.deleted_at.is_(None)
        )
        return db.exec(statement).all()

    # --- Update Avatar ---
    def update(self, db: Session, db_obj: Avatar, obj_in: AvatarUpdate) -> Avatar:
        update_data = obj_in.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_obj, field, value)
        
        db_obj.updated_at = datetime.now(UTC)
        db.add(db_obj)
        db.commit()
        db.refresh(db_obj)
        return db_obj

    # --- Remove Avatar ---
    def remove(self, db: Session, avatar_id: uuid.UUID) -> bool:
        db_obj = db.get(self.model, avatar_id)
        if not db_obj:
            return False
        db_obj.deleted_at = datetime.now(UTC)
        db.add(db_obj)
        db.commit()
        return True

    # --- Get User Avatars ---
    def get_user_avatars(self, db: Session, user_id: uuid.UUID) -> List[UserAvatar]:
        statement = select(UserAvatar).where(UserAvatar.user_id == user_id)
        return db.exec(statement).all()

    # --- Purchase Avatar (Used by payment system after successful payment) ---
    def purchase_avatar(self, db: Session, user_id: uuid.UUID, avatar_id: uuid.UUID) -> UserAvatar:
        # --- Check If User Already Owns This Avatar ---
        existing = db.exec(
            select(UserAvatar).where(
                UserAvatar.user_id == user_id,
                UserAvatar.avatar_id == avatar_id
            )
        ).first()
        
        if existing:
            raise ValueError("User already owns this avatar")
        
        # --- Check If Avatar Exists And Is Available ---
        avatar = self.get(db, avatar_id)
        if not avatar:
            raise ValueError("Avatar not found")
        
        if avatar.available <= 0:
            raise ValueError("Avatar is not available")
        
        # --- Create User Avatar ---
        user_avatar = UserAvatar(
            user_id=user_id,
            avatar_id=avatar_id
        )
        
        # --- Decrease Availability ---
        avatar.available -= 1
        
        db.add(user_avatar)
        db.add(avatar)
        db.commit()
        db.refresh(user_avatar)
        
        return user_avatar

    # --- Check If User Owns Avatar ---
    def user_owns_avatar(self, db: Session, user_id: uuid.UUID, avatar_id: uuid.UUID) -> bool:
        existing = db.exec(
            select(UserAvatar).where(
                UserAvatar.user_id == user_id,
                UserAvatar.avatar_id == avatar_id
            )
        ).first()
        return existing is not None

    # --- Set Active Avatar ---
    def set_active_avatar(self, db: Session, user_id: uuid.UUID, avatar_id: uuid.UUID) -> bool:
        # --- First, Deactivate All User's Avatars ---
        user_avatars = self.get_user_avatars(db, user_id)
        for user_avatar in user_avatars:
            user_avatar.is_active = False
            db.add(user_avatar)
        
        # --- Find And Activate The Specified Avatar ---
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