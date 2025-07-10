from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import asyncio

from bot.shared.bot_manager import bot_manager
from app.core.security import get_current_user
from app.models.user_model import User   

# Create router for bot endpoints
bot_router = APIRouter(prefix="/bot", tags=["bot"])


class ChatRequest(BaseModel):
    message: str


class BotTypeRequest(BaseModel):
    bot_type: str  # "recommendation" or "buddy"
    message: str


class ChatResponse(BaseModel):
    response: str
    intent: Dict[str, Any]
    recommended_posts: List[Dict[str, Any]]
    total_posts_found: int
    search_successful: bool
    error: Optional[str] = None




@bot_router.post("/chat", response_model=ChatResponse)
async def chat_with_bot(
    request: ChatRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Main chat endpoint for the recommendation bot
    
    The bot will analyze the user's message and provide personalized recommendations
    based on content from other users in the database.
    """
    try:
        if not request.message.strip():
            raise HTTPException(status_code=400, detail="Message cannot be empty")
        
        # Get recommendations from the user's bot instance
        user_id = str(current_user.id)
        recommendation_bot = bot_manager.get_user_recommendation_bot(user_id)
        result = await recommendation_bot.get_recommendations(
            request.message, 
            user_id
        )
        
        return ChatResponse(**result)
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Bot error: {str(e)}")




@bot_router.get("/health")
async def bot_health_check():
    """Health check endpoint for the bot"""
    try:
        # Test AI connection
        from bot.shared.openrouter_service import openrouter_client
        test_response = openrouter_client.simple_chat("Test")
        
        # Test database connection
        from bot.helper.bot_service import bot_db_service
        recent_posts = bot_db_service.get_recent_posts_with_media(limit=1)
        
        return {
            "status": "healthy",
            "ai_connected": True,
            "database_connected": True,
            "message": "Bot is ready to help users!"
        }
        
    except Exception as e:
        return {
            "status": "unhealthy",
            "ai_connected": False,
            "database_connected": False,
            "error": str(e),
            "message": "Bot is experiencing issues"
        }


@bot_router.post("/buddy/chat")
async def buddy_chat_endpoint(
    request: ChatRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Chat with the AI buddy bot for normal conversations
    
    This bot is designed for general conversation, advice, questions,
    and friendly chat.
    """
    try:
        if not request.message.strip():
            raise HTTPException(status_code=400, detail="Message cannot be empty")
        
        user_id = str(current_user.id)
        buddy_bot = bot_manager.get_user_buddy_bot(user_id)
        result = buddy_bot.chat(
            request.message,
            user_id
        )
        
        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Buddy bot error: {str(e)}")


@bot_router.post("/unified/chat")
async def unified_chat_endpoint(
    request: BotTypeRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Unified chat endpoint that routes to either recommendation or buddy bot
    
    Use bot_type="recommendation" for content recommendations
    Use bot_type="buddy" for general conversation
    """
    try:
        if not request.message.strip():
            raise HTTPException(status_code=400, detail="Message cannot be empty")
        
        # Use the bot manager to handle the conversation
        user_id = str(current_user.id)
        result = bot_manager.chat_with_bot(
            user_id,
            request.bot_type,
            request.message
        )
        
        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Chat error: {str(e)}")


@bot_router.post("/buddy/clear")
async def clear_buddy_conversation(current_user: User = Depends(get_current_user)):
    """Clear the buddy bot conversation history"""
    try:
        user_id = str(current_user.id)
        result = bot_manager.clear_user_conversation(user_id, "buddy")
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error clearing conversation: {str(e)}")


@bot_router.get("/buddy/summary")
async def get_buddy_conversation_summary(current_user: User = Depends(get_current_user)):
    """Get summary of current buddy bot conversation"""
    try:
        user_id = str(current_user.id)
        summary = bot_manager.get_user_conversation_summary(user_id, "buddy")
        return summary
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting summary: {str(e)}") 