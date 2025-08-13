import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any
from sqlmodel import Session, select
from sqlalchemy import desc

from app.models.conversation_model import Conversation, ConversationStatus
from app.models.conversation_message_model import ConversationMessage, MessageRole, MessageStatus
from app.models.bot_model import Bot
from app.schemas.conversation_schema import ConversationCreate, ConversationUpdate
from app.schemas.conversation_message_schema import ConversationMessageCreate


class ConversationService:
    
    @staticmethod
    def get_or_create_conversation(
        db: Session, 
        user_id: uuid.UUID, 
        bot_id: uuid.UUID,
        title: str = "New Conversation"
    ) -> Conversation:
        """Get the active conversation for a user-bot pair, or create a new one"""
        
        # Try to find an active conversation first
        conversation = db.exec(
            select(Conversation)
            .where(
                Conversation.user_id == user_id,
                Conversation.bot_id == bot_id,
                Conversation.status == ConversationStatus.ACTIVE,
                Conversation.deleted_at.is_(None)
            )
            .order_by(desc(Conversation.updated_at))
        ).first()
        
        if conversation:
            return conversation
        
        # Create new conversation if none exists
        conversation = Conversation(
            user_id=user_id,
            bot_id=bot_id,
            title=title,
            status=ConversationStatus.ACTIVE
        )
        
        db.add(conversation)
        db.commit()
        db.refresh(conversation)
        return conversation
    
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
        """Save a message to the conversation"""
        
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
        
        # Update conversation metadata
        conversation = db.get(Conversation, conversation_id)
        if conversation:
            conversation.message_count = conversation.message_count + 1
            conversation.last_message_at = datetime.utcnow()
            conversation.updated_at = datetime.utcnow()
            db.add(conversation)
        
        db.commit()
        db.refresh(message)
        return message
    
    @staticmethod
    def get_conversation_history(
        db: Session, 
        conversation_id: uuid.UUID, 
        limit: int = 20
    ) -> List[ConversationMessage]:
        """Get recent messages from a conversation"""
        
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
    
    @staticmethod
    def get_user_conversations(
        db: Session, 
        user_id: uuid.UUID,
        limit: int = 10
    ) -> List[Conversation]:
        """Get user's recent conversations"""
        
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
    
    @staticmethod
    def archive_conversation(db: Session, conversation_id: uuid.UUID) -> Optional[Conversation]:
        """Archive a conversation"""
        
        conversation = db.get(Conversation, conversation_id)
        if conversation:
            conversation.status = ConversationStatus.ARCHIVED
            conversation.updated_at = datetime.utcnow()
            db.add(conversation)
            db.commit()
            db.refresh(conversation)
        
        return conversation
    
    @staticmethod
    def delete_conversation(db: Session, conversation_id: uuid.UUID) -> bool:
        """Soft delete a conversation"""
        
        conversation = db.get(Conversation, conversation_id)
        if conversation:
            conversation.deleted_at = datetime.utcnow()
            conversation.status = ConversationStatus.DELETED
            db.add(conversation)
            db.commit()
            return True
        
        return False
    
    @staticmethod
    def update_conversation_summary(
        db: Session, 
        conversation_id: uuid.UUID, 
        summary: str
    ) -> Optional[Conversation]:
        """Update conversation summary (AI-generated)"""
        
        conversation = db.get(Conversation, conversation_id)
        if conversation:
            conversation.summary = summary
            conversation.updated_at = datetime.utcnow()
            db.add(conversation)
            db.commit()
            db.refresh(conversation)
        
        return conversation 