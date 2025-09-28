"""fix_content_embedding_vector_type

Revision ID: d5702cf70129
Revises: d312c917d775
Create Date: 2025-09-28 16:24:56.175890

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd5702cf70129'
down_revision: Union[str, None] = 'd312c917d775'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Fix content_embedding column type from text to vector(1024)
    op.execute("ALTER TABLE post ALTER COLUMN content_embedding TYPE vector(1024) USING content_embedding::vector")
    
    # Recreate the vector index for cosine similarity search
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_post_content_embedding_cosine 
        ON post USING ivfflat (content_embedding vector_cosine_ops) 
        WITH (lists = 100)
    """)


def downgrade() -> None:
    # Drop the vector index
    op.execute("DROP INDEX IF EXISTS idx_post_content_embedding_cosine")
    
    # Revert column type back to text
    op.execute("ALTER TABLE post ALTER COLUMN content_embedding TYPE text")
