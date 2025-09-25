import uuid
import time
import logging
from typing import Dict, Optional, List
from datetime import datetime, timedelta
from collections import defaultdict, deque

import redis.asyncio as redis
from app.core.config import settings

logger = logging.getLogger(__name__)


class RateLimitConfig:  
    """Rate Limiting Configuration For Different Actions"""
    
    # Notification Rate Limits (Per User)
    NOTIFICATION_LIMITS = {
        'post_liked': {'requests': 10, 'window': 60},        # 10 Likes Per Minute
        'comment_liked': {'requests': 15, 'window': 60},     # 15 Comment Likes Per Minute  
        'post_commented': {'requests': 5, 'window': 60},     # 5 Comments Per Minute
        'follow_request': {'requests': 3, 'window': 300},    # 3 Follows Per 5 Minutes
        'follow_accepted': {'requests': 10, 'window': 300},  # 10 Accepts Per 5 Minutes
    }
    
    # WebSocket Connection Limits (Per IP/User)
    CONNECTION_LIMITS = {
        'connections_per_ip': {'requests': 5, 'window': 60},      # 5 Connections Per IP Per Minute
        'connections_per_user': {'requests': 3, 'window': 300},   # 3 Connections Per User Per 5 Minutes
    }
    
    # API Endpoint Limits
    API_LIMITS = {
        'post_creation': {'requests': 5, 'window': 300},     # 5 Posts Per 5 Minutes
        'like_actions': {'requests': 20, 'window': 60},      # 20 Likes Per Minute
        'comment_creation': {'requests': 10, 'window': 300}, # 10 Comments Per 5 Minutes
    }


class RedisRateLimiter:
    """Redis-Based Rate Limiter For Distributed Systems"""
    
    def __init__(self):
        self.redis_client: Optional[redis.Redis] = None
        self.connected = False
    
    async def connect(self):
        """Connect To Redis For Distributed Rate Limiting"""
        try:
            self.redis_client = redis.Redis(
                host=settings.REDIS_HOST,
                port=settings.REDIS_PORT,
                password=settings.REDIS_PASSWORD if hasattr(settings, 'REDIS_PASSWORD') else None,
                db=settings.REDIS_DB + 1 if hasattr(settings, 'REDIS_DB') else 1,  # Use Different DB For Rate Limiting
                decode_responses=True,
                socket_connect_timeout=5
            )
            
            await self.redis_client.ping()
            self.connected = True
            logger.info("=============== Redis Rate Limiter Connected ===============")
            
        except Exception as e:
            logger.warning(f"Redis rate limiter not available: {e}")
            self.connected = False
    
    async def is_rate_limited(self, key: str, limit: int, window: int) -> tuple[bool, dict]:
        """
        Check If Action Is Rate Limited Using Sliding Window Algorithm
        Returns (is_limited, info_dict)
        """
        if not self.connected or not self.redis_client:
            return False, {"reason": "redis_unavailable"}
        
        try:
            current_time = int(time.time())
            window_start = current_time - window
            
            # Use Sliding Window Counter In Redis
            pipe = self.redis_client.pipeline()
            
            # Remove Old Entries Outside Window
            pipe.zremrangebyscore(key, 0, window_start)
            
            # Count Current Requests In Window
            pipe.zcard(key)
            
            # Add Current Request
            pipe.zadd(key, {str(current_time): current_time})
            
            # Set Expiry
            pipe.expire(key, window + 10)  # Add Buffer
            
            results = await pipe.execute()
            
            current_count = results[1]  # Count After Cleanup
            
            is_limited = current_count >= limit
            
            return is_limited, {
                "current_count": current_count,
                "limit": limit,
                "window": window,
                "reset_time": current_time + window,
                "retry_after": window if is_limited else 0
            }
            
        except Exception as e:
            logger.error(f"Redis rate limit check failed: {e}")
            return False, {"reason": "redis_error"}
    
    async def disconnect(self):
        """Disconnect From Redis"""
        if self.redis_client:
            await self.redis_client.close()
            self.connected = False


class InMemoryRateLimiter:
    """In-Memory Rate Limiter For Single Server Setups"""
    
    def __init__(self):       
        self.requests: Dict[str, deque] = defaultdict(deque)
        self.last_cleanup = time.time()
    
    def _cleanup_old_requests(self):
        """Clean Up Old Requests To Prevent Memory Leaks"""
        current_time = time.time()
        
        # Clean Up Every 5 Minutes
        if current_time - self.last_cleanup < 300:
            return
        
        # Remove Entries Older Than 1 Hour
        cutoff_time = current_time - 3600
        keys_to_remove = []
        
        for key, timestamps in self.requests.items():
            # Remove Old Timestamps
            while timestamps and timestamps[0] < cutoff_time:
                timestamps.popleft()
            
            # Remove Empty Deques
            if not timestamps:
                keys_to_remove.append(key)
        
        for key in keys_to_remove:
            del self.requests[key]
        
        self.last_cleanup = current_time
        logger.debug(f"Cleaned up {len(keys_to_remove)} rate limit entries")
    
    def is_rate_limited(self, key: str, limit: int, window: int) -> tuple[bool, dict]:
        """Check If Action Is Rate Limited"""
        self._cleanup_old_requests()
        
        current_time = time.time()
        window_start = current_time - window
        
        # Get Or Create Request Queue For This Key
        request_queue = self.requests[key]
        
        # Remove Old Requests Outside The Window
        while request_queue and request_queue[0] < window_start:
            request_queue.popleft()
        
        # Count Current Requests In Window
        current_count = len(request_queue)
        
        # Add Current Request
        request_queue.append(current_time)
        
        is_limited = current_count >= limit
        
        return is_limited, {
            "current_count": current_count,
            "limit": limit,
            "window": window,
            "reset_time": current_time + window,
            "retry_after": window if is_limited else 0
        }


class RateLimitService:
    """Main Rate Limiting Service"""
    
    def __init__(self):
        self.redis_limiter = RedisRateLimiter()
        self.memory_limiter = InMemoryRateLimiter()
        self.use_redis = False
    
    async def initialize(self):
        """Initialize The Rate Limiter"""
        try:
            await self.redis_limiter.connect()
            self.use_redis = self.redis_limiter.connected
            
            if self.use_redis:
                logger.info("=============== Using Redis-Based Distributed Rate Limiting ===============")
            else:
                logger.info("=============== Using In-Memory Rate Limiting (Single Server) ===============")
                
        except Exception as e:
            logger.error(f"Rate limiter initialization failed: {e}")
    
    async def check_notification_rate_limit(self, user_id: uuid.UUID, notification_type: str) -> tuple[bool, dict]:
        """Check If User Is Rate Limited For Notifications"""
        if notification_type not in RateLimitConfig.NOTIFICATION_LIMITS:
            return False, {"reason": "unknown_notification_type"}
        
        config = RateLimitConfig.NOTIFICATION_LIMITS[notification_type]
        key = f"notif:{notification_type}:{user_id}"
        
        return await self._check_rate_limit(key, config['requests'], config['window'])
    
    async def check_connection_rate_limit(self, identifier: str, limit_type: str) -> tuple[bool, dict]:
        """Check Connection Rate Limits"""
        if limit_type not in RateLimitConfig.CONNECTION_LIMITS:
            return False, {"reason": "unknown_connection_type"}
        
        config = RateLimitConfig.CONNECTION_LIMITS[limit_type]
        key = f"conn:{limit_type}:{identifier}"
        
        return await self._check_rate_limit(key, config['requests'], config['window'])
    
    async def check_api_rate_limit(self, user_id: uuid.UUID, endpoint: str) -> tuple[bool, dict]:
        """Check API Endpoint Rate Limits"""
        if endpoint not in RateLimitConfig.API_LIMITS:
            return False, {"reason": "unknown_endpoint"}
        
        config = RateLimitConfig.API_LIMITS[endpoint]
        key = f"api:{endpoint}:{user_id}"
        
        return await self._check_rate_limit(key, config['requests'], config['window'])
    
    async def _check_rate_limit(self, key: str, limit: int, window: int) -> tuple[bool, dict]:
        """Internal Rate Limit Check"""
        if self.use_redis:
            return await self.redis_limiter.is_rate_limited(key, limit, window)
        else:
            return self.memory_limiter.is_rate_limited(key, limit, window)
    
    async def get_rate_limit_info(self, user_id: uuid.UUID) -> dict:
        """Get Rate Limit Information For A User"""
        info = {
            "user_id": str(user_id),
            "rate_limiter_type": "redis" if self.use_redis else "memory",
            "limits": {
                "notifications": RateLimitConfig.NOTIFICATION_LIMITS,
                "api": RateLimitConfig.API_LIMITS
            }
        }
        
        return info
    
    async def reset_user_limits(self, user_id: uuid.UUID) -> bool:
        """Reset All Rate Limits For A User (Admin Function)"""
        if not self.use_redis:
            # For Memory Limiter, Remove All Entries For This User
            keys_to_remove = []
            for key in self.memory_limiter.requests.keys():
                if str(user_id) in key:
                    keys_to_remove.append(key)
            
            for key in keys_to_remove:
                del self.memory_limiter.requests[key]
            
            return True
        
        try:
            # For Redis, Find And Delete All Keys For This User
            pattern = f"*:{user_id}"
            keys = await self.redis_limiter.redis_client.keys(pattern)
            
            if keys:
                await self.redis_limiter.redis_client.delete(*keys)
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to reset rate limits for user {user_id}: {e}")
            return False
    
    async def disconnect(self):
        """Cleanup Resources"""
        await self.redis_limiter.disconnect()


rate_limiter = RateLimitService()