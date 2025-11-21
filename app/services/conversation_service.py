import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any
from sqlmodel import Session, select
from sqlalchemy import desc

from app.models.conversation_model import Conversation, ConversationStatus, ConversationBotType
from app.models.conversation_message_model import ConversationMessage, MessageRole, MessageStatus
from app.models.bot_model import Bot
from app.schemas.conversation_schema import ConversationCreate, ConversationUpdate
from app.schemas.conversation_message_schema import ConversationMessageCreate


class ConversationService:
    # --- Get Or Create Conversation ---
    @staticmethod
    def get_or_create_conversation(
        db: Session, 
        user_id: uuid.UUID, 
        bot_id: uuid.UUID,
        title: str = "New Conversation",
        bot_type: ConversationBotType = ConversationBotType.BUDDY
    ) -> Conversation:
        """Get The Active Conversation For A User-Bot Pair, Or Create A New One"""
        
        # --- Try To Find An Active Conversation First ---
        conversation = db.exec(
            select(Conversation)
            .where(
                Conversation.user_id == user_id,
                Conversation.bot_id == bot_id,
                Conversation.bot_type == bot_type,  # ← FIX: Filter by bot_type
                Conversation.status == ConversationStatus.ACTIVE,
                Conversation.deleted_at.is_(None)
            )
            .order_by(desc(Conversation.updated_at))
        ).first()
        
        if conversation:
            return conversation
        
        # --- Create New Conversation If None Exists ---
        conversation = Conversation(
            user_id=user_id,
            bot_id=bot_id,
            title=title,
            status=ConversationStatus.ACTIVE,
            bot_type=bot_type  # ← FIX: Set bot_type when creating
        )
        
        db.add(conversation)
        db.commit()
        db.refresh(conversation)
        return conversation
    
    # --- Save Message ---
    @staticmethod
    def save_message(
        db: Session,
        conversation_id: uuid.UUID,
        role: MessageRole,
        content: str,
        ai_model_used: Optional[str] = None,
        tokens_used: Optional[int] = None,
        response_time_ms: Optional[int] = None,
        message_metadata: Optional[Dict[str, Any]] = None
    ) -> ConversationMessage:
        """Save A Message To The Conversation"""
        
        message = ConversationMessage(
            conversation_id=conversation_id,
            role=role,
            content=content,
            ai_model_used=ai_model_used,
            tokens_used=tokens_used,
            response_time_ms=response_time_ms,
            message_metadata=message_metadata,
            status=MessageStatus.SENT
        )
        
        db.add(message)
        
        # --- Update Conversation Metadata ---
        conversation = db.get(Conversation, conversation_id)
        if conversation:
            conversation.message_count = conversation.message_count + 1
            conversation.last_message_at = datetime.utcnow()
            conversation.updated_at = datetime.utcnow()
            db.add(conversation)
        
        db.commit()
        db.refresh(message)
        return message
    
    # --- Get Conversation History ---
    @staticmethod
    def get_conversation_history(
        db: Session, 
        conversation_id: uuid.UUID, 
        limit: int = 20
    ) -> List[ConversationMessage]:
        """Get Recent Messages From A Conversation"""
        
        messages = db.exec(
            select(ConversationMessage)
            .where(
                ConversationMessage.conversation_id == conversation_id,
                ConversationMessage.deleted_at.is_(None)
            )
            .order_by(ConversationMessage.created_at)
            .limit(limit)
        ).all()
        
        return list(messages)
    
    # --- Get User Conversations ---
    @staticmethod
    def get_user_conversations(
        db: Session, 
        user_id: uuid.UUID,
        limit: int = 10
    ) -> List[Conversation]:
        """Get User's Recent Conversations"""
        
        conversations = db.exec(
            select(Conversation)
            .where(
                Conversation.user_id == user_id,
                Conversation.deleted_at.is_(None)
            )
            .order_by(desc(Conversation.updated_at))
            .limit(limit)
        ).all()
        
        return list(conversations)
    
    # --- Archive Conversation ---
    @staticmethod
    def archive_conversation(db: Session, conversation_id: uuid.UUID) -> Optional[Conversation]:
        """Archive A Conversation"""
        
        conversation = db.get(Conversation, conversation_id)
        if conversation:
            conversation.status = ConversationStatus.ARCHIVED
            conversation.updated_at = datetime.utcnow()
            db.add(conversation)
            db.commit()
            db.refresh(conversation)
        
        return conversation
    
    # --- Delete Conversation ---
    @staticmethod
    def delete_conversation(db: Session, conversation_id: uuid.UUID) -> bool:
        """Soft Delete A Conversation"""
        
        conversation = db.get(Conversation, conversation_id)
        if conversation:
            conversation.deleted_at = datetime.utcnow()
            conversation.status = ConversationStatus.DELETED
            db.add(conversation)
            db.commit()
            return True
        
        return False
    
    # --- Update Conversation Summary ---
    @staticmethod
    def update_conversation_summary(
        db: Session, 
        conversation_id: uuid.UUID, 
        summary: str
    ) -> Optional[Conversation]:
        """Update Conversation Summary (AI-Generated)"""
        
        conversation = db.get(Conversation, conversation_id)
        if conversation:
            conversation.summary = summary
            conversation.updated_at = datetime.utcnow()
            db.add(conversation)
            db.commit()
            db.refresh(conversation)
        
        return conversation 