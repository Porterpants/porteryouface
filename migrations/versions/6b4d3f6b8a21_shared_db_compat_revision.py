"""shared db compatibility revision

Revision ID: 6b4d3f6b8a21
Revises: 0ac0e6257a04
Create Date: 2026-04-02 00:00:01.000000

This migration is a compatibility shim for a revision ID already present in the
shared Postgres database but missing from this repository history. It is
intentionally a no-op so Alembic can traverse from that stamped database state
to later migrations on this branch.
"""
# revision identifiers, used by Alembic.
revision = '6b4d3f6b8a21'
down_revision = '0ac0e6257a04'
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
