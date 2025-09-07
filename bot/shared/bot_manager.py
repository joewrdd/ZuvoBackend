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
    """Manages Per-User Bot Instances For Privacy And Personalization"""
    
    def __init__(self):
        self.user_bots: Dict[str, Dict[str, Any]] = {} 

    def _get_db(self) -> Session:
        """Get Database Session"""
        return Session(engine)

    def _get_or_create_database_bot(self, user_id: str) -> Bot:
        """Get or create a database Bot record for the user (one-to-one)"""
        with self._get_db() as db:
            user_uuid = uuid.UUID(user_id)
            
            # Try To Find Existing Bot
            bot = db.exec(
                select(Bot).where(
                    Bot.user_id == user_uuid,
                    Bot.deleted_at.is_(None)
                )
            ).first()
            
            if bot:
                return bot
            
            # Create New Bot If None Exists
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
        """Update Database Bot Interaction Statistics"""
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
                # Update Current Mode Based On Usage
                if bot_type == "buddy":
                    bot.current_mode = BotMode.BUDDY
                elif bot_type == "recommendation":
                    bot.current_mode = BotMode.RECOMMENDATION
                
                db.add(bot)
                db.commit()

    def get_user_database_bot(self, user_id: str) -> Optional[Bot]:
        """Get The Database Bot Record For A User"""
        try:
            return self._get_or_create_database_bot(user_id)
        except Exception:
            return None
    
    def get_user_buddy_bot(self, user_id: str) -> BuddyChatService:
        """Get Or Create A Buddy Bot Instance For A Specific User"""
        # Ensure Database Bot Exists
        self._get_or_create_database_bot(user_id)
        
        if user_id not in self.user_bots:
            self.user_bots[user_id] = {}
        
        if 'buddy' not in self.user_bots[user_id]:
            self.user_bots[user_id]['buddy'] = BuddyChatService(user_id)
        
        return self.user_bots[user_id]['buddy']
    
    def get_user_recommendation_bot(self, user_id: str) -> RecommendationService:
        """Get Or Create A Recommendation Bot Instance For A Specific User"""
        # Ensure Database Bot Exists
        self._get_or_create_database_bot(user_id)
        
        if user_id not in self.user_bots:
            self.user_bots[user_id] = {}
        
        if 'recommendation' not in self.user_bots[user_id]:
            self.user_bots[user_id]['recommendation'] = RecommendationService(user_id)
        
        return self.user_bots[user_id]['recommendation']
    
    def chat_with_bot(self, user_id: str, bot_type: str, message: str) -> Dict[str, Any]:
        """
        Unified Chat Interface That Routes To The Appropriate User Bot
        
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
                # Note: Recommendation Service Needs To Be Updated To Be Async (TODO: Update Recommendation Service To Be Async)
                import asyncio
                result = asyncio.run(recommendation_bot.get_recommendations(message, user_id))
            else:
                raise ValueError(f"Invalid bot_type: {bot_type}. Use 'buddy' or 'recommendation'")
            
            # Update Database Bot Interaction Statistics
            self._update_bot_interaction(user_id, bot_type)
            
            return result
        except Exception as e:
            # Still Try To Log The Interaction Attempt
            try:
                self._update_bot_interaction(user_id, bot_type)
            except:
                pass  # Don't Let Db Errors Block The Main Error
            raise e
    
    def clear_user_conversation(self, user_id: str, bot_type: Optional[str] = None) -> Dict[str, Any]:
        """
        Clear Conversation History For A User's Bot(s)
        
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
                # Recommendation Bot Doesn't Have Persistent History, But We Can Reset The Instance (TODO: Update Recommendation Service To Have Persistent History)
                self.user_bots[user_id]['recommendation'] = RecommendationService(user_id)
            return {"message": "Recommendation bot reset!", "cleared": True}
        
        else:  # Clear All
            self.user_bots[user_id] = {}
            return {"message": "All conversation history cleared!", "cleared": True}
    
    def get_user_conversation_summary(self, user_id: str, bot_type: str) -> Dict[str, Any]:
        """Get Conversation Summary For A User's Bot"""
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
            # Recommendation Bot Doesn't Maintain Conversation History
            return {
                "total_exchanges": 0,
                "recent_topics": ["Content recommendations"],
                "conversation_active": False,
                "bot_type": "recommendation",
                "note": "Recommendation bot provides stateless responses"
            }
        
        return {"error": f"Invalid bot_type: {bot_type}"}
    
    def get_active_users_count(self) -> Dict[str, Any]:
        """Get Statistics About Active Bot Users"""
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
            # Keep Only The Most Recent Users (Simple FIFO Cleanup)
            users_to_remove = len(self.user_bots) - max_users
            for _ in range(users_to_remove):
                self.user_bots.pop(next(iter(self.user_bots)))


bot_manager = BotManager() 