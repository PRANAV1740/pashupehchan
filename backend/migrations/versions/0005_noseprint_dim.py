"""WS3: record each nose-print vector's dimension (backfilled from stored vectors),
so vectors of a different size are never compared even if an embedder name is reused.

Revision ID: 0005_noseprint_dim
Revises: 0004_cases
Create Date: 2026-11-29
"""
from __future__ import annotations

import json

import sqlalchemy as sa
from alembic import op

revision = "0005_noseprint_dim"
down_revision = "0004_cases"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("noseprints") as b:
        b.add_column(sa.Column("embedding_dim", sa.Integer(), nullable=True))
    conn = op.get_bind()
    prints = sa.table("noseprints", sa.column("id", sa.String), sa.column("embedding_json", sa.Text),
                      sa.column("embedding_dim", sa.Integer))
    for pid, raw in conn.execute(sa.select(prints.c.id, prints.c.embedding_json)):
        try:
            dim = len(json.loads(raw))
        except (TypeError, ValueError):
            dim = None
        conn.execute(prints.update().where(prints.c.id == pid).values(embedding_dim=dim))


def downgrade() -> None:
    with op.batch_alter_table("noseprints") as b:
        b.drop_column("embedding_dim")
