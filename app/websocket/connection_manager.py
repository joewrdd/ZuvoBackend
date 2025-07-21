import uuid
import logging
from typing import Dict, List, Optional, Set
from datetime import datetime, timedelta

from fastapi import WebSocket, WebSocketDisconnect
import json

from app.schemas.notification_schema import WebSocketMessage, ConnectionStatus, ErrorMessage

logger = logging.getLogger(__name__)


class ConnectionManager:
    """WebSocket connection manager for handling real-time notifications"""
    
    def __init__(self):
        self.active_connections: Dict[uuid.UUID, List[WebSocket]] = {}
        # Keep track of connection metadata
        self.connection_metadata: Dict[WebSocket, Dict] = {}
        
    async def connect(self, websocket: WebSocket, user_id: uuid.UUID, connection_id: str = None):
        """Accept a WebSocket connection and store it"""
        await websocket.accept()
        
        # Initialize user connections list if it doesn't exist
        if user_id not in self.active_connections:
            self.active_connections[user_id] = []
        
        # Add connection to user's connections
        self.active_connections[user_id].append(websocket)
        
        # Store connection metadata
        self.connection_metadata[websocket] = {
            "user_id": user_id,
            "connection_id": connection_id or str(uuid.uuid4()),
            "connected_at": datetime.utcnow(),
            "last_ping": datetime.utcnow()
        }
        
        logger.info(f"User {user_id} connected. Total connections for user: {len(self.active_connections[user_id])}")
        
        # Send connection status message
        await self.send_connection_status(websocket, "connected", {
            "user_id": str(user_id),
            "connection_id": self.connection_metadata[websocket]["connection_id"],
            "connected_at": self.connection_metadata[websocket]["connected_at"].isoformat()
        })

    async def disconnect(self, websocket: WebSocket):
        """Remove a WebSocket connection"""
        if websocket not in self.connection_metadata:
            return
            
        metadata = self.connection_metadata[websocket]
        user_id = metadata["user_id"]
        
        # Remove connection from user's connections
        if user_id in self.active_connections:
            if websocket in self.active_connections[user_id]:
                self.active_connections[user_id].remove(websocket)
                
                # Remove user from active connections if no connections left
                if not self.active_connections[user_id]:
                    del self.active_connections[user_id]
        
        # Remove connection metadata
        del self.connection_metadata[websocket]
        
        logger.info(f"User {user_id} disconnected. Remaining connections for user: {len(self.active_connections.get(user_id, []))}")

    async def send_personal_message(self, message: dict, user_id: uuid.UUID):
        """Send a message to all connections of a specific user"""
        if user_id not in self.active_connections:
            logger.debug(f"User {user_id} has no active connections")
            return

        # Get all connections for this user
        connections = self.active_connections[user_id].copy()  # Copy to avoid modification during iteration
        failed_connections = []
        
        for connection in connections:
            try:
                await connection.send_json(message)
                # Update last activity time
                if connection in self.connection_metadata:
                    self.connection_metadata[connection]["last_ping"] = datetime.utcnow()
            except Exception as e:
                logger.error(f"Failed to send message to user {user_id}: {e}")
                failed_connections.append(connection)
        
        # Clean up failed connections
        for failed_connection in failed_connections:
            await self.disconnect(failed_connection)

    async def send_broadcast(self, message: dict):
        """Send a message to all connected users"""
        all_connections = []
        for user_connections in self.active_connections.values():
            all_connections.extend(user_connections)
        
        failed_connections = []
        
        for connection in all_connections:
            try:
                await connection.send_json(message)
                # Update last activity time
                if connection in self.connection_metadata:
                    self.connection_metadata[connection]["last_ping"] = datetime.utcnow()
            except Exception as e:
                logger.error(f"Failed to send broadcast message: {e}")
                failed_connections.append(connection)
        
        # Clean up failed connections
        for failed_connection in failed_connections:
            await self.disconnect(failed_connection)

    async def send_to_multiple_users(self, message: dict, user_ids: List[uuid.UUID]):
        """Send a message to multiple specific users"""
        for user_id in user_ids:
            await self.send_personal_message(message, user_id)

    def is_user_online(self, user_id: uuid.UUID) -> bool:
        """Check if a user has any active connections"""
        return user_id in self.active_connections and len(self.active_connections[user_id]) > 0

    def get_online_users(self) -> Set[uuid.UUID]:
        """Get set of all users with active connections"""
        return set(self.active_connections.keys())

    def get_user_connection_count(self, user_id: uuid.UUID) -> int:
        """Get number of active connections for a user"""
        return len(self.active_connections.get(user_id, []))

    def get_total_connections(self) -> int:
        """Get total number of active connections"""
        return sum(len(connections) for connections in self.active_connections.values())

    async def send_connection_status(self, websocket: WebSocket, status: str, data: dict):
        """Send connection status message to a specific connection"""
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
        """Send error message to a specific connection"""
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
        """Handle ping/pong messages for connection health"""
        if message.get("type") == "ping":
            pong_message = {
                "type": "pong",
                "data": {
                    "timestamp": datetime.utcnow().isoformat(),
                    "server_time": datetime.utcnow().isoformat()
                }
            }
            await websocket.send_json(pong_message)
            
            # Update last ping time
            if websocket in self.connection_metadata:
                self.connection_metadata[websocket]["last_ping"] = datetime.utcnow()

    async def cleanup_stale_connections(self, timeout_minutes: int = 30):
        """Clean up connections that haven't been active for specified time"""
        cutoff_time = datetime.utcnow() - timedelta(minutes=timeout_minutes)
        stale_connections = []
        
        for connection, metadata in self.connection_metadata.items():
            if metadata["last_ping"] < cutoff_time:
                stale_connections.append(connection)
        
        for connection in stale_connections:
            logger.info(f"Cleaning up stale connection for user {self.connection_metadata[connection]['user_id']}")
            await self.disconnect(connection)
            # Close the connection
            try:
                await connection.close()
            except Exception as e:
                logger.error(f"Error closing stale connection: {e}")

    def get_connection_stats(self) -> dict:
        """Get statistics about current connections"""
        return {
            "total_users_online": len(self.active_connections),
            "total_connections": self.get_total_connections(),
            "connections_per_user": {
                str(user_id): len(connections) 
                for user_id, connections in self.active_connections.items()
            }
        }


# Global connection manager instance
connection_manager = ConnectionManager() 