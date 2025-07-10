from typing import Dict, Any, Optional
from bot.buddy.buddy_chat_service import BuddyChatService
from bot.helper.recommendation_service import RecommendationService


class BotManager:
    """Manages per-user bot instances for privacy and personalization"""
    
    def __init__(self):
        self.user_bots: Dict[str, Dict[str, Any]] = {}  # user_id -> {buddy: BuddyBot, recommendation: RecommendationBot}
    
    def get_user_buddy_bot(self, user_id: str) -> BuddyChatService:
        """Get or create a buddy bot instance for a specific user"""
        if user_id not in self.user_bots:
            self.user_bots[user_id] = {}
        
        if 'buddy' not in self.user_bots[user_id]:
            self.user_bots[user_id]['buddy'] = BuddyChatService(user_id)
        
        return self.user_bots[user_id]['buddy']
    
    def get_user_recommendation_bot(self, user_id: str) -> RecommendationService:
        """Get or create a recommendation bot instance for a specific user"""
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
        if bot_type == "buddy":
            buddy_bot = self.get_user_buddy_bot(user_id)
            return buddy_bot.chat(message, user_id)
        elif bot_type == "recommendation":
            recommendation_bot = self.get_user_recommendation_bot(user_id)
            # Note: recommendation service needs to be updated to be async
            import asyncio
            return asyncio.run(recommendation_bot.get_recommendations(message, user_id))
        else:
            raise ValueError(f"Invalid bot_type: {bot_type}. Use 'buddy' or 'recommendation'")
    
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