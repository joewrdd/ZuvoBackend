#!/usr/bin/env python3
"""
WebSocket Test Client for Zuvo Real-time Notifications

This script demonstrates how to connect to the WebSocket notification system
and receive real-time notifications.

Usage:
    python3 websocket_test_client.py --token YOUR_JWT_TOKEN

Requirements:
    pip install websockets

"""
import asyncio
import websockets
import json
import argparse
import logging


async def websocket_client(token: str, server_url: str = "ws://localhost:8000"):
    """
    Connect to the WebSocket server and listen for notifications
    """
    uri = f"{server_url}/ws/notifications?token={token}"
    
    try:
        print(f"Connecting to {uri}...")
        async with websockets.connect(uri) as websocket:
            print("✅ Connected to WebSocket server!")
            print("Listening for real-time notifications...")
            print("Press Ctrl+C to disconnect\n")
            
            # Send initial ping
            ping_message = {
                "type": "ping",
                "data": {"timestamp": "test"}
            }
            await websocket.send(json.dumps(ping_message))
            
            try:
                async for message in websocket:
                    try:
                        data = json.loads(message)
                        await handle_message(data)
                    except json.JSONDecodeError:
                        print(f"❌ Invalid JSON received: {message}")
                    
            except websockets.exceptions.ConnectionClosed:
                print("🔌 Connection closed by server")
            except KeyboardInterrupt:
                print("\n👋 Disconnecting...")
                
    except websockets.exceptions.InvalidStatusCode as e:
        if e.status_code == 403:
            print("❌ Authentication failed. Please check your JWT token.")
        else:
            print(f"❌ Connection failed with status code: {e.status_code}")
    except websockets.exceptions.WebSocketException as e:
        print(f"❌ WebSocket error: {e}")
    except Exception as e:
        print(f"❌ Unexpected error: {e}")


async def handle_message(data: dict):
    """
    Handle different types of WebSocket messages
    """
    message_type = data.get("type", "unknown")
    
    if message_type == "notification":
        await handle_notification(data)
    elif message_type == "connection_status":
        await handle_connection_status(data)
    elif message_type == "pong":
        await handle_pong(data)
    elif message_type == "error":
        await handle_error(data)
    else:
        print(f"🔄 Received message: {message_type}")
        print(f"   Data: {json.dumps(data, indent=2)}")


async def handle_notification(data: dict):
    """
    Handle notification messages
    """
    notification = data.get("data", {})
    notif_type = notification.get("type", "unknown")
    title = notification.get("title", "No title")
    message = notification.get("message", "No message")
    
    print("🔔 NEW NOTIFICATION")
    print(f"   Type: {notif_type}")
    print(f"   Title: {title}")
    print(f"   Message: {message}")
    
    # Show additional details if available
    if notification.get("related_user_id"):
        print(f"   Related User: {notification['related_user_id']}")
    if notification.get("related_entity_type"):
        print(f"   Related Entity: {notification['related_entity_type']}")
    if notification.get("extra_data"):
        print(f"   Extra Data: {json.dumps(notification['extra_data'], indent=4)}")
    
    print(f"   Created: {notification.get('created_at', 'N/A')}")
    print(f"   Read: {'Yes' if notification.get('read') else 'No'}")
    print()


async def handle_connection_status(data: dict):
    """
    Handle connection status messages
    """
    status_data = data.get("data", {})
    status = status_data.get("status", "unknown")
    
    print(f"🔗 Connection Status: {status}")
    if status == "connected":
        user_id = status_data.get("user_id")
        connection_id = status_data.get("connection_id")
        print(f"   User ID: {user_id}")
        print(f"   Connection ID: {connection_id}")
    print()


async def handle_pong(data: dict):
    """
    Handle pong messages (response to ping)
    """
    pong_data = data.get("data", {})
    server_time = pong_data.get("server_time", "N/A")
    print(f"🏓 Pong received (Server time: {server_time})")


async def handle_error(data: dict):
    """
    Handle error messages
    """
    error_data = data.get("data", {})
    error_code = error_data.get("error_code", "unknown")
    error_message = error_data.get("message", "No error message")
    
    print(f"❌ ERROR: {error_code}")
    print(f"   Message: {error_message}")
    print()


def main():
    """
    Main function to parse arguments and start the WebSocket client
    """
    parser = argparse.ArgumentParser(description="WebSocket Test Client for Zuvo Notifications")
    parser.add_argument("--token", required=True, help="JWT authentication token")
    parser.add_argument("--server", default="ws://localhost:8000", help="WebSocket server URL")
    parser.add_argument("--verbose", action="store_true", help="Enable verbose logging")
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.basicConfig(level=logging.DEBUG)
        logging.getLogger('websockets').setLevel(logging.DEBUG)
    
    print("🚀 Zuvo WebSocket Notification Test Client")
    print("=" * 50)
    
    try:
        asyncio.run(websocket_client(args.token, args.server))
    except KeyboardInterrupt:
        print("\n👋 Test client stopped by user")


if __name__ == "__main__":
    main() 