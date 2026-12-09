"""merge shared db compatibility paths

Revision ID: 5aa0f97b7aa3
Revises: 6b4d3f6b8a21, 290ff0af818f
Create Date: 2026-04-14 09:21:00.000000

This merge revision unifies the two known compatibility entry points for the
shared PostgreSQL database so later migrations can continue from either state.
"""


# revision identifiers, used by Alembic.
revision = '5aa0f97b7aa3'
down_revision = ('6b4d3f6b8a21', '290ff0af818f')
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
