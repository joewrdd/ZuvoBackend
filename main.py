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
from app.websocket.connection_manager import connection_manager
from app.services.redis_notification_broker import redis_notification_broker
from app.services.rate_limiter import rate_limiter
from app.services.realtime_notification_service import realtime_notification_service

# --- Configure Logging ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(fastapi_app: FastAPI):
    print("=============== Starting Up ===============")
    # --- Initialize The Database ---
    logger.info("=============== Initializing The Database ===============") 
    init_db()
    
    # --- Start WebSocket Connection Cleanup Task ---
    logger.info("=============== Starting WebSocket Connection Manager ===============")
    # --- The Cleanup Will Auto-Start When First Connection Is Made ---
    
    # --- Initialize Redis Pub/Sub For Multi-Server Support ---
    try:
        logger.info("=============== Connecting Redis Pub/uSb ===============")
        await redis_notification_broker.connect()
        
        # --- Set Up Redis Integration With Connection Manager ---
        await connection_manager.setup_redis_integration(redis_notification_broker)
        
        logger.info("=============== Redis Pub/Sub Integration Ready ===============")
    except Exception as e:
        logger.warning(f"Redis Pub/Sub Not Available: {e}")
        logger.info("Running In Single-Server Mode")
    
    # --- Initialize Rate Limiting System ---
    try:
        logger.info("=============== Initializing Rate Limiting ===============")
        await rate_limiter.initialize()
        
        # Set up rate limiting with connection manager
        await connection_manager.setup_rate_limiting(rate_limiter)
        
        # Set up rate limiting with notification service
        realtime_notification_service.setup_rate_limiter(rate_limiter)
        
        logger.info("=============== Rate Limiting Integration Ready ===============")
    except Exception as e:
        logger.warning(f"Rate Limiting Not Available: {e}")
        logger.info("Running Without Rate Limiting")
    
    yield
    
    print("=============== Shutting Down ===============")
    
    # --- Stop Redis Pub/Sub ---
    logger.info("=============== Disconnecting From Redis ===============")
    try:
        await redis_notification_broker.disconnect()
    except Exception as e:
        logger.error(f"Error Disconnecting From Redis: {e}")
    
    # --- Stop Rate Limiting ---
    logger.info("=============== Stopping Rate Limiting ===============")
    try:
        await rate_limiter.disconnect()
    except Exception as e:
        logger.error(f"Error Stopping Rate Limiter: {e}")
    
    # --- Stop WebSocket Connection Cleanup Task ---
    logger.info("=============== Stopping WebSocket Connection Manager ===============")
    await connection_manager.stop_background_cleanup()


app = FastAPI(
    title=settings.PROJECT_NAME,
    lifespan=lifespan
)


@app.get("/")
async def root():
    return {"msg": "=============== Welcome To Zuvo's Backend! ==============="}


# --- Set All CORS Enabled Origins ---
if settings.all_cors_origins:
    app.add_middleware(
        CORSMiddleware,  # type: ignore
        allow_origins=settings.all_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

# --- Include The API Routes ---
app.include_router(auth_router)
app.include_router(post_router)
app.include_router(follow_router)
app.include_router(user_router)
app.include_router(websocket_router)
app.include_router(notification_router)
app.include_router(avatar_router)
app.include_router(bot_router)
 
