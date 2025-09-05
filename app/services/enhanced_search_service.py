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
    """Advanced search service with vector similarity and multi-signal ranking"""
    
    def __init__(self, user_id: str):
        self.user_id = user_id
        self.vector_similarity_threshold = 0.7  # Minimum cosine similarity for relevance
        self.max_vector_results = 50  # Limit vector search results
        self.max_final_results = 10   # Final ranked results to return
    
    async def search_with_vector_similarity(
        self, 
        user_message: str, 
        user_intent: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Main search method combining vector similarity with traditional filters
        
        Args:
            user_message: Original user query
            user_intent: Analyzed user intent from AI
            
        Returns:
            Dict with search results and metadata
        """
        try:
            # Step 1: Check cache for similar intents
            intent_hash = redis_cache.generate_intent_hash(user_intent)
            cached_results = await redis_cache.get_cached_search_results(intent_hash)
            
            if cached_results:
                logger.info(f"Returning cached results for intent: {intent_hash}")
                return cached_results
            
            # Step 2: Check for similar cached intents
            similar_intent_hash = await redis_cache.find_similar_cached_intents(user_intent)
            if similar_intent_hash:
                similar_results = await redis_cache.get_cached_search_results(similar_intent_hash)
                if similar_results:
                    logger.info(f"Returning similar cached results: {similar_intent_hash}")
                    # Cache this intent with same results
                    await redis_cache.cache_search_results(intent_hash, similar_results)
                    return similar_results
            
            # Step 3: Generate query embedding
            query_embedding = await cohere_service.generate_embedding(
                user_message, 
                input_type="search_query"
            )
            
            if not query_embedding:
                logger.warning("Failed to generate query embedding, falling back to traditional search")
                return await self._fallback_traditional_search(user_intent)
            
            # Step 4: Vector similarity search
            vector_candidates = await self._vector_similarity_search(query_embedding, user_intent)
            
            if not vector_candidates:
                logger.info("No vector candidates found, trying traditional search")
                traditional_results = await self._fallback_traditional_search(user_intent)
                await self._cache_results(intent_hash, user_intent, traditional_results)
                return traditional_results
            
            # Step 5: Hybrid ranking with multiple signals
            ranked_posts = await self._multi_signal_ranking(
                vector_candidates, user_intent, user_message
            )
            
            # Step 6: Format final results
            final_results = await self._format_search_results(
                ranked_posts, user_message, user_intent
            )
            
            # Step 7: Cache results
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
        Perform vector similarity search using pgvector
        
        Args:
            query_embedding: Query vector from Cohere
            user_intent: User intent for additional filtering
            
        Returns:
            List of candidate posts with similarity scores
        """
        try:
            query_embedding_str = cohere_service.embedding_to_db_format(query_embedding)
            
            with Session(engine) as db:
                # Vector similarity query using cosine distance
                # Note: pgvector uses <=> for cosine distance (0 = identical, 2 = opposite)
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
                
                # Convert similarity threshold to distance threshold
                # Cosine similarity 0.7 -> cosine distance 0.6 (roughly)
                max_distance = 2 * (1 - self.vector_similarity_threshold)
                
                result = db.execute(query, {
                    "query_vector": query_embedding_str,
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
        Re-rank candidates using multiple signals
        
        Args:
            candidates: Posts from vector search
            user_intent: User intent analysis
            user_message: Original query
            
        Returns:
            Re-ranked posts with relevance scores
        """
        try:
            if not candidates:
                return []
            
            user_preferences = await self._get_user_preferences()
            
            for post in candidates:
                # Calculate composite relevance score
                relevance_score = await self._calculate_relevance_score(
                    post, user_intent, user_preferences
                )
                post["final_relevance_score"] = relevance_score
                
                # Add ranking explanation
                post["ranking_factors"] = self._explain_ranking(post, user_intent)
            
            # Sort by final relevance score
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
        Calculate final relevance score using weighted signals
        
        Args:
            post: Post data
            user_intent: User intent
            user_preferences: User preferences
            
        Returns:
            Relevance score between 0.0 and 1.0
        """
        score = 0.0
        
        # Vector similarity (35% weight) - primary signal
        vector_sim = post.get("vector_similarity", 0.0)
        score += 0.35 * vector_sim
        
        # Geographic relevance (20% weight)
        geo_score = self._calculate_geographic_relevance(
            post.get("location", ""), 
            user_intent.get("locations", [])
        )
        score += 0.20 * geo_score
        
        # Content quality (15% weight)
        quality_score = post.get("ai_quality_score", 0.5)
        authenticity_score = post.get("ai_authenticity_score", 0.5)
        content_score = (quality_score + authenticity_score) / 2
        score += 0.15 * content_score
        
        # Social proof (15% weight)
        social_score = self._calculate_social_proof_score(post.get("like_count", 0))
        score += 0.15 * social_score
        
        # Recency (10% weight)
        recency_score = self._calculate_recency_score(post.get("created_at"))
        score += 0.10 * recency_score
        
        # User preference alignment (5% weight)
        preference_score = self._calculate_preference_alignment(post, user_preferences)
        score += 0.05 * preference_score
        
        return min(1.0, max(0.0, score))  # Clamp between 0 and 1
    
    def _calculate_geographic_relevance(self, post_location: str, intent_locations: List[str]) -> float:
        """Calculate geographic relevance score"""
        if not post_location or not intent_locations:
            return 0.5  # Neutral score if no location data
        
        post_location_lower = post_location.lower()
        for intent_location in intent_locations:
            if intent_location.lower() in post_location_lower:
                return 1.0  # Perfect match
            # Partial matching could be improved with geolocation services
        
        return 0.2  # Low score if no geographic match
    
    def _calculate_social_proof_score(self, like_count: int) -> float:
        """Calculate social proof score based on engagement"""
        # Normalize like count to 0-1 scale using log function
        import math
        if like_count <= 0:
            return 0.0
        # Log scale: 1 like = 0.3, 10 likes = 0.6, 100 likes = 0.9
        return min(1.0, math.log10(like_count + 1) / 3)
    
    def _calculate_recency_score(self, created_at: datetime) -> float:
        """Calculate recency score - newer posts get higher scores"""
        if not created_at:
            return 0.5
        
        days_old = (datetime.utcnow() - created_at).days
        # Posts older than 365 days get very low score
        # Recent posts (< 30 days) get high score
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
        """Calculate alignment with user preferences"""
        if not preferences:
            return 0.5
        
        # This is a placeholder - in practice, you'd match against:
        # - Preferred categories
        # - Followed users
        # - Previous interaction patterns
        preferred_categories = preferences.get("categories", [])
        post_categories = post.get("ai_categories", [])
        
        if not preferred_categories or not post_categories:
            return 0.5
        
        # Calculate category overlap
        overlap = set(preferred_categories).intersection(set(post_categories))
        if overlap:
            return len(overlap) / len(set(preferred_categories).union(set(post_categories)))
        
        return 0.3
    
    def _explain_ranking(self, post: Dict[str, Any], user_intent: Dict[str, Any]) -> Dict[str, str]:
        """Generate explanation for why post was ranked"""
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
            # Generate preferences from user's interaction history
            preferences = await self._generate_user_preferences()
            if preferences:
                await redis_cache.cache_user_preferences(self.user_id, preferences)
        
        return preferences or {}
    
    async def _generate_user_preferences(self) -> Dict[str, Any]:
        """Generate user preferences from interaction history"""
        try:
            with Session(engine) as db:
                # Get user's liked posts to infer preferences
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
                
                # Get top preferences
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
        """Format final search results"""
        try:
            # Generate AI response explaining the recommendations
            response = await self._generate_ai_response(ranked_posts, user_message, user_intent)
            
            # Format posts for frontend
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
        """Generate AI response using the existing AI analyzer"""
        try:
            # Use existing AI analyzer to generate response
            response = ai_analyzer.generate_recommendation_response(
                user_message, user_intent, posts
            )
            return response
        except Exception as e:
            logger.error(f"Error generating AI response: {str(e)}")
            return f"I found {len(posts)} relevant posts for you! Check them out for some great insights and experiences from the community."
    
    async def _fallback_traditional_search(self, user_intent: Dict[str, Any]) -> Dict[str, Any]:
        """Fallback to traditional keyword-based search"""
        try:
            from bot.helper.recommendation_service import RecommendationService
            
            # Use existing traditional search
            traditional_service = RecommendationService(self.user_id)
            
            # Create a simple query from intent
            query_parts = []
            if user_intent.get("keywords"):
                query_parts.extend(user_intent["keywords"][:3])  # Top 3 keywords
            if user_intent.get("locations"):
                query_parts.extend(user_intent["locations"][:2])  # Top 2 locations
            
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
        """Cache search results and intent pattern"""
        try:
            # Cache the results
            await redis_cache.cache_search_results(intent_hash, results)
            
            # Cache the intent pattern for similarity matching
            await redis_cache.cache_intent_pattern(user_intent, intent_hash)
            
        except Exception as e:
            logger.error(f"Error caching results: {str(e)}")


# Factory function for creating service instances
def create_enhanced_search_service(user_id: str) -> EnhancedSearchService:
    """Create an enhanced search service instance for a user"""
    return EnhancedSearchService(user_id)