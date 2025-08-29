import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware

from app.api.routes.auth_routes import auth_router
from app.api.routes.post_routes import post_router
from app.api.routes.follow_routes import follow_router
from app.api.routes.user_routes import user_router
from app.api.routes.websocket_routes import websocket_router, notification_router
from app.api.routes.avatar_routes import avatar_router
from bot.shared.bot_routes import bot_router
from app.core.config import settings
from app.db.session import init_db

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(fastapi_app: FastAPI):
    print("Starting Up...")
    # Initialize the database
    logger.info("Initializing The Database...") 
    init_db()
    yield
    print("Shutting Down...")
    # Do any cleanup actions here


app = FastAPI(
    title=settings.PROJECT_NAME,
    lifespan=lifespan
)


@app.get("/")
async def root():
    return {"msg": "Welcome To Zuvo's Backend!"}


# Set all CORS enabled origins
if settings.all_cors_origins:
    app.add_middleware(
        CORSMiddleware,  # type: ignore
        allow_origins=settings.all_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# Include the API routes
app.include_router(auth_router)
app.include_router(post_router)
app.include_router(follow_router)
app.include_router(user_router)
app.include_router(websocket_router)
app.include_router(notification_router)
app.include_router(avatar_router)
app.include_router(bot_router)
 
