from typing import Dict, Any, List, Optional
import uuid
from datetime import datetime
from bot.helper.bot_service import bot_db_service
from bot.helper.ai_analyzer_service import ai_analyzer
from app.services.conversation_service import ConversationService
from app.models.conversation_message_model import MessageRole
from app.models.conversation_model import ConversationBotType
from app.db.session import engine
from sqlmodel import Session


class RecommendationService:
    """Main Recommendation Service That Orchestrates User Intent Analysis And Content Recommendations"""
    
    def __init__(self, user_id: str):
        self.user_id = user_id
        self._conversation_id = None
    
    def _get_db(self) -> Session:
        """Get database session"""
        return Session(engine)
    
    def _get_or_create_conversation(self) -> uuid.UUID:
        """Get or create conversation for this recommendation session"""
        if self._conversation_id:
            return self._conversation_id
        
        with self._get_db() as db:
            # Get user's bot first
            from app.models.bot_model import Bot
            from sqlmodel import select
            
            user_uuid = uuid.UUID(self.user_id)
            bot = db.exec(
                select(Bot).where(
                    Bot.user_id == user_uuid,
                    Bot.deleted_at.is_(None)
                )
            ).first()
            
            if not bot:
                raise ValueError(f"No bot found for user {self.user_id}")
            
            conversation = ConversationService.get_or_create_conversation(
                db, user_uuid, bot.id, "Recommendation Chat", ConversationBotType.RECOMMENDATION
            )
            self._conversation_id = conversation.id
            return self._conversation_id
    
    def _save_conversation_messages(self, user_message: str, bot_response: str, response_metadata: Dict[str, Any] = None):
        """Save conversation messages to persistent storage"""
        try:
            conversation_id = self._get_or_create_conversation()
            
            with self._get_db() as db:
                # Save user message
                ConversationService.save_message(
                    db=db,
                    conversation_id=conversation_id,
                    role=MessageRole.USER,
                    content=user_message
                )
                
                # Save bot response
                ConversationService.save_message(
                    db=db,
                    conversation_id=conversation_id,
                    role=MessageRole.ASSISTANT,
                    content=bot_response,
                    ai_model_used="recommendation_service",
                    message_metadata=response_metadata
                )
                
        except Exception as e:
            print(f"Error saving conversation messages: {e}")
    
    def get_conversation_history(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent conversation history"""
        try:
            if not self._conversation_id:
                return []
            
            with self._get_db() as db:
                messages = ConversationService.get_conversation_history(
                    db, self._conversation_id, limit
                )
                
                return [
                    {
                        "role": msg.role,
                        "content": msg.content,
                        "timestamp": msg.created_at.isoformat(),
                        "metadata": msg.message_metadata
                    }
                    for msg in messages
                ]
                
        except Exception as e:
            print(f"Error getting conversation history: {e}")
            return []
    
    def clear_conversation_history(self) -> bool:
        """Clear/archive current conversation"""
        try:
            if not self._conversation_id:
                return True
            
            with self._get_db() as db:
                ConversationService.archive_conversation(db, self._conversation_id)
                self._conversation_id = None
                return True
                
        except Exception as e:
            print(f"Error clearing conversation history: {e}")
            return False

    async def get_recommendations(self, user_message: str, current_user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Main Method To Get Personalized Recommendations Based On User Message
        
        Args:
            user_message: The user's message/query
            current_user_id: Optional current user ID for personalization (defaults to instance user_id)
            
        Returns:
            Dictionary containing response and metadata
        """
        
        # Use Instance User_id If Current_user_id Is Not Provided
        effective_user_id = current_user_id or self.user_id
        
        try:
            # Step 1: Analyze User Intent
            print("Analyzing user intent...")
            user_intent = ai_analyzer.analyze_user_intent(user_message)
            
            # Step 2: Search For Relevant Posts Based On Intent
            print("Searching for relevant posts...")
            relevant_posts = await self._search_posts_by_intent(user_intent)
            
            # Step 3: AI-Rank Posts By Relevance
            print("Ranking posts by relevance...")
            ranked_posts = ai_analyzer.analyze_posts_relevance(user_intent, relevant_posts)
            
            # Step 4: Generate Personalized Response
            print("Generating personalized response...")
            response = ai_analyzer.generate_recommendation_response(
                user_message, user_intent, ranked_posts
            )
            
            # Step 5: Save Conversation To Persistent History
            response_metadata = {
                "intent": user_intent,
                "posts_found": len(relevant_posts),
                "recommended_posts": ranked_posts[:5]
            }
            
            self._save_conversation_messages(user_message, response, response_metadata)
            
            return {
                "response": response,
                "intent": user_intent,
                "recommended_posts": ranked_posts[:5],  
                "total_posts_found": len(relevant_posts),
                "search_successful": True,
                "conversation_id": str(self._conversation_id) if self._conversation_id else None
            }
            
        except Exception as e:
            print(f"========= Error In Recommendation Service: {type(e).__name__}: {e} ==========")
            import traceback
            print(f"Full traceback: {traceback.format_exc()}")
            return {
                "response": self._generate_error_response(user_message),
                "intent": {},
                "recommended_posts": [],
                "total_posts_found": 0,
                "search_successful": False,
                "error": str(e)
            }
    
    # --- Search For Posts Based On Analyzed User Intent ---
    async def _search_posts_by_intent(self, intent: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Search For Posts Based On Analyzed User Intent"""
        
        all_posts = []
        
        # Extract Search Parameters
        keywords = intent.get("keywords", [])
        locations = intent.get("locations", [])
        intent_category = intent.get("intent_category", "")
        
        # Search By Locations If Mentioned
        if locations:
            print(f"🌍 Searching posts by locations: {locations}")
            location_posts = bot_db_service.search_posts_by_location(locations, limit=15)
            all_posts.extend(location_posts)
        
        # Search By Content Keywords
        if keywords:
            # Filter out very common words
            meaningful_keywords = [kw for kw in keywords if len(kw) > 3 and 
                                 kw not in ["want", "like", "feel", "going", "think", "really"]]
            
            if meaningful_keywords:
                print(f"Searching posts by keywords: {meaningful_keywords}")
                keyword_posts = bot_db_service.search_posts_by_content(meaningful_keywords, limit=15)
                all_posts.extend(keyword_posts)
        
        # Get Popular Posts For The Category
        if intent_category and intent_category != "other":
            category_keywords = self._get_category_keywords(intent_category)
            if category_keywords:
                print(f"📈 Searching popular posts for category: {intent_category}")
                popular_posts = bot_db_service.get_popular_posts_by_keywords(category_keywords, limit=10)
                all_posts.extend(popular_posts)
        
        # Remove Duplicates Based On Post_id
        seen_ids = set()
        unique_posts = []
        for post in all_posts:
            if post["post_id"] not in seen_ids:
                unique_posts.append(post)
                seen_ids.add(post["post_id"])
        
        print(f"-----Found {len(unique_posts)} unique posts-----")
        return unique_posts
    
    # --- Get Relevant Keywords For Different Intent Categories ---
    def _get_category_keywords(self, category: str) -> List[str]:
        """Get Relevant Keywords For Different Intent Categories"""
        
        category_keywords = {
            "travel": ["travel", "trip", "vacation", "visit", "explore", "journey", "adventure", "tourism", "destination"],
            "lifestyle": ["lifestyle", "life", "living", "home", "design", "style", "inspiration", "goals"],
            "food": ["food", "restaurant", "recipe", "cooking", "dining", "cuisine", "chef", "meal"],
            "fashion": ["fashion", "style", "outfit", "clothing", "designer", "trend", "look", "wear"],
            "fitness": ["fitness", "workout", "exercise", "gym", "training", "health", "sport", "active"],
            "art": ["art", "artist", "painting", "creative", "design", "gallery", "artwork", "culture"],
            "music": ["music", "concert", "song", "band", "artist", "performance", "festival", "sound"],
            "technology": ["tech", "technology", "gadget", "software", "app", "digital", "innovation"],
            "business": ["business", "entrepreneur", "startup", "work", "career", "professional", "success"]
        }
        
        return category_keywords.get(category, [])
    
    # --- Generate A Friendly Error Response ---
    def _generate_error_response(self, user_message: str) -> str:
        """Generate A Friendly Error Response"""
        return ("Oops! I had a little trouble processing that request. "
                "But I'm still here to help! Try asking me about travel destinations, "
                "lifestyle inspiration, or anything else you're curious about!")
    
    # --- Get Some Quick Suggestions For Users Who Aren't Sure What To Ask ---
    def get_quick_suggestions(self) -> Dict[str, Any]:
        """Get Some Quick Suggestions For Users Who Aren't Sure What To Ask"""
        
        try:
            # Get Some Recent Popular Posts With Media
            recent_posts = bot_db_service.get_recent_posts_with_media(limit=10)
            
            suggestions = [
                "I want to travel to Japan - any recommendations?",
                "Looking for home design inspiration",
                "Show me some fitness motivation from other users",
                "I'm thinking about trying a new cuisine",
                "Need some lifestyle inspiration"
            ]
            
            return {
                "suggestions": suggestions,
                "recent_highlights": recent_posts[:3],
                "message": "Not sure what to ask? Try one of these suggestions or tell me about something you're interested in!"
            }
            
        except Exception as e:
            return {
                "suggestions": [
                    "Tell me about your interests!",
                    "What are you planning to do?",
                    "Looking for some inspiration?"
                ],
                "recent_highlights": [],
                "message": "Hi! I'm here to help you discover content from other users. What are you interested in?"
            }


