import json
import logging
import hashlib
from typing import Any, Dict, List, Optional, Union
from datetime import datetime, timedelta
import redis.asyncio as redis
from app.core.config import settings

logger = logging.getLogger(__name__)


class RedisCacheService:
    """Redis-based caching service for search results and embeddings"""
    
    def __init__(self):
        self.redis_client: Optional[redis.Redis] = None
        self._initialize_client()
    
    def _initialize_client(self):
        """Initialize Redis connection"""
        try:
            self.redis_client = redis.Redis(
                host=settings.REDIS_HOST,
                port=settings.REDIS_PORT,
                db=settings.REDIS_DB,
                decode_responses=True,
                socket_connect_timeout=5,
                socket_timeout=5,
                retry_on_timeout=True,
                health_check_interval=30
            )
            logger.info("Redis client initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize Redis client: {str(e)}")
            self.redis_client = None
    
    async def is_connected(self) -> bool:
        """Check if Redis is connected and available"""
        try:
            if not self.redis_client:
                return False
            await self.redis_client.ping()
            return True
        except Exception:
            return False
    
    # Search Result Caching
    async def cache_search_results(
        self, 
        intent_hash: str, 
        results: Dict[str, Any], 
        ttl_seconds: int = 3600
    ) -> bool:
        """
        Cache search results for a specific user intent
        
        Args:
            intent_hash: Unique hash of the user intent
            results: Search results to cache
            ttl_seconds: Time to live in seconds (default 1 hour)
            
        Returns:
            True if cached successfully, False otherwise
        """
        try:
            if not await self.is_connected():
                return False
            
            cache_key = f"search_results:{intent_hash}"
            cache_data = {
                "results": results,
                "cached_at": datetime.utcnow().isoformat(),
                "ttl": ttl_seconds
            }
            
            await self.redis_client.setex(
                cache_key, 
                ttl_seconds, 
                json.dumps(cache_data, default=str)
            )
            
            logger.debug(f"Cached search results for intent: {intent_hash}")
            return True
            
        except Exception as e:
            logger.error(f"Error caching search results: {str(e)}")
            return False
    
    async def get_cached_search_results(self, intent_hash: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve cached search results for a user intent
        
        Args:
            intent_hash: Unique hash of the user intent
            
        Returns:
            Cached search results or None if not found/expired
        """
        try:
            if not await self.is_connected():
                return None
            
            cache_key = f"search_results:{intent_hash}"
            cached_data = await self.redis_client.get(cache_key)
            
            if not cached_data:
                return None
            
            parsed_data = json.loads(cached_data)
            logger.debug(f"Retrieved cached search results for intent: {intent_hash}")
            return parsed_data["results"]
            
        except Exception as e:
            logger.error(f"Error retrieving cached search results: {str(e)}")
            return None
    
    # Intent Similarity Caching
    async def find_similar_cached_intents(
        self, 
        current_intent: Dict[str, Any], 
        similarity_threshold: float = 0.85
    ) -> Optional[str]:
        """
        Find cached intents that are similar to the current intent
        
        Args:
            current_intent: Current user intent to match against
            similarity_threshold: Minimum similarity score to consider a match
            
        Returns:
            Intent hash of similar cached intent, or None if none found
        """
        try:
            if not await self.is_connected():
                return None
            
            # Get all cached intent patterns
            pattern_key = "intent_patterns:*"
            cached_patterns = await self.redis_client.keys(pattern_key)
            
            current_keywords = set(current_intent.get("keywords", []))
            current_locations = set(current_intent.get("locations", []))
            current_category = current_intent.get("intent_category", "")
            
            best_match_hash = None
            best_similarity = 0.0
            
            for pattern_key in cached_patterns:
                try:
                    cached_pattern_data = await self.redis_client.get(pattern_key)
                    if not cached_pattern_data:
                        continue
                    
                    cached_pattern = json.loads(cached_pattern_data)
                    cached_keywords = set(cached_pattern.get("keywords", []))
                    cached_locations = set(cached_pattern.get("locations", []))
                    cached_category = cached_pattern.get("intent_category", "")
                    
                    # Calculate similarity score
                    similarity = self._calculate_intent_similarity(
                        current_keywords, cached_keywords,
                        current_locations, cached_locations,
                        current_category, cached_category
                    )
                    
                    if similarity > best_similarity and similarity >= similarity_threshold:
                        best_similarity = similarity
                        best_match_hash = cached_pattern.get("intent_hash")
                
                except Exception as e:
                    logger.error(f"Error processing cached pattern: {str(e)}")
                    continue
            
            if best_match_hash:
                logger.debug(f"Found similar cached intent with similarity {best_similarity}")
                return best_match_hash
            
            return None
            
        except Exception as e:
            logger.error(f"Error finding similar cached intents: {str(e)}")
            return None
    
    async def cache_intent_pattern(self, intent: Dict[str, Any], intent_hash: str) -> bool:
        """
        Cache an intent pattern for future similarity matching
        
        Args:
            intent: User intent data
            intent_hash: Unique hash for this intent
            
        Returns:
            True if cached successfully, False otherwise
        """
        try:
            if not await self.is_connected():
                return False
            
            pattern_key = f"intent_patterns:{intent_hash}"
            pattern_data = {
                "intent_hash": intent_hash,
                "keywords": intent.get("keywords", []),
                "locations": intent.get("locations", []),
                "intent_category": intent.get("intent_category", ""),
                "cached_at": datetime.utcnow().isoformat()
            }
            
            # Cache for 24 hours
            await self.redis_client.setex(
                pattern_key, 
                86400, 
                json.dumps(pattern_data)
            )
            
            return True
            
        except Exception as e:
            logger.error(f"Error caching intent pattern: {str(e)}")
            return False
    
    # Post Embedding Caching
    async def cache_post_embedding(
        self, 
        post_id: str, 
        embedding: List[float], 
        ttl_seconds: int = 604800  # 1 week
    ) -> bool:
        """
        Cache post embedding vector
        
        Args:
            post_id: Unique post identifier
            embedding: Embedding vector
            ttl_seconds: Time to live in seconds (default 1 week)
            
        Returns:
            True if cached successfully, False otherwise
        """
        try:
            if not await self.is_connected():
                return False
            
            cache_key = f"post_embedding:{post_id}"
            embedding_data = {
                "embedding": embedding,
                "cached_at": datetime.utcnow().isoformat()
            }
            
            await self.redis_client.setex(
                cache_key, 
                ttl_seconds, 
                json.dumps(embedding_data)
            )
            
            return True
            
        except Exception as e:
            logger.error(f"Error caching post embedding: {str(e)}")
            return False
    
    async def get_cached_post_embedding(self, post_id: str) -> Optional[List[float]]:
        """
        Retrieve cached post embedding
        
        Args:
            post_id: Unique post identifier
            
        Returns:
            Embedding vector or None if not cached
        """
        try:
            if not await self.is_connected():
                return None
            
            cache_key = f"post_embedding:{post_id}"
            cached_data = await self.redis_client.get(cache_key)
            
            if not cached_data:
                return None
            
            parsed_data = json.loads(cached_data)
            return parsed_data["embedding"]
            
        except Exception as e:
            logger.error(f"Error retrieving cached post embedding: {str(e)}")
            return None
    
    # User Preference Caching
    async def cache_user_preferences(
        self, 
        user_id: str, 
        preferences: Dict[str, Any], 
        ttl_seconds: int = 86400  # 1 day
    ) -> bool:
        """
        Cache user preferences for personalized search
        
        Args:
            user_id: User identifier
            preferences: User preference data
            ttl_seconds: Time to live in seconds (default 1 day)
            
        Returns:
            True if cached successfully, False otherwise
        """
        try:
            if not await self.is_connected():
                return False
            
            cache_key = f"user_prefs:{user_id}"
            prefs_data = {
                "preferences": preferences,
                "updated_at": datetime.utcnow().isoformat()
            }
            
            await self.redis_client.setex(
                cache_key, 
                ttl_seconds, 
                json.dumps(prefs_data, default=str)
            )
            
            return True
            
        except Exception as e:
            logger.error(f"Error caching user preferences: {str(e)}")
            return False
    
    async def get_cached_user_preferences(self, user_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve cached user preferences
        
        Args:
            user_id: User identifier
            
        Returns:
            User preferences or None if not cached
        """
        try:
            if not await self.is_connected():
                return None
            
            cache_key = f"user_prefs:{user_id}"
            cached_data = await self.redis_client.get(cache_key)
            
            if not cached_data:
                return None
            
            parsed_data = json.loads(cached_data)
            return parsed_data["preferences"]
            
        except Exception as e:
            logger.error(f"Error retrieving cached user preferences: {str(e)}")
            return None
    
    # Utility Methods
    def generate_intent_hash(self, intent: Dict[str, Any]) -> str:
        """
        Generate a unique hash for a user intent
        
        Args:
            intent: User intent dictionary
            
        Returns:
            MD5 hash string
        """
        # Create a deterministic string from intent
        intent_string = json.dumps({
            "category": intent.get("intent_category", ""),
            "keywords": sorted(intent.get("keywords", [])),
            "locations": sorted(intent.get("locations", [])),
            "action_type": intent.get("action_type", ""),
            "specificity": intent.get("specificity", "")
        }, sort_keys=True)
        
        return hashlib.md5(intent_string.encode()).hexdigest()
    
    def _calculate_intent_similarity(
        self, 
        keywords1: set, keywords2: set,
        locations1: set, locations2: set,
        category1: str, category2: str
    ) -> float:
        """
        Calculate similarity between two intents
        
        Returns:
            Similarity score between 0.0 and 1.0
        """
        # Category match (40% weight)
        category_score = 0.4 if category1 == category2 and category1 else 0.0
        
        # Keyword overlap (40% weight)
        if keywords1 and keywords2:
            keyword_intersection = len(keywords1.intersection(keywords2))
            keyword_union = len(keywords1.union(keywords2))
            keyword_score = 0.4 * (keyword_intersection / keyword_union) if keyword_union > 0 else 0.0
        else:
            keyword_score = 0.0
        
        # Location overlap (20% weight)
        if locations1 and locations2:
            location_intersection = len(locations1.intersection(locations2))
            location_union = len(locations1.union(locations2))
            location_score = 0.2 * (location_intersection / location_union) if location_union > 0 else 0.0
        else:
            location_score = 0.0
        
        return category_score + keyword_score + location_score
    
    async def clear_cache_pattern(self, pattern: str) -> int:
        """
        Clear cache entries matching a pattern
        
        Args:
            pattern: Redis key pattern (e.g., "search_results:*")
            
        Returns:
            Number of keys deleted
        """
        try:
            if not await self.is_connected():
                return 0
            
            keys = await self.redis_client.keys(pattern)
            if keys:
                deleted = await self.redis_client.delete(*keys)
                logger.info(f"Cleared {deleted} cache entries matching pattern: {pattern}")
                return deleted
            return 0
            
        except Exception as e:
            logger.error(f"Error clearing cache pattern {pattern}: {str(e)}")
            return 0
    
    async def get_cache_stats(self) -> Dict[str, Any]:
        """
        Get cache statistics
        
        Returns:
            Dictionary with cache statistics
        """
        try:
            if not await self.is_connected():
                return {"connected": False}
            
            info = await self.redis_client.info()
            search_keys = len(await self.redis_client.keys("search_results:*"))
            intent_keys = len(await self.redis_client.keys("intent_patterns:*"))
            embedding_keys = len(await self.redis_client.keys("post_embedding:*"))
            user_pref_keys = len(await self.redis_client.keys("user_prefs:*"))
            
            return {
                "connected": True,
                "total_keys": info.get("db0", {}).get("keys", 0),
                "search_results_cached": search_keys,
                "intent_patterns_cached": intent_keys,
                "post_embeddings_cached": embedding_keys,
                "user_preferences_cached": user_pref_keys,
                "memory_usage": info.get("used_memory_human", "Unknown"),
                "hit_rate": info.get("keyspace_hits", 0) / max(info.get("keyspace_hits", 0) + info.get("keyspace_misses", 0), 1)
            }
            
        except Exception as e:
            logger.error(f"Error getting cache stats: {str(e)}")
            return {"connected": False, "error": str(e)}


# Global instance for easy importing
redis_cache = RedisCacheService()