import re
import json
from typing import List, Dict, Any, Tuple, Optional
from bot.shared.openrouter_service import openrouter_client


class AIAnalyzer:
    """AI-powered content analyzer for understanding user intent and post content"""
    
    def __init__(self):
        pass
    
    def analyze_user_intent(self, user_message: str) -> Dict[str, Any]:
        """Analyze user message to extract intent, keywords, and location preferences"""
        
        analysis_prompt = f"""
        Analyze this user message and extract structured information:
        User message: "{user_message}"
        
        Please provide a JSON response with the following structure:
        {{
            "intent_category": "travel|lifestyle|food|fashion|fitness|art|music|technology|business|other",
            "action_type": "planning|inspiration|advice|recommendation|general_chat",
            "keywords": ["list", "of", "relevant", "keywords"],
            "locations": ["any", "mentioned", "locations"],
            "sentiment": "excited|curious|planning|casual|specific",
            "specificity": "high|medium|low",
            "summary": "brief summary of what the user wants"
        }}
        
        Extract keywords that would help find relevant posts. Include synonyms and related terms.
        For locations, include cities, countries, regions, or any geographic references.
        
        Only respond with valid JSON, no additional text.
        """
        
        try:
            response = openrouter_client.simple_chat(analysis_prompt)
            # Clean the response to ensure it's valid JSON
            response = response.strip()
            if response.startswith("```json"):
                response = response.replace("```json", "").replace("```", "").strip()
            
            analysis = json.loads(response)
            return analysis
        except Exception as e:
            # Fallback analysis using simple regex
            return self._fallback_intent_analysis(user_message)
    
    def analyze_posts_relevance(self, user_intent: Dict[str, Any], posts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Analyze how relevant posts are to user intent and rank them"""
        
        if not posts:
            return []
        
        # Create a detailed prompt for post analysis
        posts_summary = []
        for i, post in enumerate(posts[:10]):  # Limit to first 10 for analysis
            posts_summary.append({
                "index": i,
                "username": post["username"],
                "content": post["content"][:200] + "..." if len(post["content"]) > 200 else post["content"],
                "location": post.get("location", ""),
                "like_count": post.get("like_count", 0),
                "has_media": len(post.get("media_urls", [])) > 0
            })
        
        analysis_prompt = f"""
        User Intent: {user_intent}
        
        Posts to analyze: {json.dumps(posts_summary, indent=2)}
        
        Analyze each post's relevance to the user's intent. Consider:
        - Content similarity to user's interests
        - Location relevance
        - Quality indicators (likes, media presence)
        - Authenticity of experience (does it seem like genuine experience vs. generic content)
        
        Provide a JSON response with this structure:
        {{
            "ranked_posts": [
                {{
                    "index": 0,
                    "relevance_score": 0.85,
                    "relevance_reason": "User visited Tokyo and shared authentic experience with photos",
                    "recommended": true
                }}
            ],
            "overall_match_quality": "excellent|good|fair|poor"
        }}
        
        Only respond with valid JSON, no additional text.
        """
        
        try:
            response = openrouter_client.simple_chat(analysis_prompt)
            # Clean the response
            response = response.strip()
            if response.startswith("```json"):
                response = response.replace("```json", "").replace("```", "").strip()
            
            analysis = json.loads(response)
            
            # Apply rankings to original posts
            ranked_posts = []
            for rank_info in analysis.get("ranked_posts", []):
                post_index = rank_info["index"]
                if post_index < len(posts):
                    post = posts[post_index].copy()
                    post["relevance_score"] = rank_info.get("relevance_score", 0.5)
                    post["relevance_reason"] = rank_info.get("relevance_reason", "")
                    post["recommended"] = rank_info.get("recommended", False)
                    ranked_posts.append(post)
            
            # Sort by relevance score
            ranked_posts.sort(key=lambda x: x.get("relevance_score", 0), reverse=True)
            return ranked_posts
            
        except Exception as e:
            # Fallback: return posts with basic scoring
            return self._fallback_post_ranking(user_intent, posts)
    
    def generate_recommendation_response(self, user_message: str, user_intent: Dict[str, Any], ranked_posts: List[Dict[str, Any]]) -> str:
        """Generate a personalized recommendation response"""
        
        if not ranked_posts:
            return self._generate_no_results_response(user_intent)
        
        # Take top 3-5 most relevant posts
        top_posts = ranked_posts[:5]
        
        # Create context for response generation
        posts_context = []
        for post in top_posts:
            posts_context.append({
                "username": post["username"],
                "name": f"{post['first_name']} {post['last_name']}",
                "content_preview": post["content"][:150] + "..." if len(post["content"]) > 150 else post["content"],
                "location": post.get("location", ""),
                "like_count": post.get("like_count", 0),
                "has_photos": len(post.get("media_urls", [])) > 0,
                "relevance_reason": post.get("relevance_reason", "")
            })
        
        response_prompt = f"""
        User said: "{user_message}"
        User intent: {user_intent.get('summary', '')}
        
        Relevant posts found: {json.dumps(posts_context, indent=2)}
        
        Generate a friendly, enthusiastic response that:
        1. Acknowledges the user's interest/plan
        2. Mentions you found some users who have experience with this
        3. Briefly highlights 2-3 most relevant users and what makes them worth checking out
        4. Encourages the user to check their profiles for more details
        5. Ends with an encouraging/inspiring note
        
        Keep it conversational, enthusiastic, and personal. Mention specific usernames and what they shared.
        Don't make it too long - aim for 3-4 sentences.
        Use emojis appropriately but don't overdo it.
        """
        
        try:
            response = openrouter_client.simple_chat(response_prompt)
            return response.strip()
        except Exception as e:
            return self._generate_fallback_response(user_intent, top_posts)
    
    def _fallback_intent_analysis(self, message: str) -> Dict[str, Any]:
        """Simple regex-based fallback for intent analysis"""
        message_lower = message.lower()
        
        # Basic keyword detection
        travel_keywords = ["travel", "trip", "visit", "go to", "tokyo", "japan", "paris", "vacation", "holiday"]
        lifestyle_keywords = ["build", "villa", "house", "greek", "style", "design", "architecture"]
        
        keywords = []
        locations = []
        
        # Extract potential locations (capitalized words)
        potential_locations = re.findall(r'\b[A-Z][a-z]+\b', message)
        
        # Determine intent
        intent_category = "other"
        if any(keyword in message_lower for keyword in travel_keywords):
            intent_category = "travel"
        elif any(keyword in message_lower for keyword in lifestyle_keywords):
            intent_category = "lifestyle"
        
        return {
            "intent_category": intent_category,
            "action_type": "recommendation",
            "keywords": message.lower().split(),
            "locations": potential_locations,
            "sentiment": "curious",
            "specificity": "medium",
            "summary": f"User interested in {intent_category}"
        }
    
    def _fallback_post_ranking(self, intent: Dict[str, Any], posts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Simple fallback ranking based on like count and keyword matching"""
        for post in posts:
            score = 0.5  # Base score
            
            # Boost for likes
            if post.get("like_count", 0) > 10:
                score += 0.2
            
            # Boost for location match
            if post.get("location") and any(loc.lower() in post["location"].lower() 
                                          for loc in intent.get("locations", [])):
                score += 0.3
            
            post["relevance_score"] = score
            post["relevance_reason"] = "Matched based on content and engagement"
            post["recommended"] = score > 0.6
        
        return sorted(posts, key=lambda x: x.get("relevance_score", 0), reverse=True)
    
    def _generate_no_results_response(self, intent: Dict[str, Any]) -> str:
        """Generate response when no relevant posts are found"""
        category = intent.get("intent_category", "topic")
        return f"I'd love to help you with {category}! 🤔 I couldn't find users who have shared about this specific topic yet, but keep an eye out - our community is always growing and sharing new experiences! Feel free to ask me about something else or try a different topic! 🌟"
    
    def _generate_fallback_response(self, intent: Dict[str, Any], posts: List[Dict[str, Any]]) -> str:
        """Generate fallback response if AI generation fails"""
        if not posts:
            return self._generate_no_results_response(intent)
        
        usernames = [post["username"] for post in posts[:3]]
        category = intent.get("intent_category", "topic")
        
        return f"Great question about {category}! 🎉 I found some users who might inspire you: {', '.join(usernames)}. Check out their profiles to see their posts and experiences! They've shared some really interesting content that might be exactly what you're looking for! ✨"


# Global instance
ai_analyzer = AIAnalyzer() 