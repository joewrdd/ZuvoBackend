from typing import Dict, Any, Optional
import uuid
from datetime import datetime

from bot.buddy.buddy_chat_service import BuddyChatService
from bot.helper.recommendation_service import RecommendationService

# Database imports
from app.db.session import engine
from app.models.bot_model import Bot, BotMode, BotStatus
from app.models.user_model import User
from sqlmodel import Session, select


class BotManager:
    """Manages per-user bot instances for privacy and personalization"""
    
    def __init__(self):
        self.user_bots: Dict[str, Dict[str, Any]] = {}  # user_id -> {buddy: BuddyBot, recommendation: RecommendationBot}

    def _get_db(self) -> Session:
        """Get database session"""
        return Session(engine)

    def _get_or_create_database_bot(self, user_id: str) -> Bot:
        """Get or create a database Bot record for the user (one-to-one)"""
        with self._get_db() as db:
            user_uuid = uuid.UUID(user_id)
            
            # Try to find existing bot
            bot = db.exec(
                select(Bot).where(
                    Bot.user_id == user_uuid,
                    Bot.deleted_at.is_(None)
                )
            ).first()
            
            if bot:
                return bot
            
            # Create new bot if none exists
            user = db.get(User, user_uuid)
            if not user:
                raise ValueError(f"User {user_id} not found")
            
            bot = Bot(
                user_id=user_uuid,
                name=f"{user.first_name}'s AI Assistant",
                current_mode=BotMode.BUDDY,
                status=BotStatus.ACTIVE
            )
            
            db.add(bot)
            db.commit()
            db.refresh(bot)
            return bot

    def _update_bot_interaction(self, user_id: str, bot_type: str):
        """Update database bot interaction statistics"""
        with self._get_db() as db:
            user_uuid = uuid.UUID(user_id)
            bot = db.exec(
                select(Bot).where(
                    Bot.user_id == user_uuid,
                    Bot.deleted_at.is_(None)
                )
            ).first()
            
            if bot:
                bot.last_interaction_at = datetime.utcnow()
                bot.total_messages += 1
                # Update current mode based on usage
                if bot_type == "buddy":
                    bot.current_mode = BotMode.BUDDY
                elif bot_type == "recommendation":
                    bot.current_mode = BotMode.RECOMMENDATION
                
                db.add(bot)
                db.commit()

    def get_user_database_bot(self, user_id: str) -> Optional[Bot]:
        """Get the database Bot record for a user"""
        try:
            return self._get_or_create_database_bot(user_id)
        except Exception:
            return None
    
    def get_user_buddy_bot(self, user_id: str) -> BuddyChatService:
        """Get or create a buddy bot instance for a specific user"""
        # Ensure database bot exists
        self._get_or_create_database_bot(user_id)
        
        if user_id not in self.user_bots:
            self.user_bots[user_id] = {}
        
        if 'buddy' not in self.user_bots[user_id]:
            self.user_bots[user_id]['buddy'] = BuddyChatService(user_id)
        
        return self.user_bots[user_id]['buddy']
    
    def get_user_recommendation_bot(self, user_id: str) -> RecommendationService:
        """Get or create a recommendation bot instance for a specific user"""
        # Ensure database bot exists
        self._get_or_create_database_bot(user_id)
        
        if user_id not in self.user_bots:
            self.user_bots[user_id] = {}
        
        if 'recommendation' not in self.user_bots[user_id]:
            self.user_bots[user_id]['recommendation'] = RecommendationService(user_id)
        
        return self.user_bots[user_id]['recommendation']
    
    def chat_with_bot(self, user_id: str, bot_type: str, message: str) -> Dict[str, Any]:
        """
        Unified chat interface that routes to the appropriate user bot
        
        Args:
            user_id: The user's unique identifier
            bot_type: "buddy" or "recommendation"
            message: The user's message
            
        Returns:
            Bot response with metadata
        """
        try:
            if bot_type == "buddy":
                buddy_bot = self.get_user_buddy_bot(user_id)
                result = buddy_bot.chat(message, user_id)
            elif bot_type == "recommendation":
                recommendation_bot = self.get_user_recommendation_bot(user_id)
                # Note: recommendation service needs to be updated to be async
                import asyncio
                result = asyncio.run(recommendation_bot.get_recommendations(message, user_id))
            else:
                raise ValueError(f"Invalid bot_type: {bot_type}. Use 'buddy' or 'recommendation'")
            
            # Update database bot interaction statistics
            self._update_bot_interaction(user_id, bot_type)
            
            return result
        except Exception as e:
            # Still try to log the interaction attempt
            try:
                self._update_bot_interaction(user_id, bot_type)
            except:
                pass  # Don't let db errors block the main error
            raise e
    
    def clear_user_conversation(self, user_id: str, bot_type: Optional[str] = None) -> Dict[str, Any]:
        """
        Clear conversation history for a user's bot(s)
        
        Args:
            user_id: The user's unique identifier
            bot_type: "buddy", "recommendation", or None (clears all)
            
        Returns:
            Confirmation message
        """
        if user_id not in self.user_bots:
            return {"message": "No conversation history found", "cleared": False}
        
        if bot_type == "buddy":
            if 'buddy' in self.user_bots[user_id]:
                self.user_bots[user_id]['buddy'].clear_conversation()
            return {"message": "Buddy conversation cleared!", "cleared": True}
        
        elif bot_type == "recommendation":
            if 'recommendation' in self.user_bots[user_id]:
                # Recommendation bot doesn't have persistent history, but we can reset the instance
                self.user_bots[user_id]['recommendation'] = RecommendationService(user_id)
            return {"message": "Recommendation bot reset!", "cleared": True}
        
        else:  # Clear all
            self.user_bots[user_id] = {}
            return {"message": "All conversation history cleared!", "cleared": True}
    
    def get_user_conversation_summary(self, user_id: str, bot_type: str) -> Dict[str, Any]:
        """Get conversation summary for a user's bot"""
        if user_id not in self.user_bots or bot_type not in self.user_bots[user_id]:
            return {
                "total_exchanges": 0,
                "recent_topics": [],
                "conversation_active": False,
                "bot_type": bot_type
            }
        
        if bot_type == "buddy":
            buddy_bot = self.user_bots[user_id]['buddy']
            summary = buddy_bot.get_conversation_summary()
            summary["bot_type"] = "buddy"
            return summary
        
        elif bot_type == "recommendation":
            # Recommendation bot doesn't maintain conversation history
            return {
                "total_exchanges": 0,
                "recent_topics": ["Content recommendations"],
                "conversation_active": False,
                "bot_type": "recommendation",
                "note": "Recommendation bot provides stateless responses"
            }
        
        return {"error": f"Invalid bot_type: {bot_type}"}
    
    def get_active_users_count(self) -> Dict[str, Any]:
        """Get statistics about active bot users"""
        buddy_users = sum(1 for user_bots in self.user_bots.values() if 'buddy' in user_bots)
        recommendation_users = sum(1 for user_bots in self.user_bots.values() if 'recommendation' in user_bots)
        
        return {
            "total_users": len(self.user_bots),
            "buddy_users": buddy_users,
            "recommendation_users": recommendation_users
        }
    
    def cleanup_inactive_bots(self, max_users: int = 1000):
        """Clean up bot instances if too many users (memory management)"""
        if len(self.user_bots) > max_users:
            # Keep only the most recent users (simple FIFO cleanup)
            # In production, you might want more sophisticated cleanup based on last_used timestamps
            users_to_remove = len(self.user_bots) - max_users
            for _ in range(users_to_remove):
                self.user_bots.pop(next(iter(self.user_bots)))


# Global bot manager instance
bot_manager = BotManager() 