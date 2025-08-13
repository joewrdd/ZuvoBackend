import uuid
from typing import List, Dict, Any, Optional
from datetime import datetime
import time

from bot.shared.openrouter_service import openrouter_client
from app.db.session import engine
from app.services.conversation_service import ConversationService
from app.models.conversation_message_model import MessageRole
from sqlmodel import Session


class BuddyChatService:
    
    def __init__(self, user_id: str):
        self.user_id = user_id
        self.max_history = 10  # Keep last 10 messages for context
    
    def chat(self, user_message: str, user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Have a normal conversation with the user
        
        Args:
            user_message: The user's message
            user_id: Optional user ID for personalization
            
        Returns:
            Dictionary with response and metadata
        """
        start_time = time.time()
        
        with Session(engine) as db:
            try:
                # Get or create conversation
                user_uuid = uuid.UUID(self.user_id)
                
                # Get user's bot (assuming we get it from bot_manager)
                from bot.shared.bot_manager import bot_manager
                bot = bot_manager.get_user_database_bot(self.user_id)
                
                if not bot:
                    raise Exception("Bot not found for user")
                
                conversation = ConversationService.get_or_create_conversation(
                    db, user_uuid, bot.id, "Buddy Chat"
                )
                
                # Save user message
                user_msg = ConversationService.save_message(
                    db, conversation.id, MessageRole.USER, user_message
                )
                
                # Build conversation context from database
                context_messages = self._build_conversation_context_from_db(db, conversation.id, user_message)
                
                # Get AI response
                response = openrouter_client.chat_with_context(context_messages)
                response_time_ms = int((time.time() - start_time) * 1000)
                
                # Save AI response
                ai_msg = ConversationService.save_message(
                    db, 
                    conversation.id, 
                    MessageRole.ASSISTANT, 
                    response,
                    ai_model_used="deepseek/deepseek-chat-v3-0324",
                    response_time_ms=response_time_ms
                )
                
                try:
                    import asyncio
                    from app.services.realtime_notification_service import realtime_notification_service
                    from app.models.user_model import User
                    
                    user = db.get(User, user_uuid)
                    if user:
                        asyncio.create_task(
                            realtime_notification_service.send_bot_message_notification(
                                db=db,
                                user=user,
                                bot_name=bot.name or "AI Assistant",
                                message_preview=response,
                                conversation_id=conversation.id
                            )
                        )
                except Exception as e:
                    # Log error but don't fail the chat operation
                    import logging
                    logger = logging.getLogger(__name__)
                    logger.error(f"Failed to send bot message notification: {e}")
                
                return {
                    "response": response,
                    "bot_type": "buddy",
                    "conversation_id": str(conversation.id),
                    "message_id": str(ai_msg.id),
                    "message_count": conversation.message_count,
                    "success": True
                }
                
            except Exception as e:
                # Still try to save error message if possible
                try:
                    ConversationService.save_message(
                        db, conversation.id, MessageRole.ASSISTANT, 
                        "Sorry, I'm having trouble right now. Can you try again?",
                        message_metadata={"error": str(e)}
                    )
                except:
                    pass
                
                return {
                    "response": "Sorry, I'm having trouble right now. Can you try again?",
                    "bot_type": "buddy", 
                    "error": str(e),
                    "success": False
                }
    
    def _build_conversation_context_from_db(self, db: Session, conversation_id: uuid.UUID, current_message: str) -> List[Dict[str, str]]:
        """Build context messages for the conversation from database"""
        
        # System message to set the bot's personality
        messages = [{
            "role": "system",
            "content": """You are a friendly, helpful AI buddy. You're conversational, supportive, and engaging. 
            You can chat about anything - answer questions, give advice, tell jokes, discuss topics, share knowledge, 
            or just have a casual conversation. Be warm, empathetic, and personable while being helpful and informative.
            Keep responses conversational and not too long unless the user asks for detailed information.
            Use emojis occasionally but don't overdo it."""
        }]
        
        # Get recent conversation history from database (excluding the current message we just saved)
        recent_messages = ConversationService.get_conversation_history(
            db, conversation_id, self.max_history * 2  # Get more since we'll filter
        )
        
        # Add messages to context (skip the last user message since it's the current one)
        for message in recent_messages[:-1]:  # Skip the most recent (current user message)
            messages.append({
                "role": message.role,
                "content": message.content
            })
        
        # Add current message
        messages.append({"role": "user", "content": current_message})
        
        return messages
    
    def clear_conversation(self):
        """Clear the conversation history by archiving current conversations"""
        with Session(engine) as db:
            try:
                user_uuid = uuid.UUID(self.user_id)
                
                # Get user's bot
                from bot.shared.bot_manager import bot_manager
                bot = bot_manager.get_user_database_bot(self.user_id)
                
                if bot:
                    # Get active conversations and archive them
                    conversations = ConversationService.get_user_conversations(db, user_uuid, limit=50)
                    
                    archived_count = 0
                    for conversation in conversations:
                        if conversation.bot_id == bot.id and conversation.status.value == "active":
                            ConversationService.archive_conversation(db, conversation.id)
                            archived_count += 1
                    
                    return {
                        "message": f"Conversation cleared! Archived {archived_count} conversations. Ready for a fresh chat! 😊",
                        "archived_count": archived_count
                    }
                
                return {"message": "No active conversations found to clear."}
                
            except Exception as e:
                return {"message": "Error clearing conversation", "error": str(e)}
    
    def get_conversation_summary(self) -> Dict[str, Any]:
        """Get a summary of the current conversation"""
        with Session(engine) as db:
            try:
                user_uuid = uuid.UUID(self.user_id)
                
                # Get user's bot
                from bot.shared.bot_manager import bot_manager
                bot = bot_manager.get_user_database_bot(self.user_id)
                
                if not bot:
                    return {
                        "total_exchanges": 0,
                        "recent_topics": [],
                        "conversation_active": False
                    }
                
                # Get active conversation
                conversation = ConversationService.get_or_create_conversation(
                    db, user_uuid, bot.id, "Buddy Chat"
                )
                
                # Get recent messages for topics
                recent_messages = ConversationService.get_conversation_history(
                    db, conversation.id, limit=6  # Get last 3 exchanges (6 messages)
                )
                
                # Extract user topics from recent messages
                recent_topics = [
                    msg.content[:50] + "..." if len(msg.content) > 50 else msg.content
                    for msg in recent_messages
                    if msg.role == MessageRole.USER
                ][-3:]  # Last 3 user messages
                
                return {
                    "total_exchanges": conversation.message_count // 2,  # Divide by 2 since each exchange has user + assistant message
                    "recent_topics": recent_topics,
                    "conversation_active": conversation.message_count > 0
                }
                
            except Exception as e:
                return {
                    "total_exchanges": 0,
                    "recent_topics": [],
                    "conversation_active": False,
                    "error": str(e)
                }


