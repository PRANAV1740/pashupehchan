"""Baseline: the schema exactly as created by Base.metadata.create_all at commit 804c596.

Existing databases that were created by create_all (no alembic_version table) are
*stamped* at this revision by app.migrate instead of having it re-applied.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-11-29
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "households",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("village", sa.String(120), nullable=True),
        sa.Column("share_code", sa.String(12), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_households_share_code", "households", ["share_code"])

    op.create_table(
        "animals",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("household_id", sa.String(32), sa.ForeignKey("households.id"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("species", sa.String(20), nullable=False),
        sa.Column("approx_age_months", sa.Integer(), nullable=True),
        sa.Column("ear_tag_number", sa.String(20), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_animals_household_id", "animals", ["household_id"])

    op.create_table(
        "noseprints",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("animal_id", sa.String(32), sa.ForeignKey("animals.id"), nullable=False),
        sa.Column("embedding_json", sa.Text(), nullable=False),
        sa.Column("image_path", sa.String(255), nullable=True),
        sa.Column("quality_score", sa.Float(), nullable=False),
        sa.Column("embedder", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_noseprints_animal_id", "noseprints", ["animal_id"])

    op.create_table(
        "events",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("animal_id", sa.String(32), sa.ForeignKey("animals.id"), nullable=False),
        sa.Column("type", sa.String(30), nullable=False),
        sa.Column("note_text", sa.Text(), nullable=True),
        sa.Column("payload_json", sa.Text(), nullable=True),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_events_animal_id", "events", ["animal_id"])

    op.create_table(
        "reminders",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("animal_id", sa.String(32), sa.ForeignKey("animals.id"), nullable=False),
        sa.Column("type", sa.String(30), nullable=False),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_reminders_animal_id", "reminders", ["animal_id"])
    op.create_index("ix_reminders_due_on", "reminders", ["due_on"])


def downgrade() -> None:
    for table in ("reminders", "events", "noseprints", "animals", "households"):
        op.drop_table(table)
