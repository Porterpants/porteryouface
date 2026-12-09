"""add user theme preference

Revision ID: 3a6f0f9db2d4
Revises: c4a8b0f3d921
Create Date: 2026-04-07 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = '3a6f0f9db2d4'
down_revision = 'c4a8b0f3d921'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column['name'] for column in inspector.get_columns('users')}

    with op.batch_alter_table('users', schema=None) as batch_op:
        # Shared DB environments can already have this preference column.
        if 'theme_preference' not in columns:
            batch_op.add_column(sa.Column('theme_preference', sa.String(length=20), nullable=False, server_default='system'))


def downgrade():
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('theme_preference')
