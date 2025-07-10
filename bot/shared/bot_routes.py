from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import asyncio

from bot.helper.recommendation_service import recommendation_service
from bot.buddy.buddy_chat_service import buddy_chat_service  

# Create router for bot endpoints
bot_router = APIRouter(prefix="/bot", tags=["bot"])


class ChatRequest(BaseModel):
    message: str
    user_id: Optional[str] = None


class BotTypeRequest(BaseModel):
    bot_type: str  # "recommendation" or "buddy"
    message: str
    user_id: Optional[str] = None


class ChatResponse(BaseModel):
    response: str
    intent: Dict[str, Any]
    recommended_posts: List[Dict[str, Any]]
    total_posts_found: int
    search_successful: bool
    error: Optional[str] = None


class SuggestionsResponse(BaseModel):
    suggestions: List[str]
    recent_highlights: List[Dict[str, Any]]
    message: str


@bot_router.post("/chat", response_model=ChatResponse)
async def chat_with_bot(request: ChatRequest):
    """
    Main chat endpoint for the bot
    
    The bot will analyze the user's message and provide personalized recommendations
    based on content from other users in the database.
    """
    try:
        if not request.message.strip():
            raise HTTPException(status_code=400, detail="Message cannot be empty")
        
        # Get recommendations from the bot
        result = await recommendation_service.get_recommendations(
            request.message, 
            request.user_id
        )
        
        return ChatResponse(**result)
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Bot error: {str(e)}")


@bot_router.get("/suggestions", response_model=SuggestionsResponse)
async def get_suggestions():
    """
    Get conversation suggestions and recent highlights
    
    Useful for showing users what they can ask the bot about.
    """
    try:
        suggestions = recommendation_service.get_quick_suggestions()
        return SuggestionsResponse(**suggestions)
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting suggestions: {str(e)}")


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
async def buddy_chat_endpoint(request: ChatRequest):
    """
    Chat with the AI buddy bot for normal conversations
    
    This bot is designed for general conversation, advice, questions,
    and friendly chat.
    """
    try:
        if not request.message.strip():
            raise HTTPException(status_code=400, detail="Message cannot be empty")
        
        result = buddy_chat_service.chat(
            request.message,
            request.user_id
        )
        
        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Buddy bot error: {str(e)}")


@bot_router.post("/unified/chat")
async def unified_chat_endpoint(request: BotTypeRequest):
    """
    Unified chat endpoint that routes to either recommendation or buddy bot
    
    Use bot_type="recommendation" for content recommendations
    Use bot_type="buddy" for general conversation
    """
    try:
        if not request.message.strip():
            raise HTTPException(status_code=400, detail="Message cannot be empty")
        
        if request.bot_type == "recommendation":
            result = await recommendation_service.get_recommendations(
                request.message,
                request.user_id
            )
        elif request.bot_type == "buddy":
            result = buddy_chat_service.chat(
                request.message,
                request.user_id
            )
        else:
            raise HTTPException(
                status_code=400, 
                detail=f"Invalid bot_type: {request.bot_type}. Use 'recommendation' or 'buddy'"
            )
        
        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Chat error: {str(e)}")


@bot_router.post("/buddy/clear")
async def clear_buddy_conversation(user_id: Optional[str] = None):
    """Clear the buddy bot conversation history"""
    try:
        result = buddy_chat_service.clear_conversation()
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error clearing conversation: {str(e)}")


@bot_router.get("/buddy/summary")
async def get_buddy_conversation_summary(user_id: Optional[str] = None):
    """Get summary of current buddy bot conversation"""
    try:
        summary = buddy_chat_service.get_conversation_summary()
        return summary
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting summary: {str(e)}") 