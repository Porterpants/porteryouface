"""add chore due date and priority

Revision ID: c4a8b0f3d921
Revises: 6f0f5b9c9f4b
Create Date: 2026-04-02 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = 'c4a8b0f3d921'
down_revision = '6f0f5b9c9f4b'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column['name'] for column in inspector.get_columns('chores')}

    with op.batch_alter_table('chores', schema=None) as batch_op:
        # Skip duplicate schema changes when an existing database already has them.
        if 'priority' not in columns:
            batch_op.add_column(sa.Column('priority', sa.String(length=20), nullable=False, server_default='medium'))
        if 'due_date' not in columns:
            batch_op.add_column(sa.Column('due_date', sa.Date(), nullable=True))


def downgrade():
    with op.batch_alter_table('chores', schema=None) as batch_op:
        batch_op.drop_column('due_date')
        batch_op.drop_column('priority')
