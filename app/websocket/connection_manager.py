import uuid
import logging
import asyncio
import threading
from typing import Dict, List, Optional, Set
from datetime import datetime, timedelta

from fastapi import WebSocket, WebSocketDisconnect
import json

from app.schemas.notification_schema import WebSocketMessage, ConnectionStatus, ErrorMessage

logger = logging.getLogger(__name__)


class ConnectionManager:
    """WebSocket Connection Manager For Handling Real-Time Notifications"""
    
    def __init__(self):
        self.active_connections: Dict[uuid.UUID, List[WebSocket]] = {}
        # Keep Track Of Connection Metadata
        self.connection_metadata: Dict[WebSocket, Dict] = {}
        # Background Cleanup Task
        self.cleanup_task: Optional[asyncio.Task] = None
        self.cleanup_running = False
        # Heartbeat Settings
        self.heartbeat_interval = 30  
        self.connection_timeout = 120  
        # Thread Locks For Race Condition Prevention
        self._connection_lock = threading.RLock() 
        self._metadata_lock = threading.RLock()
        
        # Redis Pub/Sub Integration
        self.redis_broker = None
        self.redis_enabled = False
        
        # Rate Limiting Integration
        self.rate_limiter = None
        self.rate_limiting_enabled = False
        
    async def connect(self, websocket: WebSocket, user_id: uuid.UUID, connection_id: str = None, client_ip: str = None):
        """Accept A WebSocket Connection And Store It (Thread-Safe With Rate Limiting)"""
        
        # Check Rate Limits Before Accepting Connection
        if self.rate_limiting_enabled and self.rate_limiter:
            # Check User Connection Rate Limit
            user_limited, user_info = await self.rate_limiter.check_connection_rate_limit(
                str(user_id), 'connections_per_user'
            )
            
            if user_limited:
                await websocket.close(code=1008, reason=f"Rate limited: {user_info['retry_after']}s")
                logger.warning(f"User {user_id} connection rate limited: {user_info}")
                return
            
            # Check IP Rate Limit If Available
            if client_ip:
                ip_limited, ip_info = await self.rate_limiter.check_connection_rate_limit(
                    client_ip, 'connections_per_ip'
                )
                
                if ip_limited:
                    await websocket.close(code=1008, reason=f"IP rate limited: {ip_info['retry_after']}s")
                    logger.warning(f"IP {client_ip} connection rate limited: {ip_info}")
                    return
        
        await websocket.accept()
        
        # Thread-Safe Connection Management
        with self._connection_lock:
            # Initialize User Connections List If It Doesn't Exist
            if user_id not in self.active_connections:
                self.active_connections[user_id] = []
            
            # Add Connection To User's Connections
            self.active_connections[user_id].append(websocket)
            
            connection_count = len(self.active_connections[user_id])
        
        # Thread-Safe Metadata Management
        with self._metadata_lock:
            # Store Connection Metadata
            self.connection_metadata[websocket] = {
                "user_id": user_id,
                "connection_id": connection_id or str(uuid.uuid4()),
                "connected_at": datetime.utcnow(),
                "last_ping": datetime.utcnow(),
                "last_heartbeat": datetime.utcnow(),
                "is_alive": True
            }
        
        # Start Cleanup Task If Not Already Running
        if not self.cleanup_running:
            await self._start_background_cleanup()
        
        # Publish Connection Event To Redis
        if self.redis_enabled and self.redis_broker:
            await self.redis_broker.publish_connection_event('connect', user_id, {
                'connection_id': self.connection_metadata[websocket]['connection_id'],
                'server_id': self.redis_broker.server_id if self.redis_broker else 'unknown',
                'connected_at': self.connection_metadata[websocket]['connected_at'].isoformat()
            })
        
        logger.info(f"========== User {user_id} Connected. Total Connections For User: {connection_count} ==========")
        
        # Send Connection Status Message
        await self.send_connection_status(websocket, "connected", {
            "user_id": str(user_id),
            "connection_id": self.connection_metadata[websocket]["connection_id"],
            "connected_at": self.connection_metadata[websocket]["connected_at"].isoformat()
        })

    async def disconnect(self, websocket: WebSocket):
        """Remove A WebSocket Connection (Thread-Safe)"""
        # Get Metadata Safely
        with self._metadata_lock:
            if websocket not in self.connection_metadata:
                return
            metadata = self.connection_metadata[websocket].copy()
            # Remove Connection Metadata
            del self.connection_metadata[websocket]
            
        user_id = metadata["user_id"]
        
        # Thread-Safe Connection Removal
        remaining_connections = 0
        with self._connection_lock:
            # Remove Connection From User's Connections
            if user_id in self.active_connections:
                if websocket in self.active_connections[user_id]:
                    self.active_connections[user_id].remove(websocket)
                    
                    # Remove User From Active Connections If No Connections Left
                    if not self.active_connections[user_id]:
                        del self.active_connections[user_id]
                    else:
                        remaining_connections = len(self.active_connections[user_id])
        
        # Publish Disconnect Event To Redis
        if self.redis_enabled and self.redis_broker:
            await self.redis_broker.publish_connection_event('disconnect', user_id, {
                'connection_id': metadata.get('connection_id', 'unknown'),
                'server_id': self.redis_broker.server_id if self.redis_broker else 'unknown',
                'disconnected_at': datetime.utcnow().isoformat()
            })
        
        logger.info(f"========== User {user_id} Disconnected. Remaining Connections For User: {remaining_connections} ==========")

    async def send_personal_message(self, message: dict, user_id: uuid.UUID):
        """Send A Message To All Connections Of A Specific User (Thread-Safe)"""
        # Thread-Safe Connection Retrieval
        with self._connection_lock:
            if user_id not in self.active_connections:
                logger.debug(f"User {user_id} has no active connections") 
                return
            
            # Get All Connections For This User (Safe Copy)
            connections = self.active_connections[user_id].copy()
        
        failed_connections = []
        
        for connection in connections:
            try:
                await connection.send_json(message)
                # Update Last Activity Time (Thread-Safe)
                with self._metadata_lock:
                    if connection in self.connection_metadata:
                        self.connection_metadata[connection]["last_ping"] = datetime.utcnow()
            except Exception as e:
                logger.error(f"Failed to send message to user {user_id}: {e}")
                failed_connections.append(connection)
        
        # Clean Up Failed Connections
        for failed_connection in failed_connections:
            await self.disconnect(failed_connection)

    async def send_broadcast(self, message: dict):
        """Send A Message To All Connected Users"""
        all_connections = []
        for user_connections in self.active_connections.values():
            all_connections.extend(user_connections)
        
        failed_connections = []
        
        for connection in all_connections:
            try:
                await connection.send_json(message)
                # Update Last Activity Time
                if connection in self.connection_metadata:
                    self.connection_metadata[connection]["last_ping"] = datetime.utcnow()
            except Exception as e:
                logger.error(f"Failed to send broadcast message: {e}")
                failed_connections.append(connection)
        
        # Clean Up Failed Connections
        for failed_connection in failed_connections:
            await self.disconnect(failed_connection)

    async def send_to_multiple_users(self, message: dict, user_ids: List[uuid.UUID]):
        """Send A Message To Multiple Specific Users"""
        for user_id in user_ids:
            await self.send_personal_message(message, user_id)

    def is_user_online(self, user_id: uuid.UUID) -> bool:
        """Check If A User Has Any Active Connections (Thread-Safe)"""
        with self._connection_lock:
            return user_id in self.active_connections and len(self.active_connections[user_id]) > 0

    def get_online_users(self) -> Set[uuid.UUID]:
        """Get Set Of All Users With Active Connections (Thread-Safe)"""
        with self._connection_lock:
            return set(self.active_connections.keys())

    def get_user_connection_count(self, user_id: uuid.UUID) -> int:
        """Get Number Of Active Connections For A User (Thread-Safe)"""
        with self._connection_lock:
            return len(self.active_connections.get(user_id, []))

    def get_total_connections(self) -> int:
        """Get Total Number Of Active Connections (Thread-Safe)"""
        with self._connection_lock:
            return sum(len(connections) for connections in self.active_connections.values())

    async def send_connection_status(self, websocket: WebSocket, status: str, data: dict):
        """Send Connection Status Message To A Specific Connection"""
        message = ConnectionStatus(
            type="connection_status",
            data={
                "status": status,
                **data
            }
        ).model_dump()
        
        try:
            await websocket.send_json(message)
        except Exception as e:
            logger.error(f"Failed to send connection status: {e}")

    async def send_error(self, websocket: WebSocket, error_code: str, error_message: str):
        """Send Error Message To A Specific Connection"""
        message = ErrorMessage(
            type="error",
            data={
                "error_code": error_code,
                "message": error_message
            }
        ).model_dump()
        
        try:
            await websocket.send_json(message)
        except Exception as e:
            logger.error(f"Failed to send error message: {e}")

    async def handle_ping_pong(self, websocket: WebSocket, message: dict):
        """Handle Ping/Pong And Heartbeat Messages For Connection Health"""
        message_type = message.get("type")
        
        if message_type in ["ping", "heartbeat_response"]:
            response_message = {
                "type": "pong" if message_type == "ping" else "heartbeat_ack",
                "data": {
                    "timestamp": datetime.utcnow().isoformat(),
                    "server_time": datetime.utcnow().isoformat()
                }
            }
            await websocket.send_json(response_message)
            
            # Update Last Ping/Heartbeat Time (Thread-Safe)
            with self._metadata_lock:
                if websocket in self.connection_metadata:
                    self.connection_metadata[websocket]["last_ping"] = datetime.utcnow()
                    self.connection_metadata[websocket]["last_heartbeat"] = datetime.utcnow()
                    self.connection_metadata[websocket]["is_alive"] = True

    async def cleanup_stale_connections(self, timeout_minutes: int = 30):
        """Clean Up Connections That Haven't Been Active For Specified Time (Thread-Safe)"""
        cutoff_time = datetime.utcnow() - timedelta(minutes=timeout_minutes)
        stale_connections = []
        
        # Thread-Safe Metadata Scanning
        with self._metadata_lock:
            for connection, metadata in self.connection_metadata.items():
                if metadata["last_ping"] < cutoff_time:
                    stale_connections.append(connection)
        
        for connection in stale_connections:
            # Get User_id Safely Before Cleanup
            with self._metadata_lock:
                user_id = self.connection_metadata.get(connection, {}).get('user_id', 'unknown')
            
            logger.info(f"Cleaning up stale connection for user {user_id}")
            await self.disconnect(connection)
            # Close The Connection
            try:
                await connection.close()
            except Exception as e:
                logger.error(f"Error closing stale connection: {e}")

    def get_connection_stats(self) -> dict:
        """Get Statistics About Current Connections"""
        total_connections = self.get_total_connections()
        alive_connections = sum(
            1 for metadata in self.connection_metadata.values() 
            if metadata.get("is_alive", True)
        )
        
        return {
            "total_users_online": len(self.active_connections),
            "total_connections": total_connections,
            "alive_connections": alive_connections,
            "dead_connections": total_connections - alive_connections,
            "cleanup_task_running": self.cleanup_running,
            "connections_per_user": {
                str(user_id): len(connections) 
                for user_id, connections in self.active_connections.items()
            }
        }
    
    async def _start_background_cleanup(self):
        """Start Background Cleanup Task"""
        if self.cleanup_running:
            return
            
        self.cleanup_running = True
        self.cleanup_task = asyncio.create_task(self._background_cleanup_loop())
        logger.info("Background connection cleanup task started")
    
    async def _background_cleanup_loop(self):
        """Background Task That Runs Cleanup Operations Periodically"""
        try:
            while self.cleanup_running:
                await asyncio.sleep(self.heartbeat_interval)
                
                # Send Heartbeat To All Connections And Cleanup Dead Ones
                await self._heartbeat_check()
                
                # Cleanup Stale Connections Every 2 Minutes
                if int(datetime.utcnow().timestamp()) % 120 == 0:
                    await self.cleanup_stale_connections(timeout_minutes=2)
                    
        except asyncio.CancelledError:
            logger.info("Background cleanup task cancelled")
        except Exception as e:
            logger.error(f"Error in background cleanup loop: {e}")
        finally:
            self.cleanup_running = False
    
    async def _heartbeat_check(self):
        """Send Heartbeat To All Connections And Mark Dead Ones (Thread-Safe)"""
        # Thread-safe metadata reading
        with self._metadata_lock:
            if not self.connection_metadata:
                return
            connections_to_check = list(self.connection_metadata.keys())
        
        dead_connections = []
        
        for connection in connections_to_check:
            # Thread-Safe Metadata Access
            with self._metadata_lock:
                if connection not in self.connection_metadata:
                    continue
                metadata = self.connection_metadata[connection].copy()
            
            try:
                # Send Ping Message To The Connection
                ping_message = {
                    "type": "heartbeat",
                    "data": {
                        "timestamp": datetime.utcnow().isoformat(),
                        "connection_id": metadata["connection_id"]
                    }
                }
                
                await connection.send_json(ping_message)
                
                # Update Heartbeat Timestamp (Thread-Safe)
                with self._metadata_lock:
                    if connection in self.connection_metadata:
                        self.connection_metadata[connection]["last_heartbeat"] = datetime.utcnow()
                        self.connection_metadata[connection]["is_alive"] = True
                
                logger.debug(f"Heartbeat sent to connection {metadata['connection_id']}")
                
            except Exception as e:
                # Connection Is Dead
                logger.warning(f"Connection {metadata.get('connection_id', 'unknown')} failed heartbeat: {e}")
                
                # Mark As Dead (Thread-Safe)
                with self._metadata_lock:
                    if connection in self.connection_metadata:
                        self.connection_metadata[connection]["is_alive"] = False
                        
                dead_connections.append(connection)
        
        # Cleanup Dead Connections
        for connection in dead_connections:
            await self._cleanup_dead_connection(connection)
    
    async def _cleanup_dead_connection(self, connection: WebSocket):
        """Clean Up A Specific Dead Connection (Thread-Safe)"""
        # Thread-Safe Metadata Access
        with self._metadata_lock:
            if connection not in self.connection_metadata:
                return
            metadata = self.connection_metadata[connection].copy()
        
        user_id = metadata["user_id"]
        connection_id = metadata["connection_id"]
        
        try:
            # Try To Close The Connection Gracefully
            await connection.close()
        except Exception:
            pass  # Connection Already Closed
        
        # Remove From Active Connections (Thread-Safe)
        with self._connection_lock:
            if user_id in self.active_connections:
                if connection in self.active_connections[user_id]:
                    self.active_connections[user_id].remove(connection)
                    
                    # Remove User From Active Connections If No Connections Left
                    if not self.active_connections[user_id]:
                        del self.active_connections[user_id]
        
        # Remove Connection Metadata (Thread-Safe)
        with self._metadata_lock:
            if connection in self.connection_metadata:
                del self.connection_metadata[connection]
        
        logger.info(f"Cleaned up dead connection {connection_id} for user {user_id}")
    
    async def setup_redis_integration(self, redis_broker):
        """Set Up Redis Pub/Sub Integration For Multi-Server Support"""
        try:
            self.redis_broker = redis_broker
            self.redis_enabled = True
            
            # Register Message Handlers
            redis_broker.register_handler('user_notification', self._handle_redis_user_notification)
            redis_broker.register_handler('broadcast_notification', self._handle_redis_broadcast)
            redis_broker.register_handler('connection_event', self._handle_redis_connection_event)
            redis_broker.register_handler('system_message', self._handle_redis_system_message)
            
            logger.info("=============== Redis Pub/Sub Integration Enabled ===============")
            return True
            
        except Exception as e:
            logger.error(f"Failed to setup Redis integration: {e}")
            self.redis_enabled = False
            return False
    
    async def setup_rate_limiting(self, rate_limiter):
        """Set Up Rate Limiting For Connections And Notifications"""
        try:
            self.rate_limiter = rate_limiter
            self.rate_limiting_enabled = True
            
            logger.info("=============== Rate Limiting Integration Enabled ===============")
            return True
            
        except Exception as e:
            logger.error(f"Failed to setup rate limiting: {e}")
            self.rate_limiting_enabled = False
            return False
    
    async def _handle_redis_user_notification(self, channel: str, payload: Dict):
        """Handle User Notification From Redis Pub/Sub"""
        try:
            user_id = uuid.UUID(payload['user_id'])
            notification = payload['notification']
            
            # Send To Local Connections Only
            await self._send_to_local_user(user_id, notification)
            
        except Exception as e:
            logger.error(f"Error handling Redis user notification: {e}")
    
    async def _handle_redis_broadcast(self, channel: str, payload: Dict):
        """Handle Broadcast Notification From Redis Pub/Sub"""
        try:
            # Send To All Local Connections
            await self._send_to_all_local_connections(payload)
            
        except Exception as e:
            logger.error(f"Error handling Redis broadcast: {e}")
    
    async def _handle_redis_connection_event(self, channel: str, payload: Dict):
        """Handle Connection Events From Other Servers"""
        try:
            event_type = payload['event_type']
            user_id = payload['user_id']
            connection_data = payload['connection_data']
            server_id = connection_data.get('server_id', 'unknown')
            
            logger.debug(f"Server {server_id}: User {user_id} {event_type}")
            
            # Could Be Used For Global User Presence Tracking
            # For Now, Just Log For Monitoring
            
        except Exception as e:
            logger.error(f"Error handling Redis connection event: {e}")
    
    async def _handle_redis_system_message(self, channel: str, payload: Dict):
        """Handle System Messages From Other Servers"""
        try:
            action = payload.get('action')
            
            if action == 'get_stats':
                # Respond With Local Server Stats
                request_id = payload.get('request_id')
                requesting_server = payload.get('requesting_server')
                
                if requesting_server != self.redis_broker.server_id:
                    stats = self.get_connection_stats()
                    response = {
                        'action': 'stats_response',
                        'request_id': request_id,
                        'stats': stats
                    }
                    await self.redis_broker.publish_system_message(response)
            
        except Exception as e:
            logger.error(f"Error handling Redis system message: {e}")
    
    async def _send_to_local_user(self, user_id: uuid.UUID, message: dict):
        """Send Message To User's Local Connections Only (Not Via Redis)"""
        with self._connection_lock:
            if user_id not in self.active_connections:
                return
            connections = self.active_connections[user_id].copy()
        
        for connection in connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.error(f"Failed to send local message to user {user_id}: {e}")
    
    async def _send_to_all_local_connections(self, message: dict):
        """Send Message To All Local Connections Only (Not Via Redis)"""
        with self._connection_lock:
            all_connections = []
            for user_connections in self.active_connections.values():
                all_connections.extend(user_connections)
        
        for connection in all_connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.error(f"Failed to send local broadcast message: {e}")
    
    async def send_cross_server_notification(self, user_id: uuid.UUID, notification: dict):
        """Send Notification Across All Servers Via Redis"""
        if self.redis_enabled and self.redis_broker:
            await self.redis_broker.publish_user_notification(user_id, notification)
        else:
            # Fallback To Local Delivery Only
            await self.send_personal_message(notification, user_id)
    
    async def send_cross_server_broadcast(self, notification: dict):
        """Send Broadcast Notification Across All Servers Via Redis"""
        if self.redis_enabled and self.redis_broker:
            await self.redis_broker.publish_broadcast_notification(notification)
        else:
            # Fallback To Local Delivery Only
            await self.send_broadcast(notification)
    
    async def stop_background_cleanup(self):
        """Stop The Background Cleanup Task"""
        self.cleanup_running = False
        if self.cleanup_task and not self.cleanup_task.done():
            self.cleanup_task.cancel()
            try:
                await self.cleanup_task
            except asyncio.CancelledError:
                pass
        logger.info("Background cleanup task stopped")


connection_manager = ConnectionManager() 