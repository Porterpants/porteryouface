"""add chore assignment

Revision ID: 7c1f9e2a4b55
Revises: 5aa0f97b7aa3
Create Date: 2026-04-02 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '7c1f9e2a4b55'
down_revision = '5aa0f97b7aa3'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column['name'] for column in inspector.get_columns('chores')}
    foreign_keys = {fk['name'] for fk in inspector.get_foreign_keys('chores')}

    with op.batch_alter_table('chores', schema=None) as batch_op:
        # Older databases may already include this column and FK.
        if 'assigned_to_user_id' not in columns:
            batch_op.add_column(sa.Column('assigned_to_user_id', sa.Integer(), nullable=True))
        if 'fk_chores_assigned_to_user_id_users' not in foreign_keys:
            batch_op.create_foreign_key(
                'fk_chores_assigned_to_user_id_users',
                'users',
                ['assigned_to_user_id'],
                ['id'],
                ondelete='SET NULL',
            )


def downgrade():
    with op.batch_alter_table('chores', schema=None) as batch_op:
        batch_op.drop_constraint('fk_chores_assigned_to_user_id_users', type_='foreignkey')
        batch_op.drop_column('assigned_to_user_id')
