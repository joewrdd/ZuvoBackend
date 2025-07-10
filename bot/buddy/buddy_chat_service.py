from typing import List, Dict, Any, Optional
from bot.shared.openrouter_service import openrouter_client


class BuddyChatService:
    """Simple conversational AI buddy bot service"""
    
    def __init__(self):
        self.conversation_history = []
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
        try:
            # Build conversation context
            context_messages = self._build_conversation_context(user_message)
            
            # Get AI response
            response = openrouter_client.chat_with_context(context_messages)
            
            # Update conversation history
            self._update_conversation_history(user_message, response)
            
            return {
                "response": response,
                "bot_type": "buddy",
                "conversation_id": len(self.conversation_history),
                "success": True
            }
            
        except Exception as e:
            return {
                "response": "Sorry, I'm having trouble right now. Can you try again? 😅",
                "bot_type": "buddy", 
                "error": str(e),
                "success": False
            }
    
    def _build_conversation_context(self, current_message: str) -> List[Dict[str, str]]:
        """Build context messages for the conversation"""
        
        # System message to set the bot's personality
        messages = [{
            "role": "system",
            "content": """You are a friendly, helpful AI buddy. You're conversational, supportive, and engaging. 
            You can chat about anything - answer questions, give advice, tell jokes, discuss topics, share knowledge, 
            or just have a casual conversation. Be warm, empathetic, and personable while being helpful and informative.
            Keep responses conversational and not too long unless the user asks for detailed information.
            Use emojis occasionally but don't overdo it."""
        }]
        
        # Add recent conversation history for context
        for entry in self.conversation_history[-self.max_history:]:
            messages.append({"role": "user", "content": entry["user"]})
            messages.append({"role": "assistant", "content": entry["bot"]})
        
        # Add current message
        messages.append({"role": "user", "content": current_message})
        
        return messages
    
    def _update_conversation_history(self, user_message: str, bot_response: str):
        """Update the conversation history"""
        self.conversation_history.append({
            "user": user_message,
            "bot": bot_response
        })
        
        # Keep only recent conversations
        if len(self.conversation_history) > self.max_history:
            self.conversation_history = self.conversation_history[-self.max_history:]
    
    def clear_conversation(self):
        """Clear the conversation history"""
        self.conversation_history = []
        return {"message": "Conversation cleared! Ready for a fresh chat! 😊"}
    
    def get_conversation_summary(self) -> Dict[str, Any]:
        """Get a summary of the current conversation"""
        return {
            "total_exchanges": len(self.conversation_history),
            "recent_topics": [entry["user"][:50] + "..." if len(entry["user"]) > 50 else entry["user"] 
                            for entry in self.conversation_history[-3:]],
            "conversation_active": len(self.conversation_history) > 0
        }


# Global instance
buddy_chat_service = BuddyChatService() 