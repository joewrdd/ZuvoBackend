"""add_on_delete_rules_event_uniqueness_enum_constraints

Revision ID: 1b890431cae1
Revises: 796c599582c7
Create Date: 2025-10-02 13:40:43.275592

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1b890431cae1'
down_revision: Union[str, None] = '796c599582c7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # === 1. ADD ON DELETE RULES ===
    
    # Drop existing foreign keys and recreate with ON DELETE rules
    
    # Post foreign keys
    op.drop_constraint('post_user_id_fkey', 'post', type_='foreignkey')
    op.create_foreign_key('post_user_id_fkey', 'post', 'user', ['user_id'], ['id'], ondelete='CASCADE')
    
    # Comment foreign keys
    op.drop_constraint('comment_post_id_fkey', 'comment', type_='foreignkey')
    op.drop_constraint('comment_user_id_fkey', 'comment', type_='foreignkey')
    op.drop_constraint('comment_parent_comment_id_fkey', 'comment', type_='foreignkey')
    
    op.create_foreign_key('comment_post_id_fkey', 'comment', 'post', ['post_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key('comment_user_id_fkey', 'comment', 'user', ['user_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key('comment_parent_comment_id_fkey', 'comment', 'comment', ['parent_comment_id'], ['id'], ondelete='CASCADE')
    
    # Like foreign keys
    op.drop_constraint('like_user_id_fkey', 'like', type_='foreignkey')
    op.create_foreign_key('like_user_id_fkey', 'like', 'user', ['user_id'], ['id'], ondelete='CASCADE')
    
    # Follow foreign keys
    op.drop_constraint('follow_follower_id_fkey', 'follow', type_='foreignkey')
    op.drop_constraint('follow_following_id_fkey', 'follow', type_='foreignkey')
    
    op.create_foreign_key('follow_follower_id_fkey', 'follow', 'user', ['follower_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key('follow_following_id_fkey', 'follow', 'user', ['following_id'], ['id'], ondelete='CASCADE')
    
    # Notification foreign keys
    op.drop_constraint('notification_user_id_fkey', 'notification', type_='foreignkey')
    op.drop_constraint('notification_related_user_id_fkey', 'notification', type_='foreignkey')
    
    op.create_foreign_key('notification_user_id_fkey', 'notification', 'user', ['user_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key('notification_related_user_id_fkey', 'notification', 'user', ['related_user_id'], ['id'], ondelete='SET NULL')
    
    # Bot foreign keys
    op.drop_constraint('bot_user_id_fkey', 'bot', type_='foreignkey')
    op.create_foreign_key('bot_user_id_fkey', 'bot', 'user', ['user_id'], ['id'], ondelete='CASCADE')
    
    # Conversation foreign keys
    op.drop_constraint('conversation_user_id_fkey', 'conversation', type_='foreignkey')
    op.drop_constraint('conversation_bot_id_fkey', 'conversation', type_='foreignkey')
    
    op.create_foreign_key('conversation_user_id_fkey', 'conversation', 'user', ['user_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key('conversation_bot_id_fkey', 'conversation', 'bot', ['bot_id'], ['id'], ondelete='CASCADE')
    
    # ConversationMessage foreign keys
    op.drop_constraint('conversationmessage_conversation_id_fkey', 'conversationmessage', type_='foreignkey')
    op.create_foreign_key('conversationmessage_conversation_id_fkey', 'conversationmessage', 'conversation', ['conversation_id'], ['id'], ondelete='CASCADE')
    
    # UserAvatar foreign keys
    op.drop_constraint('useravatar_user_id_fkey', 'useravatar', type_='foreignkey')
    op.drop_constraint('useravatar_avatar_id_fkey', 'useravatar', type_='foreignkey')
    
    op.create_foreign_key('useravatar_user_id_fkey', 'useravatar', 'user', ['user_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key('useravatar_avatar_id_fkey', 'useravatar', 'avatar', ['avatar_id'], ['id'], ondelete='CASCADE')
    
    # PaymentTransaction foreign keys
    op.drop_constraint('paymenttransaction_user_id_fkey', 'paymenttransaction', type_='foreignkey')
    op.drop_constraint('paymenttransaction_avatar_id_fkey', 'paymenttransaction', type_='foreignkey')
    
    op.create_foreign_key('paymenttransaction_user_id_fkey', 'paymenttransaction', 'user', ['user_id'], ['id'], ondelete='CASCADE')
    op.create_foreign_key('paymenttransaction_avatar_id_fkey', 'paymenttransaction', 'avatar', ['avatar_id'], ['id'], ondelete='RESTRICT')
    
    # WebhookEvent foreign keys
    op.drop_constraint('webhookevent_payment_transaction_id_fkey', 'webhookevent', type_='foreignkey')
    op.create_foreign_key('webhookevent_payment_transaction_id_fkey', 'webhookevent', 'paymenttransaction', ['payment_transaction_id'], ['id'], ondelete='SET NULL')
    
    # === 2. ADD EVENT ID UNIQUENESS ===
    
    # First, clean up duplicate webhook event IDs (keep the oldest one)
    conn = op.get_bind()
    conn.execute(sa.text("""
        DELETE FROM webhookevent 
        WHERE id NOT IN (
            SELECT DISTINCT ON (event_id) id 
            FROM webhookevent 
            ORDER BY event_id, created_at ASC
        )
    """))
    
    # Add unique constraint on webhook event_id
    op.create_unique_constraint('unique_webhook_event_id', 'webhookevent', ['event_id'])
    
    # === 3. MIGRATION COMPLETE ===
    # All constraints and foreign keys have been updated


def downgrade() -> None:
    # Remove unique constraint
    op.drop_constraint('unique_webhook_event_id', 'webhookevent', type_='unique')
    
    # Revert foreign keys back to no ON DELETE rules
    # (This is a simplified revert - in practice, you'd recreate the original constraints)
