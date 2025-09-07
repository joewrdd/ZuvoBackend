import asyncio
import logging
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from sqlmodel import Session, select, text
from sqlalchemy import func, desc, and_, or_

from app.db.session import engine
from app.models.post_model import Post
from app.models.user_model import User
from app.services.cohere_service import cohere_service
from app.services.redis_cache_service import redis_cache
from bot.helper.ai_analyzer_service import ai_analyzer

logger = logging.getLogger(__name__)


class EnhancedSearchService:
    """Advanced Search Service With Vector Similarity And Multi-Signal Ranking"""
    
    def __init__(self, user_id: str):
        self.user_id = user_id
        self.vector_similarity_threshold = 0.7  # --- Minimum Cosine Similarity For Relevance ---
        self.max_vector_results = 50  # --- Limit Vector Search Results ---
        self.max_final_results = 10   # --- Final Ranked Results To Return ---
    
    # --- Search With Vector Similarity ---
    async def search_with_vector_similarity(
        self, 
        user_message: str, 
        user_intent: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Main Search Method Combining Vector Similarity With Traditional Filters
        
        Args:
            user_message: Original User Query
            user_intent: Analyzed User Intent From AI
            
        Returns:
            Dict With Search Results And Metadata
        """
        try:
            # Step 1: Check Cache For Similar Intents
            intent_hash = redis_cache.generate_intent_hash(user_intent)
            cached_results = await redis_cache.get_cached_search_results(intent_hash)
            
            if cached_results:
                logger.info(f"Returning cached results for intent: {intent_hash}")
                return cached_results
            
            # Step 2: Check For Similar Cached Intents
            similar_intent_hash = await redis_cache.find_similar_cached_intents(user_intent)
            if similar_intent_hash:
                similar_results = await redis_cache.get_cached_search_results(similar_intent_hash)
                if similar_results:
                    logger.info(f"Returning similar cached results: {similar_intent_hash}")
                    # Cache This Intent With Same Results
                    await redis_cache.cache_search_results(intent_hash, similar_results)
                    return similar_results
            
            # Step 3: Generate Query Embedding
            query_embedding = await cohere_service.generate_embedding(
                user_message, 
                input_type="search_query"
            )
            
            if not query_embedding:
                logger.warning("Failed to generate query embedding, falling back to traditional search")
                # --- Fallback To Traditional Search ---
                return await self._fallback_traditional_search(user_intent)
            
            # Step 4: Vector Similarity Search
            vector_candidates = await self._vector_similarity_search(query_embedding, user_intent)
            
            if not vector_candidates:
                logger.info("No Vector Candidates Found, Trying Traditional Search")
                traditional_results = await self._fallback_traditional_search(user_intent)
                await self._cache_results(intent_hash, user_intent, traditional_results)
                return traditional_results
            
            # Step 5: Hybrid Ranking With Multiple Signals
            ranked_posts = await self._multi_signal_ranking(
                vector_candidates, user_intent, user_message
            )
            
            # Step 6: Format Final Results
            final_results = await self._format_search_results(
                ranked_posts, user_message, user_intent
            )
            
            # Step 7: Cache Results
            await self._cache_results(intent_hash, user_intent, final_results)
            
            return final_results
            
        except Exception as e:
            logger.error(f"Error in enhanced search: {str(e)}")
            return await self._fallback_traditional_search(user_intent)
    
    async def _vector_similarity_search(
        self, 
        query_embedding: List[float], 
        user_intent: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Perform Vector Similarity Search Using pgvector
        
        Args:
            query_embedding: Query Vector From Cohere
            user_intent: User Intent For Additional Filtering
            
        Returns:
            List Of Candidate Posts With Similarity Scores
        """
        try:
            
            with Session(engine) as db:
                # Vector Similarity Query Using Cosine Distance
                query = text("""
                    SELECT 
                        p.id,
                        p.content,
                        p.location,
                        p.media_urls,
                        p.ai_categories,
                        p.ai_quality_score,
                        p.ai_sentiment_score,
                        p.ai_authenticity_score,
                        p.created_at,
                        u.username,
                        u.first_name,
                        u.last_name,
                        (p.content_embedding <=> :query_vector) as similarity_distance,
                        (1 - (p.content_embedding <=> :query_vector) / 2) as similarity_score,
                        COUNT(l.id) as like_count
                    FROM post p
                    JOIN "user" u ON p.user_id = u.id
                    LEFT JOIN "like" l ON l.likeable_id = p.id AND l.likeable_type = 'post'
                    WHERE 
                        p.deleted_at IS NULL 
                        AND p.visibility = 'public'
                        AND p.content_embedding IS NOT NULL
                        AND (p.content_embedding <=> :query_vector) < :max_distance
                    GROUP BY p.id, u.id
                    ORDER BY similarity_score DESC, like_count DESC
                    LIMIT :limit
                """)
                
                # Convert Similarity Threshold To Distance Threshold
                max_distance = 2 * (1 - self.vector_similarity_threshold)
                
                result = db.execute(query, {
                    "query_vector": query_embedding,
                    "max_distance": max_distance,
                    "limit": self.max_vector_results
                })
                
                candidates = []
                for row in result:
                    post_data = {
                        "post_id": str(row.id),
                        "content": row.content,
                        "location": row.location,
                        "media_urls": row.media_urls or [],
                        "ai_categories": row.ai_categories or [],
                        "ai_quality_score": row.ai_quality_score or 0.0,
                        "ai_sentiment_score": row.ai_sentiment_score or 0.0,
                        "ai_authenticity_score": row.ai_authenticity_score or 0.0,
                        "created_at": row.created_at,
                        "username": row.username,
                        "first_name": row.first_name,
                        "last_name": row.last_name,
                        "like_count": row.like_count,
                        "vector_similarity": float(row.similarity_score),
                        "similarity_distance": float(row.similarity_distance)
                    }
                    candidates.append(post_data)
                
                logger.info(f"Vector search found {len(candidates)} candidates")
                return candidates
                
        except Exception as e:
            logger.error(f"Error in vector similarity search: {str(e)}")
            return []
    
    async def _multi_signal_ranking(
        self,
        candidates: List[Dict[str, Any]],
        user_intent: Dict[str, Any],
        user_message: str
    ) -> List[Dict[str, Any]]:
        """
        Re-rank Candidates Using Multiple Signals
        
        Args:
            candidates: Posts From Vector Search
            user_intent: User Intent Analysis
            user_message: Original query
            
        Returns:
            Re-ranked Posts With Relevance Scores
        """
        try:
            if not candidates:
                return []
            
            user_preferences = await self._get_user_preferences()
            
            for post in candidates:
                # --- Calculate Composite Relevance Score ---
                relevance_score = await self._calculate_relevance_score(
                    post, user_intent, user_preferences
                )
                post["final_relevance_score"] = relevance_score
                
                # --- Add Ranking Explanation ---
                post["ranking_factors"] = self._explain_ranking(post, user_intent)
            
            # --- Sort By Final Relevance Score ---
            ranked_posts = sorted(
                candidates, 
                key=lambda x: x["final_relevance_score"], 
                reverse=True
            )
            
            return ranked_posts[:self.max_final_results]
            
        except Exception as e:
            logger.error(f"Error in multi-signal ranking: {str(e)}")
            return candidates[:self.max_final_results]
    
    async def _calculate_relevance_score(
        self,
        post: Dict[str, Any],
        user_intent: Dict[str, Any],
        user_preferences: Dict[str, Any]
    ) -> float:
        """
        Calculate Final Relevance Score Using Weighted Signals
        
        Args:
            post: Post data
            user_intent: User intent
            user_preferences: User preferences
            
        Returns:
            Relevance score between 0.0 and 1.0
        """
        score = 0.0
        
        # Vector Similarity (35% Weight) - Primary Signal
        vector_sim = post.get("vector_similarity", 0.0)
        score += 0.35 * vector_sim
        
        # Geographic Relevance (20% Weight)
        geo_score = self._calculate_geographic_relevance(
            post.get("location", ""), 
            user_intent.get("locations", [])
        )
        score += 0.20 * geo_score
        
        # Content Quality (15% Weight)
        quality_score = post.get("ai_quality_score", 0.5)
        authenticity_score = post.get("ai_authenticity_score", 0.5)
        content_score = (quality_score + authenticity_score) / 2
        score += 0.15 * content_score
        
        # Social Proof (15% Weight)
        social_score = self._calculate_social_proof_score(post.get("like_count", 0))
        score += 0.15 * social_score
        
        # Recency (10% Weight)
        recency_score = self._calculate_recency_score(post.get("created_at"))
        score += 0.10 * recency_score
        
        # User Preference Alignment (5% Weight)
        preference_score = self._calculate_preference_alignment(post, user_preferences)
        score += 0.05 * preference_score
        
        return min(1.0, max(0.0, score))  # Clamp Between 0 And 1
    
    def _calculate_geographic_relevance(self, post_location: str, intent_locations: List[str]) -> float:
        """Calculate Geographic Relevance Score"""
        if not post_location or not intent_locations:
            return 0.5  # Neutral Score If No Location Data
        
        post_location_lower = post_location.lower()
        for intent_location in intent_locations:
            if intent_location.lower() in post_location_lower:
                return 1.0  # Perfect Match
            # Partial Matching Could Be Improved With Geolocation Services
        
        return 0.2  # Low Score If No Geographic Match
    
    def _calculate_social_proof_score(self, like_count: int) -> float:
        """Calculate Social Proof Score Based On Engagement"""
        # Normalize Like Count To 0-1 Scale Using Log Function
        import math
        if like_count <= 0:
            return 0.0
        # Log Scale: 1 Like = 0.3, 10 Likes = 0.6, 100 Likes = 0.9
        return min(1.0, math.log10(like_count + 1) / 3)
    
    def _calculate_recency_score(self, created_at: datetime) -> float:
        """Calculate Recency Score - Newer Posts Get Higher Scores"""
        if not created_at:
            return 0.5
        
        days_old = (datetime.utcnow() - created_at).days
        # Posts Older Than 365 Days Get Very Low Score
        # Recent Posts (< 30 Days) Get High Score
        if days_old <= 7:
            return 1.0
        elif days_old <= 30:
            return 0.8
        elif days_old <= 90:
            return 0.6
        elif days_old <= 180:
            return 0.4
        else:
            return 0.2
    
    def _calculate_preference_alignment(self, post: Dict[str, Any], preferences: Dict[str, Any]) -> float:
        """Calculate Alignment With User Preferences"""
        if not preferences:
            return 0.5
        
        # This Is A Placeholder - In Practice, You'd Match Against:
        # - Preferred Categories
        # - Followed Users
        # - Previous Interaction Patterns
        preferred_categories = preferences.get("categories", [])
        post_categories = post.get("ai_categories", [])
        
        if not preferred_categories or not post_categories:
            return 0.5
        
        # Calculate Category Overlap
        overlap = set(preferred_categories).intersection(set(post_categories))
        if overlap:
            return len(overlap) / len(set(preferred_categories).union(set(post_categories)))
        
        return 0.3
    
    def _explain_ranking(self, post: Dict[str, Any], user_intent: Dict[str, Any]) -> Dict[str, str]:
        """Generate Explanation For Why Post Was Ranked"""
        factors = {}
        
        vector_sim = post.get("vector_similarity", 0.0)
        if vector_sim > 0.8:
            factors["high_similarity"] = f"Very similar content (similarity: {vector_sim:.2f})"
        elif vector_sim > 0.6:
            factors["good_similarity"] = f"Good content match (similarity: {vector_sim:.2f})"
        
        if post.get("like_count", 0) > 10:
            factors["popular"] = f"Popular post with {post['like_count']} likes"
        
        if post.get("ai_quality_score", 0) > 0.7:
            factors["high_quality"] = "High-quality content detected"
        
        locations = user_intent.get("locations", [])
        post_location = post.get("location", "")
        if locations and post_location:
            for location in locations:
                if location.lower() in post_location.lower():
                    factors["location_match"] = f"Matches location: {location}"
                    break
        
        return factors
    
    async def _get_user_preferences(self) -> Dict[str, Any]:
        """Get cached user preferences"""
        preferences = await redis_cache.get_cached_user_preferences(self.user_id)
        
        if not preferences:
            # Generate Preferences From User's Interaction History
            preferences = await self._generate_user_preferences()
            if preferences:
                await redis_cache.cache_user_preferences(self.user_id, preferences)
        
        return preferences or {}
    
    async def _generate_user_preferences(self) -> Dict[str, Any]:
        """Generate User Preferences From Interaction History"""
        try:
            with Session(engine) as db:
                # Get User's Liked Posts To Infer Preferences
                query = text("""
                    SELECT p.ai_categories, p.location, COUNT(*) as interaction_count
                    FROM post p
                    JOIN "like" l ON l.likeable_id = p.id AND l.likeable_type = 'post'
                    JOIN "user" u ON l.user_id = u.id
                    WHERE u.id = :user_id 
                        AND p.ai_categories IS NOT NULL
                        AND p.deleted_at IS NULL
                    GROUP BY p.ai_categories, p.location
                    ORDER BY interaction_count DESC
                    LIMIT 20
                """)
                
                result = db.execute(query, {"user_id": self.user_id})
                
                category_counts = {}
                location_counts = {}
                
                for row in result:
                    if row.ai_categories:
                        for category in row.ai_categories:
                            category_counts[category] = category_counts.get(category, 0) + row.interaction_count
                    
                    if row.location:
                        location_counts[row.location] = location_counts.get(row.location, 0) + row.interaction_count
                
                # Get Top Preferences
                top_categories = sorted(category_counts.items(), key=lambda x: x[1], reverse=True)[:5]
                top_locations = sorted(location_counts.items(), key=lambda x: x[1], reverse=True)[:3]
                
                return {
                    "categories": [cat for cat, _ in top_categories],
                    "locations": [loc for loc, _ in top_locations],
                    "generated_at": datetime.utcnow().isoformat()
                }
                
        except Exception as e:
            logger.error(f"Error generating user preferences: {str(e)}")
            return {}
    
    async def _format_search_results(
        self,
        ranked_posts: List[Dict[str, Any]],
        user_message: str,
        user_intent: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Format Final Search Results"""
        try:
            # Generate AI Response Explaining The Recommendations
            response = await self._generate_ai_response(ranked_posts, user_message, user_intent)
            
            # Format Posts For Frontend
            formatted_posts = []
            for post in ranked_posts:
                formatted_post = {
                    "post_id": post["post_id"],
                    "username": post["username"],
                    "first_name": post["first_name"],
                    "last_name": post["last_name"],
                    "content": post["content"],
                    "location": post["location"],
                    "media_urls": post["media_urls"],
                    "like_count": post["like_count"],
                    "created_at": post["created_at"].isoformat() if post["created_at"] else None,
                    "relevance_score": post.get("final_relevance_score", 0.0),
                    "relevance_reason": post.get("ranking_factors", {}),
                    "vector_similarity": post.get("vector_similarity", 0.0)
                }
                formatted_posts.append(formatted_post)
            
            return {
                "response": response,
                "intent": user_intent,
                "recommended_posts": formatted_posts,
                "total_posts_found": len(formatted_posts),
                "search_successful": True,
                "search_method": "vector_enhanced",
                "search_metadata": {
                    "vector_similarity_threshold": self.vector_similarity_threshold,
                    "max_results": self.max_final_results,
                    "cache_used": False
                }
            }
            
        except Exception as e:
            logger.error(f"Error formatting search results: {str(e)}")
            return {
                "response": "I found some relevant posts for you!",
                "intent": user_intent,
                "recommended_posts": ranked_posts,
                "total_posts_found": len(ranked_posts),
                "search_successful": True,
                "error": str(e)
            }
    
    async def _generate_ai_response(
        self,
        posts: List[Dict[str, Any]],
        user_message: str,
        user_intent: Dict[str, Any]
    ) -> str:
            """Generate AI Response Using The Existing AI Analyzer"""
        try:
            # Use Existing AI Analyzer To Generate Response
            response = ai_analyzer.generate_recommendation_response(
                user_message, user_intent, posts
            )
            return response
        except Exception as e:
            logger.error(f"Error generating AI response: {str(e)}")
            return f"I found {len(posts)} relevant posts for you! Check them out for some great insights and experiences from the community."
    
    async def _fallback_traditional_search(self, user_intent: Dict[str, Any]) -> Dict[str, Any]:
        """Fallback To Traditional Keyword-Based Search"""
        try:
            from bot.helper.recommendation_service import RecommendationService
            
            # Use Existing Traditional Search
            traditional_service = RecommendationService(self.user_id)
            
            # Create A Simple Query From Intent
            query_parts = []
            if user_intent.get("keywords"):
                query_parts.extend(user_intent["keywords"][:3])  # Top 3 Keywords
            if user_intent.get("locations"):
                query_parts.extend(user_intent["locations"][:2])  # Top 2 Locations
            
            simple_query = " ".join(query_parts) if query_parts else "lifestyle inspiration"
            
            result = await traditional_service.get_recommendations(simple_query, self.user_id)
            result["search_method"] = "traditional_fallback"
            return result
            
        except Exception as e:
            logger.error(f"Error in fallback search: {str(e)}")
            return {
                "response": "I'm having trouble finding relevant posts right now. Please try again!",
                "intent": user_intent,
                "recommended_posts": [],
                "total_posts_found": 0,
                "search_successful": False,
                "error": str(e)
            }
    
    async def _cache_results(
        self,
        intent_hash: str,
        user_intent: Dict[str, Any],
        results: Dict[str, Any]
    ):
        """Cache Search Results And Intent Pattern"""
        try:
            # Cache The Results
            await redis_cache.cache_search_results(intent_hash, results)
            
            # Cache The Intent Pattern For Similarity Matching
            await redis_cache.cache_intent_pattern(user_intent, intent_hash)
            
        except Exception as e:
            logger.error(f"Error caching results: {str(e)}")


def create_enhanced_search_service(user_id: str) -> EnhancedSearchService:
    return EnhancedSearchService(user_id)