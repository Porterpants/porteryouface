"""shared db compatibility revision for vm-stamped state

Revision ID: 290ff0af818f
Revises: 0ac0e6257a04
Create Date: 2026-04-14 09:20:00.000000

This migration is a no-op compatibility shim for a revision ID already stamped
in the shared PostgreSQL database. It lets Alembic traverse from that database
state into this repository's migration graph.
"""


# revision identifiers, used by Alembic.
revision = '290ff0af818f'
down_revision = '0ac0e6257a04'
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
