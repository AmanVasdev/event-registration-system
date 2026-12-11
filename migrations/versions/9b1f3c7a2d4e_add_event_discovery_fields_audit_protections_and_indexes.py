"""Add event discovery fields, audit protections and query indexes

Revision ID: 9b1f3c7a2d4e
Revises: 4f67867e06df
Create Date: 2026-12-12 10:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '9b1f3c7a2d4e'
down_revision = '4f67867e06df'
branch_labels = None
depends_on = None


def _drop_history_triggers():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS registration_history_no_update ON registration_history")
        op.execute("DROP TRIGGER IF EXISTS registration_history_no_delete ON registration_history")
        op.execute("DROP FUNCTION IF EXISTS prevent_registration_history_mutation()")
    else:
        op.execute("DROP TRIGGER IF EXISTS registration_history_no_update")
        op.execute("DROP TRIGGER IF EXISTS registration_history_no_delete")


def upgrade():
    with op.batch_alter_table('events', schema=None) as batch_op:
        batch_op.add_column(sa.Column(
            'category', sa.String(length=40), nullable=False,
            server_default='Conference',
        ))
        batch_op.add_column(sa.Column('cover_image_url', sa.String(length=500), nullable=True))

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        # NOT VALID protects existing production rows from a failing deploy.
        # New inserts and updates are still checked immediately.
        op.create_check_constraint(
            'check_event_dates', 'events', 'end_date > start_date',
            postgresql_not_valid=True,
        )
    else:
        with op.batch_alter_table('events', schema=None) as batch_op:
            batch_op.create_check_constraint('check_event_dates', 'end_date > start_date')

    op.create_index(
        'ix_events_archived_start', 'events', ['is_archived', 'start_date'],
        unique=False,
    )
    op.create_index(
        'ix_registrations_session_status', 'registrations', ['session_id', 'status'],
        unique=False,
    )
    op.create_index(
        'ix_registrations_expires_reserved', 'registrations', ['expires_at'],
        unique=False,
        postgresql_where=sa.text("status = 'reserved'"),
        sqlite_where=sa.text("status = 'reserved'"),
    )
    op.create_index(
        'ix_registrations_checked_in_at', 'registrations', ['checked_in_at'],
        unique=False,
    )

    # The ORM listeners in app/models/registration_history.py stop accidental
    # updates from the application.  These triggers close the same door for
    # direct SQL and for future code that bypasses the ORM.
    if bind.dialect.name == "postgresql":
        op.execute(
            """
            CREATE OR REPLACE FUNCTION prevent_registration_history_mutation()
            RETURNS trigger AS $$
            BEGIN
                RAISE EXCEPTION 'registration_history is append-only';
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        op.execute(
            """
            CREATE TRIGGER registration_history_no_update
            BEFORE UPDATE ON registration_history
            FOR EACH ROW EXECUTE FUNCTION prevent_registration_history_mutation();
            """
        )
        op.execute(
            """
            CREATE TRIGGER registration_history_no_delete
            BEFORE DELETE ON registration_history
            FOR EACH ROW EXECUTE FUNCTION prevent_registration_history_mutation();
            """
        )
    else:
        op.execute(
            """
            CREATE TRIGGER registration_history_no_update
            BEFORE UPDATE ON registration_history
            BEGIN
                SELECT RAISE(ABORT, 'registration_history is append-only');
            END;
            """
        )
        op.execute(
            """
            CREATE TRIGGER registration_history_no_delete
            BEFORE DELETE ON registration_history
            BEGIN
                SELECT RAISE(ABORT, 'registration_history is append-only');
            END;
            """
        )


def downgrade():
    _drop_history_triggers()

    op.drop_index('ix_registrations_checked_in_at', table_name='registrations')
    op.drop_index(
        'ix_registrations_expires_reserved', table_name='registrations',
        postgresql_where=sa.text("status = 'reserved'"),
        sqlite_where=sa.text("status = 'reserved'"),
    )
    op.drop_index('ix_registrations_session_status', table_name='registrations')
    op.drop_index('ix_events_archived_start', table_name='events')

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.drop_constraint('check_event_dates', 'events', type_='check')
    else:
        with op.batch_alter_table('events', schema=None) as batch_op:
            batch_op.drop_constraint('check_event_dates', type_='check')

    with op.batch_alter_table('events', schema=None) as batch_op:
        batch_op.drop_column('cover_image_url')
        batch_op.drop_column('category')
