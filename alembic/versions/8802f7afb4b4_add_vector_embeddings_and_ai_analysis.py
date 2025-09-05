"""add_vector_embeddings_and_ai_analysis

Revision ID: 8802f7afb4b4
Revises: 898437c828da
Create Date: 2025-09-05 18:45:17.577138

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8802f7afb4b4'
down_revision: Union[str, None] = '898437c828da'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Install pgvector extension
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    
    # Add vector embedding column to post table (Cohere embed-english-v3.0 uses 1024 dimensions)
    op.add_column('post', sa.Column('content_embedding', sa.String(), nullable=True))
    
    # Add AI analysis columns to post table
    op.add_column('post', sa.Column('ai_categories', sa.JSON(), nullable=True))
    op.add_column('post', sa.Column('ai_sentiment_score', sa.Float(), nullable=True, default=0.0))
    op.add_column('post', sa.Column('ai_quality_score', sa.Float(), nullable=True, default=0.0))
    op.add_column('post', sa.Column('ai_authenticity_score', sa.Float(), nullable=True, default=0.0))
    op.add_column('post', sa.Column('embedding_generated_at', sa.DateTime(), nullable=True))
    
    # Create indexes for vector similarity search
    # Note: We'll use a placeholder for vector similarity index since SQLAlchemy doesn't directly support vector types
    # This will need to be run manually after migration: CREATE INDEX ON post USING ivfflat (content_embedding vector_cosine_ops);
    
    # Create indexes for AI analysis columns (skip GIN index for now - can add manually later)
    # op.create_index('idx_post_ai_categories', 'post', ['ai_categories'], postgresql_using='gin')
    op.create_index('idx_post_quality_score', 'post', ['ai_quality_score'], postgresql_where=sa.text('deleted_at IS NULL'))
    op.create_index('idx_post_sentiment_score', 'post', ['ai_sentiment_score'])
    
    # Composite index for common queries
    op.create_index('idx_post_quality_created', 'post', ['ai_quality_score', 'created_at'], postgresql_where=sa.text('deleted_at IS NULL'))


def downgrade() -> None:
    # Drop indexes
    op.drop_index('idx_post_quality_created')
    op.drop_index('idx_post_sentiment_score')
    op.drop_index('idx_post_quality_score')
    op.drop_index('idx_post_ai_categories')
    
    # Drop AI analysis columns
    op.drop_column('post', 'embedding_generated_at')
    op.drop_column('post', 'ai_authenticity_score')
    op.drop_column('post', 'ai_quality_score')
    op.drop_column('post', 'ai_sentiment_score')
    op.drop_column('post', 'ai_categories')
    op.drop_column('post', 'content_embedding')
