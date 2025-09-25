from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import asyncio

from bot.shared.bot_manager import bot_manager
from app.core.security import get_current_user
from app.models.user_model import User
from app.models.bot_model import Bot
from app.models.conversation_model import Conversation
from app.models.conversation_message_model import ConversationMessage
from app.schemas.bot_schema import Bot as BotResponse, BotUpdate

bot_router = APIRouter(prefix="/bot", tags=["bot"])


class ChatRequest(BaseModel):
    message: str


class BotTypeRequest(BaseModel):
    bot_type: str  
    message: str


class ChatResponse(BaseModel):
    response: str
    intent: Dict[str, Any]
    recommended_posts: List[Dict[str, Any]]
    total_posts_found: int
    search_successful: bool
    search_method: Optional[str] = None
    error: Optional[str] = None


class EnhancedChatRequest(BaseModel):
    message: str
    use_vector_search: bool = True




@bot_router.post("/chat", response_model=ChatResponse)
async def chat_with_bot(
    request: ChatRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Main Chat Endpoint For The Recommendation Bot
    
    The Bot Will Analyze The User's Message And Provide Personalized Recommendations
    Based On Content From Other Users In The Database.
    """
    try:
        if not request.message.strip():
            raise HTTPException(status_code=400, detail="Message cannot be empty")
        
        # Get Recommendations From The User's Bot Instance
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
    """Health Check Endpoint For The Bot"""
    try:
        # Test AI Connection
        from bot.shared.openrouter_service import openrouter_client
        test_response = openrouter_client.simple_chat("Test")
        
        # Test Database Connection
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


@bot_router.post("/chat/enhanced", response_model=ChatResponse)
async def enhanced_chat_with_bot(
    request: EnhancedChatRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Enhanced Chat Endpoint With Vector Similarity Search
    
    This Endpoint Uses Semantic Search With Embeddings To Find More Relevant
    Content Recommendations Based On User Queries.
    """
    try:
        if not request.message.strip():
            raise HTTPException(status_code=400, detail="Message cannot be empty")
        
        user_id = str(current_user.id)
        
        if request.use_vector_search:
            # Use Enhanced Search Service
            from app.services.enhanced_search_service import create_enhanced_search_service
            from bot.helper.ai_analyzer_service import ai_analyzer
            
            # Analyze User Intent First
            user_intent = ai_analyzer.analyze_user_intent(request.message)
            
            # Create Enhanced Search Service
            search_service = create_enhanced_search_service(user_id)
            
            # Perform Vector-Enhanced Search
            result = await search_service.search_with_vector_similarity(
                request.message, user_intent
            )
            
            return ChatResponse(**result)
        else:
            # Fallback To Traditional Search
            recommendation_bot = bot_manager.get_user_recommendation_bot(user_id)
            result = await recommendation_bot.get_recommendations(
                request.message, user_id
            )
            result["search_method"] = "traditional"
            
            return ChatResponse(**result)
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Enhanced bot error: {str(e)}")


@bot_router.get("/embeddings/stats")
async def get_embedding_statistics(current_user: User = Depends(get_current_user)):
    """Get Statistics About Embedding Processing"""
    try:
        from app.services.embedding_processor import embedding_processor
        
        stats = await embedding_processor.get_embedding_stats()
        return {
            "status": "success",
            "statistics": stats
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting embedding stats: {str(e)}")


@bot_router.post("/embeddings/process")
async def trigger_embedding_processing(
    limit: Optional[int] = None,
    current_user: User = Depends(get_current_user)
):
    """Trigger Background Embedding Processing"""
    try:
        from app.services.embedding_processor import embedding_processor
        
        # Run Processing In Background
        import asyncio
        task = asyncio.create_task(embedding_processor.process_post_embeddings(limit))
        
        return {
            "status": "started",
            "message": f"Embedding processing started for {limit or 'all'} posts",
            "limit": limit
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error starting embedding processing: {str(e)}")


@bot_router.post("/buddy/chat")
async def buddy_chat_endpoint(
    request: ChatRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Chat With The AI Buddy Bot For Normal Conversations
    
    This Bot Is Designed For General Conversation, Advice, Questions,
    And Friendly Chat.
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
    Unified Chat Endpoint That Routes To Either Recommendation Or Buddy Bot
    
    Use bot_type="recommendation" for content recommendations 
    Use bot_type="buddy" for general conversation
    """
    try:
        if not request.message.strip():
            raise HTTPException(status_code=400, detail="Message cannot be empty")
        
        # Use The Bot Manager To Handle The Conversation
        user_id = str(current_user.id)
        result = await bot_manager.chat_with_bot(
            user_id,
            request.bot_type,
            request.message
        )
        
        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Chat error: {str(e)}")



@bot_router.post("/buddy/clear")
async def clear_buddy_conversation(current_user: User = Depends(get_current_user)):
    """Clear The Buddy Bot Conversation History"""
    try:
        user_id = str(current_user.id)
        result = bot_manager.clear_user_conversation(user_id, "buddy")
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error clearing conversation: {str(e)}")


@bot_router.get("/buddy/summary")
async def get_buddy_conversation_summary(current_user: User = Depends(get_current_user)):
    """Get Summary Of Current Buddy Bot Conversation"""
    try:
        user_id = str(current_user.id)
        summary = bot_manager.get_user_conversation_summary(user_id, "buddy")
        return summary
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting summary: {str(e)}")


@bot_router.get("/conversations")
async def get_user_conversations(current_user: User = Depends(get_current_user)):
    """Get User's Conversation History"""
    try:
        from app.services.conversation_service import ConversationService
        from app.db.session import engine
        from sqlmodel import Session
        
        with Session(engine) as db:
            conversations = ConversationService.get_user_conversations(db, current_user.id)
            
            return {
                "conversations": [
                    {
                        "id": str(conv.id),
                        "title": conv.title,
                        "status": conv.status,
                        "message_count": conv.message_count,
                        "last_message_at": conv.last_message_at,
                        "created_at": conv.created_at,
                        "updated_at": conv.updated_at
                    }
                    for conv in conversations
                ],
                "total": len(conversations)
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting conversations: {str(e)}")


@bot_router.get("/conversations/{conversation_id}/messages")
async def get_conversation_messages(
    conversation_id: str,
    current_user: User = Depends(get_current_user)
):
    """Get Messages From A Specific Conversation"""
    try:
        from app.services.conversation_service import ConversationService
        from app.db.session import engine
        from sqlmodel import Session
        import uuid
        
        with Session(engine) as db:
            conv_uuid = uuid.UUID(conversation_id)
            
            # Verify Conversation Belongs To User
            conversation = db.get(Conversation, conv_uuid)
            if not conversation or conversation.user_id != current_user.id:
                raise HTTPException(status_code=404, detail="Conversation not found")
            
            messages = ConversationService.get_conversation_history(db, conv_uuid)
            
            return {
                "conversation_id": conversation_id,
                "messages": [
                    {
                        "id": str(msg.id),
                        "role": msg.role,
                        "content": msg.content,
                        "created_at": msg.created_at,
                        "ai_model_used": msg.ai_model_used,
                        "tokens_used": msg.tokens_used,
                        "response_time_ms": msg.response_time_ms
                    }
                    for msg in messages
                ]
            }
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid conversation ID")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting messages: {str(e)}")


@bot_router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    current_user: User = Depends(get_current_user)
):
    """Delete A Conversation"""
    try:
        from app.services.conversation_service import ConversationService
        from app.db.session import engine
        from sqlmodel import Session
        import uuid
        
        with Session(engine) as db:
            conv_uuid = uuid.UUID(conversation_id)
            
            # Verify Conversation Belongs To User
            conversation = db.get(Conversation, conv_uuid)
            if not conversation or conversation.user_id != current_user.id:
                raise HTTPException(status_code=404, detail="Conversation not found")
            
            success = ConversationService.delete_conversation(db, conv_uuid)
            
            if success:
                return {"message": "Conversation deleted successfully"}
            else:
                raise HTTPException(status_code=500, detail="Failed to delete conversation")
                
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid conversation ID")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error deleting conversation: {str(e)}")



@bot_router.get("/me", response_model=BotResponse)
async def get_my_bot(current_user: User = Depends(get_current_user)):
    """Get The Current User's Bot Information"""
    try:
        user_id = str(current_user.id)
        bot = bot_manager.get_user_database_bot(user_id)
        
        if not bot:
            raise HTTPException(status_code=404, detail="Bot not found")
        
        return BotResponse.model_validate(bot)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting bot: {str(e)}")


@bot_router.put("/me", response_model=BotResponse)
async def update_my_bot(
    bot_update: BotUpdate,
    current_user: User = Depends(get_current_user)
):
    """Update The Current User's Bot Settings"""
    try:
        user_id = str(current_user.id)
        
        # Get Existing Bot First
        bot = bot_manager.get_user_database_bot(user_id)
        if not bot:
            raise HTTPException(status_code=404, detail="Bot not found")
        
        # Update Bot In Database
        from app.db.session import engine
        from sqlmodel import Session
        
        with Session(engine) as db:
            update_data = bot_update.model_dump(exclude_unset=True)
            
            for field, value in update_data.items():
                setattr(bot, field, value)
            
            from datetime import datetime
            bot.updated_at = datetime.utcnow()
            
            db.add(bot)
            db.commit()
            db.refresh(bot)
        
        return BotResponse.model_validate(bot)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error updating bot: {str(e)}")