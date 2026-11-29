"""WS5: health cases and the agent timeline (cases, case_events).

Revision ID: 0004_cases
Revises: 0003_events
Create Date: 2026-11-29 21:45:15.656989
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = '0004_cases'
down_revision = '0003_events'
branch_labels = None
depends_on = None


def upgrade() -> None:
    
    op.create_table('cases',
    sa.Column('id', sa.String(length=32), nullable=False),
    sa.Column('household_id', sa.String(length=32), nullable=False),
    sa.Column('animal_id', sa.String(length=32), nullable=False),
    sa.Column('created_by_user_id', sa.String(length=32), nullable=False),
    sa.Column('status', sa.String(length=30), nullable=False),
    sa.Column('idempotency_key', sa.String(length=64), nullable=False),
    sa.Column('version', sa.Integer(), server_default='1', nullable=False),
    sa.Column('identity_method', sa.String(length=30), nullable=False),
    sa.Column('identity_similarity', sa.Float(), nullable=True),
    sa.Column('identity_confirmed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('reported_symptoms_csv', sa.String(length=200), nullable=False),
    sa.Column('reported_text', sa.Text(), nullable=True),
    sa.Column('answers_json', sa.Text(), nullable=True),
    sa.Column('extracted_json', sa.Text(), nullable=True),
    sa.Column('summary_text', sa.Text(), nullable=True),
    sa.Column('summary_sources_json', sa.Text(), nullable=True),
    sa.Column('triage_level', sa.String(length=10), nullable=True),
    sa.Column('triage_rule_version', sa.String(length=30), nullable=True),
    sa.Column('triage_reasons_json', sa.Text(), nullable=True),
    sa.Column('share_decision', sa.String(length=10), nullable=True),
    sa.Column('share_org_id', sa.String(length=32), nullable=True),
    sa.Column('share_decided_by_user_id', sa.String(length=32), nullable=True),
    sa.Column('share_decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('assignee_user_id', sa.String(length=32), nullable=True),
    sa.Column('delivery_status', sa.String(length=20), nullable=False),
    sa.Column('external_notice', sa.String(length=20), nullable=False),
    sa.Column('delivery_attempts', sa.Integer(), server_default='0', nullable=False),
    sa.Column('last_error', sa.String(length=200), nullable=True),
    sa.Column('demo_fail_routing', sa.Integer(), server_default='0', nullable=False),
    sa.Column('follow_up_due_on', sa.Date(), nullable=True),
    sa.Column('outcome', sa.String(length=20), nullable=True),
    sa.Column('outcome_note', sa.Text(), nullable=True),
    sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['animal_id'], ['animals.id'], ),
    sa.ForeignKeyConstraint(['assignee_user_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['household_id'], ['households.id'], ),
    sa.ForeignKeyConstraint(['share_decided_by_user_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['share_org_id'], ['organisations.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('idempotency_key')
    )
    with op.batch_alter_table('cases', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_cases_animal_id'), ['animal_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_cases_household_id'), ['household_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_cases_share_org_id'), ['share_org_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_cases_status'), ['status'], unique=False)

    op.create_table('case_events',
    sa.Column('id', sa.String(length=32), nullable=False),
    sa.Column('case_id', sa.String(length=32), nullable=False),
    sa.Column('seq', sa.Integer(), nullable=False),
    sa.Column('at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('actor_kind', sa.String(length=10), nullable=False),
    sa.Column('actor_user_id', sa.String(length=32), nullable=True),
    sa.Column('kind', sa.String(length=30), nullable=False),
    sa.Column('from_status', sa.String(length=30), nullable=True),
    sa.Column('to_status', sa.String(length=30), nullable=True),
    sa.Column('tool', sa.String(length=40), nullable=True),
    sa.Column('input_json', sa.Text(), nullable=True),
    sa.Column('output_json', sa.Text(), nullable=True),
    sa.Column('message', sa.String(length=300), nullable=True),
    sa.ForeignKeyConstraint(['actor_user_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['case_id'], ['cases.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('case_id', 'seq', name='uq_case_event_seq')
    )
    with op.batch_alter_table('case_events', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_case_events_case_id'), ['case_id'], unique=False)




def downgrade() -> None:
    
    with op.batch_alter_table('case_events', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_case_events_case_id'))

    op.drop_table('case_events')
    with op.batch_alter_table('cases', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_cases_status'))
        batch_op.drop_index(batch_op.f('ix_cases_share_org_id'))
        batch_op.drop_index(batch_op.f('ix_cases_household_id'))
        batch_op.drop_index(batch_op.f('ix_cases_animal_id'))

    op.drop_table('cases')

