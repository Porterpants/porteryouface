"""add expense tab support tables

Revision ID: 6f0f5b9c9f4b
Revises: 7c1f9e2a4b55
Create Date: 2026-04-02 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '6f0f5b9c9f4b'
down_revision = '7c1f9e2a4b55'
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    # Shared DB environments can have these tables ahead of Alembic history.
    if 'grocery_contributions' not in existing_tables:
        op.create_table(
            'grocery_contributions',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('household_id', sa.Integer(), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=False),
            sa.Column('amount', sa.Numeric(precision=12, scale=2), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['household_id'], ['households.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('household_id', 'user_id', name='uq_grocery_contributions_household_user'),
        )
    grocery_indexes = {index['name'] for index in inspector.get_indexes('grocery_contributions')}
    with op.batch_alter_table('grocery_contributions', schema=None) as batch_op:
        if 'ix_grocery_contributions_household_user' not in grocery_indexes:
            batch_op.create_index('ix_grocery_contributions_household_user', ['household_id', 'user_id'], unique=False)

    if 'inventory_items' not in existing_tables:
        op.create_table(
            'inventory_items',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('household_id', sa.Integer(), nullable=False),
            sa.Column('created_by_user_id', sa.Integer(), nullable=True),
            sa.Column('name', sa.String(length=200), nullable=False),
            sa.Column('inventory_level', sa.String(length=20), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['household_id'], ['households.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
    inventory_indexes = {index['name'] for index in inspector.get_indexes('inventory_items')}
    with op.batch_alter_table('inventory_items', schema=None) as batch_op:
        if 'ix_inventory_items_household_name' not in inventory_indexes:
            batch_op.create_index('ix_inventory_items_household_name', ['household_id', 'name'], unique=False)


def downgrade():
    with op.batch_alter_table('inventory_items', schema=None) as batch_op:
        batch_op.drop_index('ix_inventory_items_household_name')

    op.drop_table('inventory_items')
    with op.batch_alter_table('grocery_contributions', schema=None) as batch_op:
        batch_op.drop_index('ix_grocery_contributions_household_user')

    op.drop_table('grocery_contributions')
