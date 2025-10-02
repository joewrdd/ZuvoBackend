"""immediate_database_improvements

Revision ID: 796c599582c7
Revises: d5702cf70129
Create Date: 2025-10-02 13:01:50.061311

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '796c599582c7'
down_revision: Union[str, None] = 'd5702cf70129'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # === IMMEDIATE IMPROVEMENTS ===
    
    # 1. Add unique constraint on follow table (prevent duplicate follows)
    op.create_unique_constraint('unique_follow_pair', 'follow', ['follower_id', 'following_id'])
    
    # 2. Add check constraint to prevent self-following
    op.create_check_constraint('no_self_follow', 'follow', 'follower_id != following_id')
    
    # 3. Convert money fields from float to numeric for precision
    # Avatar price
    op.alter_column('avatar', 'price',
                   existing_type=sa.Float(),
                   type_=sa.Numeric(10, 2),
                   existing_nullable=True)
    
    # Payment transaction amount
    op.alter_column('paymenttransaction', 'amount',
                   existing_type=sa.Float(),
                   type_=sa.Numeric(10, 2),
                   existing_nullable=False)
    
    # 4. Convert timestamp fields to timestamptz for proper timezone handling
    # User timestamps
    op.alter_column('user', 'created_at',
                   existing_type=sa.DateTime(),
                   type_=sa.DateTime(timezone=True),
                   existing_nullable=True)
    op.alter_column('user', 'updated_at',
                   existing_type=sa.DateTime(),
                   type_=sa.DateTime(timezone=True),
                   existing_nullable=True)
    op.alter_column('user', 'last_active_at',
                   existing_type=sa.DateTime(),
                   type_=sa.DateTime(timezone=True),
                   existing_nullable=True)
    op.alter_column('user', 'deleted_at',
                   existing_type=sa.DateTime(),
                   type_=sa.DateTime(timezone=True),
                   existing_nullable=True)
    op.alter_column('user', 'date_of_birth',
                   existing_type=sa.DateTime(),
                   type_=sa.DateTime(timezone=True),
                   existing_nullable=True)
    
    # Post timestamps
    op.alter_column('post', 'created_at',
                   existing_type=sa.DateTime(),
                   type_=sa.DateTime(timezone=True),
                   existing_nullable=True)
    op.alter_column('post', 'updated_at',
                   existing_type=sa.DateTime(),
                   type_=sa.DateTime(timezone=True),
                   existing_nullable=True)
    op.alter_column('post', 'deleted_at',
                   existing_type=sa.DateTime(),
                   type_=sa.DateTime(timezone=True),
                   existing_nullable=True)
    op.alter_column('post', 'embedding_generated_at',
                   existing_type=sa.DateTime(),
                   type_=sa.DateTime(timezone=True),
                   existing_nullable=True)
    
    # Other critical timestamps (abbreviated for brevity - apply to all datetime fields)
    tables_with_timestamps = [
        ('comment', ['created_at', 'updated_at', 'deleted_at']),
        ('like', ['created_at']),
        ('follow', ['created_at', 'updated_at']),
        ('notification', ['read_at', 'created_at', 'updated_at']),
        ('bot', ['last_interaction_at', 'created_at', 'updated_at', 'deleted_at']),
        ('conversation', ['last_message_at', 'expires_at', 'created_at', 'updated_at', 'deleted_at']),
        ('conversationmessage', ['created_at', 'updated_at', 'deleted_at']),
        ('avatar', ['created_at', 'updated_at', 'deleted_at']),
        ('useravatar', ['purchased_at']),
        ('paymenttransaction', ['created_at', 'updated_at', 'completed_at']),
        ('webhookevent', ['created_at', 'processed_at']),
        ('emailverifications', ['expires_at', 'created_at', 'updated_at'])
    ]
    
    for table_name, timestamp_columns in tables_with_timestamps:
        for column_name in timestamp_columns:
            op.alter_column(table_name, column_name,
                           existing_type=sa.DateTime(),
                           type_=sa.DateTime(timezone=True),
                           existing_nullable=True)
    
    # 5. Add strategic indexes for hot query paths
    
    # Post feed queries (user timeline)
    op.create_index('idx_post_user_created', 'post', ['user_id', 'created_at'], postgresql_ops={'created_at': 'DESC'})
    
    # Like queries (content engagement)
    op.create_index('idx_like_likeable', 'like', ['likeable_id', 'likeable_type'])
    op.create_index('idx_like_user', 'like', ['user_id', 'created_at'], postgresql_ops={'created_at': 'DESC'})
    
    # Notification queries (user inbox)
    op.create_index('idx_notification_user_unread', 'notification', ['user_id', 'read', 'created_at'], postgresql_ops={'created_at': 'DESC'})
    
    # Follow queries (social graph)
    op.create_index('idx_follow_following_status', 'follow', ['following_id', 'status'])
    op.create_index('idx_follow_follower_status', 'follow', ['follower_id', 'status'])
    
    # Conversation queries (bot chats)
    op.create_index('idx_conversation_user_active', 'conversation', ['user_id', 'status', 'last_message_at'], postgresql_ops={'last_message_at': 'DESC'})
    
    # Comment queries (post discussions)
    op.create_index('idx_comment_post_created', 'comment', ['post_id', 'created_at'], postgresql_ops={'created_at': 'ASC'})
    op.create_index('idx_comment_parent', 'comment', ['parent_comment_id'])
    
    # Payment queries (transaction tracking)
    op.create_index('idx_payment_user_status', 'paymenttransaction', ['user_id', 'status', 'created_at'], postgresql_ops={'created_at': 'DESC'})
    op.create_index('idx_payment_dodo_id', 'paymenttransaction', ['dodo_payment_id'])
    
    # Avatar ownership queries
    op.create_index('idx_useravatar_user_active', 'useravatar', ['user_id', 'is_active'])
    
    # Bot queries
    op.create_index('idx_bot_user', 'bot', ['user_id'])


def downgrade() -> None:
    # Remove indexes
    op.drop_index('idx_bot_user')
    op.drop_index('idx_useravatar_user_active')
    op.drop_index('idx_payment_dodo_id')
    op.drop_index('idx_payment_user_status')
    op.drop_index('idx_comment_parent')
    op.drop_index('idx_comment_post_created')
    op.drop_index('idx_conversation_user_active')
    op.drop_index('idx_follow_follower_status')
    op.drop_index('idx_follow_following_status')
    op.drop_index('idx_notification_user_unread')
    op.drop_index('idx_like_user')
    op.drop_index('idx_like_likeable')
    op.drop_index('idx_post_user_created')
    
    # Revert timestamps back to non-timezone aware
    tables_with_timestamps = [
        ('emailverifications', ['expires_at', 'created_at', 'updated_at']),
        ('webhookevent', ['created_at', 'processed_at']),
        ('paymenttransaction', ['created_at', 'updated_at', 'completed_at']),
        ('useravatar', ['purchased_at']),
        ('avatar', ['created_at', 'updated_at', 'deleted_at']),
        ('conversationmessage', ['created_at', 'updated_at', 'deleted_at']),
        ('conversation', ['last_message_at', 'expires_at', 'created_at', 'updated_at', 'deleted_at']),
        ('bot', ['last_interaction_at', 'created_at', 'updated_at', 'deleted_at']),
        ('notification', ['read_at', 'created_at', 'updated_at']),
        ('follow', ['created_at', 'updated_at']),
        ('like', ['created_at']),
        ('comment', ['created_at', 'updated_at', 'deleted_at']),
    ]
    
    for table_name, timestamp_columns in tables_with_timestamps:
        for column_name in timestamp_columns:
            op.alter_column(table_name, column_name,
                           existing_type=sa.DateTime(timezone=True),
                           type_=sa.DateTime(),
                           existing_nullable=True)
    
    # Revert post timestamps
    op.alter_column('post', 'embedding_generated_at',
                   existing_type=sa.DateTime(timezone=True),
                   type_=sa.DateTime(),
                   existing_nullable=True)
    op.alter_column('post', 'deleted_at',
                   existing_type=sa.DateTime(timezone=True),
                   type_=sa.DateTime(),
                   existing_nullable=True)
    op.alter_column('post', 'updated_at',
                   existing_type=sa.DateTime(timezone=True),
                   type_=sa.DateTime(),
                   existing_nullable=True)
    op.alter_column('post', 'created_at',
                   existing_type=sa.DateTime(timezone=True),
                   type_=sa.DateTime(),
                   existing_nullable=True)
    
    # Revert user timestamps
    op.alter_column('user', 'date_of_birth',
                   existing_type=sa.DateTime(timezone=True),
                   type_=sa.DateTime(),
                   existing_nullable=True)
    op.alter_column('user', 'deleted_at',
                   existing_type=sa.DateTime(timezone=True),
                   type_=sa.DateTime(),
                   existing_nullable=True)
    op.alter_column('user', 'last_active_at',
                   existing_type=sa.DateTime(timezone=True),
                   type_=sa.DateTime(),
                   existing_nullable=True)
    op.alter_column('user', 'updated_at',
                   existing_type=sa.DateTime(timezone=True),
                   type_=sa.DateTime(),
                   existing_nullable=True)
    op.alter_column('user', 'created_at',
                   existing_type=sa.DateTime(timezone=True),
                   type_=sa.DateTime(),
                   existing_nullable=True)
    
    # Revert money fields back to float
    op.alter_column('paymenttransaction', 'amount',
                   existing_type=sa.Numeric(10, 2),
                   type_=sa.Float(),
                   existing_nullable=False)
    op.alter_column('avatar', 'price',
                   existing_type=sa.Numeric(10, 2),
                   type_=sa.Float(),
                   existing_nullable=True)
    
    # Remove constraints
    op.drop_constraint('no_self_follow', 'follow', type_='check')
    op.drop_constraint('unique_follow_pair', 'follow', type_='unique')
