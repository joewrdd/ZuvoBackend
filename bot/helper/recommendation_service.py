from typing import Dict, Any, List, Optional
from bot.helper.bot_service import bot_db_service
from bot.helper.ai_analyzer_service import ai_analyzer


class RecommendationService:
    """Main Recommendation Service That Orchestrates User Intent Analysis And Content Recommendations"""
    
    def __init__(self, user_id: str):
        self.user_id = user_id
    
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
            
            return {
                "response": response,
                "intent": user_intent,
                "recommended_posts": ranked_posts[:5],  
                "total_posts_found": len(relevant_posts),
                "search_successful": True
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
    
    def _generate_error_response(self, user_message: str) -> str:
        """Generate A Friendly Error Response"""
        return ("Oops! I had a little trouble processing that request. 😅 "
                "But I'm still here to help! Try asking me about travel destinations, "
                "lifestyle inspiration, or anything else you're curious about! 🌟")
    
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
                "message": "Not sure what to ask? Try one of these suggestions or tell me about something you're interested in! 🚀"
            }
            
        except Exception as e:
            return {
                "suggestions": [
                    "Tell me about your interests!",
                    "What are you planning to do?",
                    "Looking for some inspiration?"
                ],
                "recent_highlights": [],
                "message": "Hi! I'm here to help you discover content from other users. What are you interested in? 😊"
            }


