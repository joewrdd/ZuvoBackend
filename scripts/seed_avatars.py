import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlmodel import Session
from app.db.session import engine

# Import all models to ensure relationship resolution
from app.models.user_model import User
from app.models.post_model import Post
from app.models.comment_model import Comment
from app.models.like_model import Like
from app.models.follow_model import Follow
from app.models.bot_model import Bot
from app.models.conversation_model import Conversation
from app.models.conversation_message_model import ConversationMessage
from app.models.notification_model import Notification
from app.models.avatar_model import Avatar, AvatarType, UserAvatar

from app.schemas.avatar_schema import AvatarCreate
from app.services.avatar_service import avatar_crud

def seed_avatars():    
    # Avatar Data Converted From Frontend Constants
    avatars_data = [
        {
            "name": "Zawaiin",
            "image_url": "/static/designs/1.png",
            "container_image_url": "/static/designs/container/1.png",
            "price": 4.99,
            "avatar_type": AvatarType.NORMAL,
            "available": 0,
            "total": 100
        },
        {
            "name": "Galactic Dark Zamurai",
            "image_url": "/static/designs/2.png",
            "container_image_url": "/static/designs/container/2.png",
            "price": 9.99,
            "avatar_type": AvatarType.LIMITED,
            "available": 0,
            "total": 30
        },
        {
            "name": "Zlower Flower",
            "image_url": "/static/designs/3.png",
            "container_image_url": "/static/designs/container/3.png",
            "price": 4.99,
            "avatar_type": AvatarType.NORMAL,
            "available": 0,
            "total": 100
        },
        {
            "name": "Mister Zentleman",
            "image_url": "/static/designs/4.png",
            "container_image_url": "/static/designs/container/4.png",
            "price": 4.99,
            "avatar_type": AvatarType.NORMAL,
            "available": 0,
            "total": 100
        },
        {
            "name": "Hello Zitty",
            "image_url": "/static/designs/5.png",
            "container_image_url": "/static/designs/container/5.png",
            "price": 4.99,
            "avatar_type": AvatarType.NORMAL,
            "available": 0,
            "total": 100
        },
        {
            "name": "Dojo Zword",
            "image_url": "/static/designs/6.png",
            "container_image_url": "/static/designs/container/6.png",
            "price": 4.99,
            "avatar_type": AvatarType.NORMAL,
            "available": 0,
            "total": 50
        },
        {
            "name": "Zokémon",
            "image_url": "/static/designs/7.png",
            "container_image_url": "/static/designs/container/7.png",
            "price": 4.99,
            "avatar_type": AvatarType.NORMAL,
            "available": 0,
            "total": 100
        },
        {
            "name": "911 Z-Lover",
            "image_url": "/static/designs/8.png",
            "container_image_url": "/static/designs/container/8.png",
            "price": 4.99,
            "avatar_type": AvatarType.NORMAL,
            "available": 0,
            "total": 100
        },
        {
            "name": "Race-Car Zriver",
            "image_url": "/static/designs/9.png",
            "container_image_url": "/static/designs/container/9.png",
            "price": 9.99,
            "avatar_type": AvatarType.HOT,
            "available": 0,
            "total": 45
        },
        {
            "name": "T-Zex",
            "image_url": "/static/designs/10.png",
            "container_image_url": "/static/designs/container/10.png",
            "price": 4.99,
            "avatar_type": AvatarType.NORMAL,
            "available": 0,
            "total": 100
        },
        {
            "name": "Zobot Invader",
            "image_url": "/static/designs/11.png",
            "container_image_url": "/static/designs/container/11.png",
            "price": 4.99,
            "avatar_type": AvatarType.NORMAL,
            "available": 0,
            "total": 100
        },
        {
            "name": "Ski Znow",
            "image_url": "/static/designs/12.png",
            "container_image_url": "/static/designs/container/12.png",
            "price": 4.99,
            "avatar_type": AvatarType.NORMAL,
            "available": 0,
            "total": 50
        },
        {
            "name": "Lady Zummy",
            "image_url": "/static/designs/13.png",
            "container_image_url": "/static/designs/container/13.png",
            "price": 12.99,
            "avatar_type": AvatarType.HOT,
            "available": 0,
            "total": 55
        },
        {
            "name": "Zolice Officer",
            "image_url": "/static/designs/14.png",
            "container_image_url": "/static/designs/container/14.png",
            "price": 4.99,
            "avatar_type": AvatarType.NORMAL,
            "available": 0,
            "total": 100
        },
        {
            "name": "Zug Devourer",
            "image_url": "/static/designs/15.png",
            "container_image_url": "/static/designs/container/15.png",
            "price": 12.99,
            "avatar_type": AvatarType.HOT,
            "available": 0,
            "total": 55
        },
        {
            "name": "Zaneki Zen",
            "image_url": "/static/designs/16.png",
            "container_image_url": "/static/designs/container/16.png",
            "price": 15.99,
            "avatar_type": AvatarType.LIMITED,
            "available": 0,
            "total": 20
        },
        {
            "name": "Mr.Zym",
            "image_url": "/static/designs/17.png",
            "container_image_url": "/static/designs/container/17.png",
            "price": 4.99,
            "avatar_type": AvatarType.NORMAL,
            "available": 0,
            "total": 22
        },
        {
            "name": "PokéZ-Ash",
            "image_url": "/static/designs/18.png",
            "container_image_url": "/static/designs/container/18.png",
            "price": 4.99,
            "avatar_type": AvatarType.NORMAL,
            "available": 0,
            "total": 100
        },
        {
            "name": "Pro Zootballer",
            "image_url": "/static/designs/19.png",
            "container_image_url": "/static/designs/container/19.png",
            "price": 6.99,
            "avatar_type": AvatarType.NORMAL,
            "available": 0,
            "total": 88
        },
        {
            "name": "Lord Twin-Zagger",
            "image_url": "/static/designs/20.png",
            "container_image_url": "/static/designs/container/20.png",
            "price": 19.99,
            "avatar_type": AvatarType.LIMITED,
            "available": 0,
            "total": 15
        },
        {
            "name": "Coach Zadel",
            "image_url": "/static/designs/21.png",
            "container_image_url": "/static/designs/container/21.png",
            "price": 6.99,
            "avatar_type": AvatarType.NORMAL,
            "available": 0,
            "total": 92
        },
        {
            "name": "Zavocado",
            "image_url": "/static/designs/22.png",
            "container_image_url": "/static/designs/container/22.png",
            "price": 4.99,
            "avatar_type": AvatarType.NORMAL,
            "available": 0,
            "total": 100
        },
        {
            "name": "Black Zasta",
            "image_url": "/static/designs/23.png",
            "container_image_url": "/static/designs/container/23.png",
            "price": 19.99,
            "avatar_type": AvatarType.LIMITED,
            "available": 0,
            "total": 13
        }
    ]
    
    with Session(engine) as db:
        print("========= Starting Avatar Seeding ==========")
        
        # Check If Avatars Already Exist
        existing_avatars = avatar_crud.get_all(db, limit=1000)
        if existing_avatars:
            print(f"Found {len(existing_avatars)} Existing Avatars. Skipping Seed.")
            print("========= Avatar Seeding Completed ==========")
            return
        
        # Create Avatars
        created_count = 0
        for avatar_data in avatars_data:
            try:
                avatar_create = AvatarCreate(**avatar_data)
                avatar = avatar_crud.create(db, avatar_create)
                created_count += 1
                print(f"Created Avatar: {avatar.name}")
            except Exception as e:
                print(f"Error Creating Avatar {avatar_data['name']}: {e}")
        
        print(f"Successfully Created {created_count} Avatars!!!!!!!!!!")

if __name__ == "__main__":
    seed_avatars()