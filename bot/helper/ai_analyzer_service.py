import re
import json
from typing import List, Dict, Any, Tuple, Optional
from bot.shared.openrouter_service import openrouter_client


class AIAnalyzer:
    """AI-Powered Content Analyzer For Understanding User Intent And Post Content"""
    
    def __init__(self):
        pass
    
    def analyze_user_intent(self, user_message: str) -> Dict[str, Any]:
        """Analyze User Message To Extract Intent, Keywords, And Location Preferences"""
        
        analysis_prompt = f"""
        Analyze This User Message And Extract Structured Information:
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
            # Clean The Response To Ensure It's Valid JSON
            response = response.strip()
            if response.startswith("```json"):
                response = response.replace("```json", "").replace("```", "").strip()
            
            analysis = json.loads(response)
            return analysis
        except Exception as e:
            # Fallback Analysis Using Simple Regex
            return self._fallback_intent_analysis(user_message)
    
    def analyze_posts_relevance(self, user_intent: Dict[str, Any], posts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Analyze How Relevant Posts Are To User Intent And Rank Them"""
        
        if not posts:
            return []
        
        # Create A Detailed Prompt For Post Analysis
        posts_summary = []
        for i, post in enumerate(posts[:10]):  # Limit To First 10 For Analysis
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
            # Clean The Response
            response = response.strip()
            if response.startswith("```json"):
                response = response.replace("```json", "").replace("```", "").strip()
            
            analysis = json.loads(response)
            
            # Apply Rankings To Original Posts
            ranked_posts = []
            for rank_info in analysis.get("ranked_posts", []):
                post_index = rank_info["index"]
                if post_index < len(posts):
                    post = posts[post_index].copy()
                    post["relevance_score"] = rank_info.get("relevance_score", 0.5)
                    post["relevance_reason"] = rank_info.get("relevance_reason", "")
                    post["recommended"] = rank_info.get("recommended", False)
                    ranked_posts.append(post)
            
            # Sort By Relevance Score
            ranked_posts.sort(key=lambda x: x.get("relevance_score", 0), reverse=True)
            return ranked_posts
            
        except Exception as e:
            # Fallback: Return Posts With Basic Scoring
            return self._fallback_post_ranking(user_intent, posts)
    
    def generate_recommendation_response(self, user_message: str, user_intent: Dict[str, Any], ranked_posts: List[Dict[str, Any]]) -> str:
        """Generate A Personalized Recommendation Response"""
        
        if not ranked_posts:
            return self._generate_no_results_response(user_intent)
        
        # Take Only Highly Relevant Posts (score > 0.7) & Limit To Top 3
        highly_relevant_posts = [post for post in ranked_posts if post.get("relevance_score", 0) > 0.7]
        top_posts = highly_relevant_posts[:3] 
        
        # Create Context For Response Generation
        posts_context = []
        for post in top_posts:
            posts_context.append({
                "username": post["username"],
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
        3. ONLY mention users whose posts are DIRECTLY relevant to what the user asked about
        4. If a user's post doesn't match the user's specific request, DON'T mention them at all
        5. Briefly highlights the most relevant users and what makes them worth checking out
        6. Encourages the user to check their profiles for more details
        7. Ends with an encouraging/inspiring note
        
        RELEVANCE RULE:
        - Only mention users whose posts directly relate to the user's specific question/interest
        - If user asks about Bali, only mention users who posted about Bali
        - If user asks about coffee, only mention users who posted about coffee
        - Do NOT suggest tangentially related content (e.g., don't suggest Santorini when user asks about Bali)
        
        CRITICAL USERNAME FORMATTING RULE:
        - When mentioning users, ONLY use the 'username' field from the data with @ symbol
        - Format: @username (e.g., @mr.peets, @toffeenutmaster, @johndoe)
        - NEVER create display names or use any other naming format
        - NEVER use asterisks around usernames (*username* is forbidden)
        - Example: "Check out @mr.peets's experience with coffee shops!"
        - The username field is the ONLY way to reference users
        
        Keep it conversational, enthusiastic, and personal. Mention specific usernames and what they shared.
        Don't make it too long - aim for 3-4 sentences.
        Use emojis appropriately but don't overdo it.
        """
        
        try:
            response = openrouter_client.simple_chat(response_prompt)
            cleaned_response = self._clean_response(response.strip())
            return cleaned_response
        except Exception as e:
            return self._generate_fallback_response(user_intent, top_posts)
    
    def _clean_response(self, response: str) -> str:
        """Clean up AI response to remove debug-like prefixes and notes"""
        prefixes_to_remove = [
            "**Response:**",
            "Response:",
            "**Answer:**", 
            "Answer:",
            "**Output:**",
            "Output:",
            "**Result:**",
            "Result:"
        ]
        
        cleaned = response
        for prefix in prefixes_to_remove:
            if cleaned.startswith(prefix):
                cleaned = cleaned[len(prefix):].strip()
        

        import re
        cleaned = re.sub(r'\s*\*?\(Note:.*?\)\*?\s*$', '', cleaned, flags=re.IGNORECASE | re.DOTALL)
        cleaned = re.sub(r'\s*\*?\(Explanation:.*?\)\*?\s*$', '', cleaned, flags=re.IGNORECASE | re.DOTALL)
        cleaned = re.sub(r'\s*\*?\(Following.*?\)\*?\s*$', '', cleaned, flags=re.IGNORECASE | re.DOTALL)
        cleaned = re.sub(r'\s*\*?\(Strictly.*?\)\*?\s*$', '', cleaned, flags=re.IGNORECASE | re.DOTALL)
        
        cleaned = cleaned.strip('* \n')
        
        return cleaned
    
    def _fallback_intent_analysis(self, message: str) -> Dict[str, Any]:
        """Simple Regex-Based Fallback For Intent Analysis"""
        message_lower = message.lower()
        
        # Basic Keyword Detection
        travel_keywords = ["travel", "trip", "visit", "go to", "tokyo", "japan", "paris", "vacation", "holiday"]
        lifestyle_keywords = ["build", "villa", "house", "greek", "style", "design", "architecture"]
        
        keywords = []
        locations = []
        
        # Extract Potential Locations (Capitalized Words)
        potential_locations = re.findall(r'\b[A-Z][a-z]+\b', message)
        
        # Determine Intent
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
        """Simple Fallback Ranking Based On Keyword Matching And Relevance"""
        user_keywords = intent.get("keywords", [])
        user_locations = intent.get("locations", [])
        
        for post in posts:
            score = 0.0  # Start with 0, must earn relevance
            
            if post.get("location") and user_locations:
                for loc in user_locations:
                    if loc.lower() in post["location"].lower():
                        score += 0.8  # Very high score for location match
                        break
            
            post_content = post.get("content", "").lower()
            keyword_matches = sum(1 for keyword in user_keywords if keyword.lower() in post_content)
            if keyword_matches > 0:
                score += 0.3 * (keyword_matches / len(user_keywords))
            
            if post.get("like_count", 0) > 10:
                score += 0.1
            
            post["relevance_score"] = score
            post["relevance_reason"] = f"Score: {score:.2f} - Location/content match"
            post["recommended"] = score > 0.7  
        
        return sorted(posts, key=lambda x: x.get("relevance_score", 0), reverse=True)
    
    def _generate_no_results_response(self, intent: Dict[str, Any]) -> str:
        """Generate Response When No Relevant Posts Are Found"""
        category = intent.get("intent_category", "topic")
        return f"I'd love to help you with {category}! I couldn't find users who have shared about this specific topic yet, but keep an eye out - our community is always growing and sharing new experiences! Feel free to ask me about something else or try a different topic!"
    
    def _generate_fallback_response(self, intent: Dict[str, Any], posts: List[Dict[str, Any]]) -> str:
        """Generate Fallback Response If AI Generation Fails"""
        if not posts:
            return self._generate_no_results_response(intent)
        
        usernames = [f"@{post['username']}" for post in posts[:3]]
        category = intent.get("intent_category", "topic")
        
        return f"Great question about {category}! I found some users who might inspire you: {', '.join(usernames)}. Check out their profiles to see their posts and experiences! They've shared some really interesting content that might be exactly what you're looking for!"


ai_analyzer = AIAnalyzer() 