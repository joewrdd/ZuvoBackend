from pathlib import Path
from typing import Annotated, Any

from pydantic import computed_field, AnyUrl, BeforeValidator
from pydantic_core import MultiHostUrl
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]

# --- Parse CORS ---
def parse_cors(v: Any) -> list[str] | str:
    if isinstance(v, str) and not v.startswith("["):
        return [i.strip() for i in v.split(",")]
    elif isinstance(v, list | str):
        return v
    raise ValueError(v)


# --- Settings ---
class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=f'{BASE_DIR}/.env', 
        env_ignore_empty=True,
        extra="ignore",
    )

    # --- Core ---
    PROJECT_NAME: str
    DEBUG: bool = False
    FRONTEND_HOST: str = "http://localhost:3000"

    # --- Database ---
    POSTGRES_HOST: str
    POSTGRES_DB: str
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_PORT: int

    # --- JWT Authentication ---
    SECRET_KEY: str
    ALGORITHM: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int
    
    # --- OpenRouter API Configuration (for AI Bot) ---
    OPENROUTER_API_KEY: str
    OPENROUTER_DEFAULT_MODEL: str = "deepseek/deepseek-chat-v3-0324"
    OPENROUTER_SITE_URL: str = "https://zuvo.app"
    OPENROUTER_SITE_NAME: str = "Zuvo Bot"
    
    # --- Cohere API Configuration (for embeddings) ---
    COHERE_API: str
    COHERE_MODEL: str = "embed-english-v3.0"
    
    # --- Redis Configuration (for caching) ---
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_DB: int = 0
    
    # --- Dodo Payments Configuration ---
    DODO_PAYMENTS_API: str
    DODO_PAYMENTS_WEBHOOK: str
    DODO_PAYMENTS_BASE_URL: str = "https://test.dodopayments.com"
    DODO_PAYMENTS_PRODUCT_ID: str
    
    # --- Email Configuration (Resend) ---
    RESEND_API_KEY: str = ""
    FROM_EMAIL: str = "noreply@zuvo.app"

    @computed_field  # type: ignore[prop-decorator]
    @property
    def SQLALCHEMY_DATABASE_URI(self) -> MultiHostUrl:
        return MultiHostUrl.build(
            scheme="postgresql+psycopg",
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_HOST,
            port=self.POSTGRES_PORT,
            path=self.POSTGRES_DB,
        )

    # --- CORS ---
    BACKEND_CORS_ORIGINS: Annotated[
        list[AnyUrl] | str, BeforeValidator(parse_cors)
    ] = []

    @computed_field  # type: ignore[prop-decorator]
    @property
    def all_cors_origins(self) -> list[str]:
        return [str(origin).rstrip("/") for origin in self.BACKEND_CORS_ORIGINS] + [self.FRONTEND_HOST]


settings = Settings()  # type: ignore