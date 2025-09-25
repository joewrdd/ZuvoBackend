import uuid
import json
import logging
import asyncio
from typing import Dict, Any, Optional, Callable
from datetime import datetime

import redis.asyncio as redis
from app.core.config import settings

logger = logging.getLogger(__name__)


class RedisNotificationBroker:
    """Redis Pub/Sub Broker For Cross-Server WebSocket Notification Delivery"""
    
    def __init__(self):
        self.redis_client: Optional[redis.Redis] = None
        self.pubsub: Optional[redis.client.PubSub] = None
        self.subscriber_task: Optional[asyncio.Task] = None
        self.is_connected = False
        self.is_subscribed = False
        
        # Channel Patterns
        self.notification_channel = "zuvo:notifications"
        self.user_channel_prefix = "zuvo:user"
        self.broadcast_channel = "zuvo:broadcast"
        self.system_channel = "zuvo:system"
        
        # Message Handlers
        self.message_handlers: Dict[str, Callable] = {}
        
        # Server Instance ID For Tracking Message Origin
        self.server_id = str(uuid.uuid4())[:8]
    
    async def connect(self):
        """Connect To Redis And Set Up Pub/Sub"""
        try:
            # Create Redis Connection
            self.redis_client = redis.Redis(
                host=settings.REDIS_HOST,
                port=settings.REDIS_PORT,
                password=settings.REDIS_PASSWORD if hasattr(settings, 'REDIS_PASSWORD') else None,
                db=settings.REDIS_DB if hasattr(settings, 'REDIS_DB') else 0,
                decode_responses=True,
                socket_connect_timeout=5,
                socket_keepalive=True,
                socket_keepalive_options={}
            )
            
            # Test Connection
            await self.redis_client.ping()
            self.is_connected = True
            
            logger.info(f"=============== Redis Notification Broker Connected (Server ID: {self.server_id}) ===============")
            
            # Set Up Pub/Sub
            await self._setup_pubsub()
            
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {e}")
            self.is_connected = False
            raise
    
    async def _setup_pubsub(self):
        """Set Up Redis Pub/Sub Subscription"""
        try:
            self.pubsub = self.redis_client.pubsub()
            
            # Subscribe To All Notification Channels
            await self.pubsub.psubscribe(
                f"{self.notification_channel}:*",     # All Notification Channels   
                f"{self.user_channel_prefix}:*",      # User-Specific Channels
                self.broadcast_channel,               # Broadcast Messages
                self.system_channel                   # System Messages 
            )
            
            self.is_subscribed = True
            
            # Start Subscriber Task
            self.subscriber_task = asyncio.create_task(self._message_listener())
            
            logger.info("=============== Redis Pub/Sub Subscriber Started ===============")
            
        except Exception as e:
            logger.error(f"Failed to set up Redis pub/sub: {e}")
            self.is_subscribed = False
            raise
    
    async def _message_listener(self):
        """Background Task To Listen For Redis Pub/Sub Messages"""
        try:
            while self.is_subscribed and self.pubsub:
                try:
                    # Get Message With Timeout
                    message = await asyncio.wait_for(
                        self.pubsub.get_message(ignore_subscribe_messages=True),
                        timeout=1.0
                    )
                    
                    if message and message['type'] == 'pmessage':
                        await self._handle_redis_message(message)
                        
                except asyncio.TimeoutError:
                    # No Message Received, Continue Listening
                    continue
                except Exception as e:
                    logger.error(f"Error processing Redis message: {e}")
                    continue
                    
        except asyncio.CancelledError:
            logger.info("=============== Redis Message Listener Cancelled ===============")
        except Exception as e:
            logger.error(f"Redis message listener error: {e}")
        finally:
            logger.info("=============== Redis Message Listener Stopped ===============")
    
    async def _handle_redis_message(self, message: dict):
        """Handle Incoming Redis Pub/Sub Messages"""
        try:
            channel = message['channel']
            data = json.loads(message['data'])
            
            # Skip Messages From Same Server Instance
            if data.get('server_id') == self.server_id:
                return
            
            message_type = data.get('type')
            payload = data.get('payload', {})
            
            logger.debug(f"Received Redis message: {message_type} on {channel}")
            
            # Handle System Messages Specifically For Stats Requests
            if message_type == 'system_message':
                await self._handle_system_message(payload)
            
            # Route Message To Appropriate Handler
            if message_type in self.message_handlers:
                await self.message_handlers[message_type](channel, payload)
            else:
                logger.debug(f"No handler for Redis message type: {message_type}")
                
        except Exception as e:
            logger.error(f"Error handling Redis message: {e}")
    
    async def _handle_system_message(self, payload: Dict[str, Any]):
        """Handle System Messages Like Stats Requests"""
        try:
            action = payload.get('action')
            if action == 'get_stats':
                request_id = payload.get('request_id')
                requesting_server = payload.get('requesting_server')
                
                if request_id and requesting_server:
                    # Send Our Stats Back To The Requesting Server
                    local_stats = self._get_local_server_stats()
                    response_channel = f"{self.system_channel}:stats_response:{request_id}"
                    
                    response = {
                        'server_id': self.server_id,
                        'request_id': request_id,
                        'stats': local_stats
                    }
                    
                    await self.redis_client.publish(response_channel, json.dumps(response))
                    logger.debug(f"Sent stats response to {requesting_server}")
                    
        except Exception as e:
            logger.error(f"Error handling system message: {e}")
    
    # --- Register A Message Handler For A Specific Message Type ---
    def register_handler(self, message_type: str, handler: Callable):
        """Register A Message Handler For A Specific Message Type"""
        self.message_handlers[message_type] = handler
        logger.debug(f"Registered handler for message type: {message_type}")
    
    async def publish_user_notification(self, user_id: uuid.UUID, notification_data: Dict[str, Any]):
        """Publish A Notification For A Specific User"""
        if not self.is_connected:
            logger.error("Redis not connected, cannot publish notification")
            return False
            
        try:
            channel = f"{self.user_channel_prefix}:{user_id}"
            message = {
                'type': 'user_notification',
                'server_id': self.server_id,
                'timestamp': datetime.utcnow().isoformat(),
                'payload': {
                    'user_id': str(user_id),
                    'notification': notification_data
                }
            }
            
            await self.redis_client.publish(channel, json.dumps(message))
            logger.debug(f"Published user notification to {channel}")
            return True
            
        except Exception as e:
            logger.error(f"Error publishing user notification: {e}")
            return False
    
    async def publish_broadcast_notification(self, notification_data: Dict[str, Any]):
        """Publish A Broadcast Notification To All Servers"""
        if not self.is_connected:
            logger.error("Redis not connected, cannot publish broadcast")
            return False
            
        try:
            message = {
                'type': 'broadcast_notification',
                'server_id': self.server_id,
                'timestamp': datetime.utcnow().isoformat(),
                'payload': notification_data
            }
            
            await self.redis_client.publish(self.broadcast_channel, json.dumps(message))
            logger.debug("Published broadcast notification")
            return True
            
        except Exception as e:
            logger.error(f"Error publishing broadcast notification: {e}")
            return False
    
    async def publish_system_message(self, message_data: Dict[str, Any]):
        """Publish A System Message (Server Coordination, Health Checks, Etc.)"""
        if not self.is_connected:
            logger.error("Redis not connected, cannot publish system message")
            return False
            
        try:
            message = {
                'type': 'system_message',
                'server_id': self.server_id,
                'timestamp': datetime.utcnow().isoformat(),
                'payload': message_data
            }
            
            await self.redis_client.publish(self.system_channel, json.dumps(message))
            logger.debug("Published system message")
            return True
            
        except Exception as e:
            logger.error(f"Error publishing system message: {e}")
            return False
    
    async def publish_connection_event(self, event_type: str, user_id: uuid.UUID, connection_data: Dict[str, Any]):
        """Publish Connection Events (Connect/Disconnect) For Server Coordination"""
        if not self.is_connected:
            return False
            
        try:
            message = {
                'type': 'connection_event',
                'server_id': self.server_id,
                'timestamp': datetime.utcnow().isoformat(),
                'payload': {
                    'event_type': event_type,
                    'user_id': str(user_id),
                    'connection_data': connection_data
                }
            }
            
            channel = f"{self.notification_channel}:connections"
            await self.redis_client.publish(channel, json.dumps(message))
            logger.debug(f"Published {event_type} event for user {user_id}")
            return True
            
        except Exception as e:
            logger.error(f"Error publishing connection event: {e}")
            return False
    
    async def get_global_stats(self) -> Dict[str, Any]:
        """Get Global Statistics Across All Servers"""
        if not self.is_connected:
            return self._get_local_stats_only()
            
        try:
            # Generate Unique Request ID For This Stats Collection 
            request_id = str(uuid.uuid4())
            
            # Request Stats From All Servers
            stats_request = {
                'request_id': request_id,
                'requesting_server': self.server_id,
                'action': 'get_stats'
            }
            
            await self.publish_system_message(stats_request)
            
            # Collect Responses From All Servers (With Timeout) 
            collected_stats = await self._collect_server_stats(request_id, timeout_seconds=3)
            
            # Add Our Local Stats To The Collection
            local_stats = self._get_local_server_stats()
            collected_stats[self.server_id] = local_stats
            
            # Aggregate The Stats
            return self._aggregate_global_stats(collected_stats)
            
        except Exception as e:
            logger.error(f"Error getting global stats: {e}")
            return self._get_local_stats_only()
    
    async def _collect_server_stats(self, request_id: str, timeout_seconds: int = 3) -> Dict[str, Dict[str, Any]]:
        """Collect Stats Responses From All Servers"""
        collected_stats = {}
        stats_channel = f"{self.system_channel}:stats_response:{request_id}"
        
        try:
            # Create Temporary Subscription For Stats Responses
            temp_pubsub = self.redis_client.pubsub()
            await temp_pubsub.subscribe(stats_channel)
            
            start_time = datetime.utcnow()
            
            while (datetime.utcnow() - start_time).total_seconds() < timeout_seconds:
                try:
                    message = await asyncio.wait_for(
                        temp_pubsub.get_message(ignore_subscribe_messages=True),
                        timeout=0.5
                    )
                    
                    if message and message['type'] == 'message':
                        data = json.loads(message['data'])
                        server_id = data.get('server_id')
                        if server_id and server_id != self.server_id:
                            collected_stats[server_id] = data.get('stats', {})
                            
                except asyncio.TimeoutError:
                    continue
                    
            await temp_pubsub.unsubscribe(stats_channel)
            await temp_pubsub.close()
            
        except Exception as e:
            logger.error(f"Error collecting server stats: {e}")
            
        return collected_stats
    
    # --- Get Local Server Statistics ---
    def _get_local_server_stats(self) -> Dict[str, Any]:
        """Get Local Server Statistics"""
        from app.websocket.connection_manager import connection_manager
        
        return {
            'server_id': self.server_id,
            'redis_connected': self.is_connected,
            'pubsub_active': self.is_subscribed,
            'active_connections': connection_manager.get_connection_count(),
            'uptime': (datetime.utcnow() - datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)).total_seconds(),
            'timestamp': datetime.utcnow().isoformat()
        }
    
    # --- Fallback To Local Stats Only When Redis Is Unavailable ---
    def _get_local_stats_only(self) -> Dict[str, Any]:
        """Fallback To Local Stats Only When Redis Is Unavailable"""
        local_stats = self._get_local_server_stats()
        return {
            'global_stats_available': False,
            'total_servers': 1,
            'servers': {self.server_id: local_stats},
            'aggregated': {
                'total_active_connections': local_stats.get('active_connections', 0),
                'total_servers_online': 1,
                'redis_cluster_healthy': False
            },
            'collected_at': datetime.utcnow().isoformat()
        }
    
    # --- Aggregate Statistics From All Servers ---
    def _aggregate_global_stats(self, server_stats: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        """Aggregate Statistics From All Servers"""
        total_connections = 0
        servers_online = len(server_stats)
        redis_healthy_count = 0
        
        for server_id, stats in server_stats.items():
            total_connections += stats.get('active_connections', 0)
            if stats.get('redis_connected', False):
                redis_healthy_count += 1
        
        return {
            'global_stats_available': True,
            'total_servers': servers_online,
            'servers': server_stats,
            'aggregated': {
                'total_active_connections': total_connections,
                'total_servers_online': servers_online,
                'redis_cluster_healthy': redis_healthy_count == servers_online,
                'avg_connections_per_server': round(total_connections / servers_online, 2) if servers_online > 0 else 0
            },
            'collected_at': datetime.utcnow().isoformat()
        }
    
    # --- Check If Redis Connection Is Healthy ---
    async def health_check(self) -> bool:
        """Check If Redis Connection Is Healthy"""
        try:
            if not self.is_connected or not self.redis_client:
                return False
                
            await self.redis_client.ping()
            return True
            
        except Exception as e:
            logger.error(f"Redis health check failed: {e}")
            self.is_connected = False
            return False
    
    # --- Disconnect From Redis And Cleanup ---
    async def disconnect(self):
        """Disconnect From Redis And Cleanup"""
        try:
            # Stop Subscriber Task
            if self.subscriber_task and not self.subscriber_task.done():
                self.subscriber_task.cancel()
                try:
                    await self.subscriber_task
                except asyncio.CancelledError:
                    pass
            
            # Close Pub/Sub
            if self.pubsub:
                await self.pubsub.punsubscribe()
                await self.pubsub.close()
                self.pubsub = None
            
            # Close Redis Connection
            if self.redis_client:
                await self.redis_client.close()
                self.redis_client = None
            
            self.is_connected = False
            self.is_subscribed = False
            
            logger.info(f"=============== Redis Notification Broker Disconnected (Server ID: {self.server_id}) ===============") 
            
        except Exception as e:
            logger.error(f"Error disconnecting from Redis: {e}")


redis_notification_broker = RedisNotificationBroker()