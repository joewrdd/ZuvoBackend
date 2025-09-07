from typing import Generator

from sqlmodel import create_engine, Session, SQLModel

from ..core.config import settings

# --- Create Engine ---
engine = create_engine(str(settings.SQLALCHEMY_DATABASE_URI), echo=False)


def init_db() -> None:
    # --- Database Tables Are Now Managed By Alembic Migrations ---
    # SQLModel.metadata.create_all(engine)
    pass


# --- Get Database Session ---
def get_db() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session