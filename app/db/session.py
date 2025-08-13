from typing import Generator

from sqlmodel import create_engine, Session, SQLModel

from ..core.config import settings

# Create engine
engine = create_engine(str(settings.SQLALCHEMY_DATABASE_URI), echo=False)


def init_db() -> None:
    # Database tables are now managed by Alembic migrations
    # SQLModel.metadata.create_all(engine)
    pass


def get_db() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session