# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Merge the retired ``conditional_accept`` decision into ``return_stock``.

``matiamobility.ncr.decision`` drops the ``conditional_accept`` selection;
every record still holding it becomes ``return_stock`` (behavior is
identical: same concession gates, transfers, and reports). Merged ids
are staged in a temp table so the post-migrate step can chatter-note
exactly the moved records (original ``return_stock`` rows stay untouched).

Idempotent: zero matching rows is a clean no-op; reruns only re-stage
already-moved rows (post-migrate skips noted records and drops the
staging table).
"""


def migrate(cr, version):
    """Move ``conditional_accept`` rows to ``return_stock`` (if any).

    :param cr: database cursor.
    :param version: module version being migrated to (unused).
    """
    cr.execute(
        """
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'matiamobility_ncr'
        AND column_name = 'decision'
        """
    )
    if not cr.fetchall():
        return
    cr.execute(
        """
        CREATE TABLE IF NOT EXISTS ncr_conditional_merge_ids (
            ncr_id INTEGER PRIMARY KEY
        )
        """
    )
    cr.execute(
        """
        INSERT INTO ncr_conditional_merge_ids (ncr_id)
        SELECT id FROM matiamobility_ncr
        WHERE decision = 'conditional_accept'
        ON CONFLICT DO NOTHING
        """
    )
    cr.execute(
        """
        UPDATE matiamobility_ncr
        SET decision = 'return_stock'
        WHERE decision = 'conditional_accept'
        """
    )
