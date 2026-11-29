"""WS2: event idempotency + reminder traceability; data clean-up.

Schema:
  events.client_id (unique), events.created_by_user_id
  reminders.source_event_id / completed_at / completed_on / completed_by_event_id /
            completed_by_user_id / completion_source
Data:
  * legacy event types 'fmd' | 'hs' | 'bq' become type='vaccination' with payload.vaccine,
    and 'deworm' becomes 'deworming' (the API now rejects the old forms);
  * animals missing a schedule item get it (reminders used to be seeded lazily on GET).

Revision ID: 0003_events
Revises: 0002_auth
Create Date: 2026-11-29
"""
from __future__ import annotations

import json
import uuid
from datetime import date, datetime, timedelta, timezone

import sqlalchemy as sa
from alembic import op

revision = "0003_events"
down_revision = "0002_auth"
branch_labels = None
depends_on = None

# Frozen copy of the schedule at this revision (migrations must not import app code).
_SCHEDULE = [
    ("fmd", "FMD vaccine", 7, ("cattle", "buffalo")),
    ("deworm", "Deworming", 14, ("cattle", "buffalo")),
    ("hs", "HS vaccine", 30, ("cattle", "buffalo")),
    ("bq", "BQ vaccine", 45, ("cattle",)),
]


def upgrade() -> None:
    with op.batch_alter_table("events") as b:
        b.add_column(sa.Column("client_id", sa.String(64), nullable=True))
        b.add_column(sa.Column("created_by_user_id", sa.String(32), nullable=True))
        b.create_unique_constraint("uq_events_client_id", ["client_id"])
        b.create_foreign_key("fk_events_created_by_user", "users", ["created_by_user_id"], ["id"])

    with op.batch_alter_table("reminders") as b:
        b.add_column(sa.Column("source_event_id", sa.String(32), nullable=True))
        b.add_column(sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
        b.add_column(sa.Column("completed_on", sa.Date(), nullable=True))
        b.add_column(sa.Column("completed_by_event_id", sa.String(32), nullable=True))
        b.add_column(sa.Column("completed_by_user_id", sa.String(32), nullable=True))
        b.add_column(sa.Column("completion_source", sa.String(20), nullable=True))
        b.create_foreign_key("fk_reminders_source_event", "events", ["source_event_id"], ["id"])
        b.create_foreign_key("fk_reminders_completed_by_event", "events", ["completed_by_event_id"], ["id"])
        b.create_foreign_key("fk_reminders_completed_by_user", "users", ["completed_by_user_id"], ["id"])

    conn = op.get_bind()
    events = sa.table("events", sa.column("id", sa.String), sa.column("type", sa.String), sa.column("payload_json", sa.Text))
    for ev_id, ev_type, payload_json in conn.execute(
        sa.select(events.c.id, events.c.type, events.c.payload_json).where(events.c.type.in_(["fmd", "hs", "bq", "deworm"]))
    ):
        if ev_type == "deworm":
            conn.execute(events.update().where(events.c.id == ev_id).values(type="deworming"))
            continue
        payload = json.loads(payload_json) if payload_json else {}
        payload["vaccine"] = ev_type
        conn.execute(events.update().where(events.c.id == ev_id).values(type="vaccination", payload_json=json.dumps(payload)))

    animals = sa.table("animals", sa.column("id", sa.String), sa.column("species", sa.String))
    reminders = sa.table(
        "reminders",
        sa.column("id", sa.String), sa.column("animal_id", sa.String), sa.column("type", sa.String),
        sa.column("label", sa.String), sa.column("due_on", sa.Date), sa.column("status", sa.String),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    have: dict[str, set[str]] = {}
    for animal_id, rtype in conn.execute(sa.select(reminders.c.animal_id, reminders.c.type)):
        have.setdefault(animal_id, set()).add(rtype)
    today, now = date.today(), datetime.now(timezone.utc)
    rows = []
    for animal_id, species in conn.execute(sa.select(animals.c.id, animals.c.species)):
        for key, label, lead, applies in _SCHEDULE:
            if species in applies and key not in have.get(animal_id, set()):
                rows.append({"id": uuid.uuid4().hex, "animal_id": animal_id, "type": key, "label": label,
                             "due_on": today + timedelta(days=lead), "status": "pending", "created_at": now})
    if rows:
        op.bulk_insert(reminders, rows)


def downgrade() -> None:
    with op.batch_alter_table("reminders") as b:
        b.drop_constraint("fk_reminders_completed_by_user", type_="foreignkey")
        b.drop_constraint("fk_reminders_completed_by_event", type_="foreignkey")
        b.drop_constraint("fk_reminders_source_event", type_="foreignkey")
        for col in ("completion_source", "completed_by_user_id", "completed_by_event_id", "completed_on",
                    "completed_at", "source_event_id"):
            b.drop_column(col)
    with op.batch_alter_table("events") as b:
        b.drop_constraint("fk_events_created_by_user", type_="foreignkey")
        b.drop_constraint("uq_events_client_id", type_="unique")
        b.drop_column("created_by_user_id")
        b.drop_column("client_id")
    # Data normalisation is intentionally not reversed (the old forms were ambiguous).
