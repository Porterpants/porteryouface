"""add chat replies and reactions

Revision ID: 2bb5745b3c8f
Revises: 7c1f9e2a4b55
Create Date: 2026-04-09 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '2bb5745b3c8f'
down_revision = '3a6f0f9db2d4'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    chat_message_columns = {column['name'] for column in inspector.get_columns('chat_messages')}
    chat_message_indexes = {index['name'] for index in inspector.get_indexes('chat_messages')}
    chat_message_foreign_keys = {fk['name'] for fk in inspector.get_foreign_keys('chat_messages')}
    existing_tables = set(inspector.get_table_names())

    with op.batch_alter_table('chat_messages', schema=None) as batch_op:
        # Shared DB environments can already include these reply fields.
        if 'reply_to_message_id' not in chat_message_columns:
            batch_op.add_column(sa.Column('reply_to_message_id', sa.Integer(), nullable=True))
        if 'ix_chat_messages_reply_to_message_id' not in chat_message_indexes:
            batch_op.create_index('ix_chat_messages_reply_to_message_id', ['reply_to_message_id'], unique=False)
        if 'fk_chat_messages_reply_to_message_id_chat_messages' not in chat_message_foreign_keys:
            batch_op.create_foreign_key(
                'fk_chat_messages_reply_to_message_id_chat_messages',
                'chat_messages',
                ['reply_to_message_id'],
                ['id'],
                ondelete='SET NULL',
            )

    if 'chat_message_reactions' not in existing_tables:
        op.create_table(
            'chat_message_reactions',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('message_id', sa.Integer(), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=False),
            sa.Column('emoji', sa.String(length=32), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['message_id'], ['chat_messages.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('message_id', 'user_id', 'emoji', name='uq_chat_message_reactions_message_user_emoji'),
        )
    reaction_indexes = {index['name'] for index in inspector.get_indexes('chat_message_reactions')}
    with op.batch_alter_table('chat_message_reactions', schema=None) as batch_op:
        if 'ix_chat_message_reactions_message_id' not in reaction_indexes:
            batch_op.create_index('ix_chat_message_reactions_message_id', ['message_id'], unique=False)


def downgrade():
    with op.batch_alter_table('chat_message_reactions', schema=None) as batch_op:
        batch_op.drop_index('ix_chat_message_reactions_message_id')

    op.drop_table('chat_message_reactions')

    with op.batch_alter_table('chat_messages', schema=None) as batch_op:
        batch_op.drop_constraint('fk_chat_messages_reply_to_message_id_chat_messages', type_='foreignkey')
        batch_op.drop_index('ix_chat_messages_reply_to_message_id')
        batch_op.drop_column('reply_to_message_id')
