# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Drop the removed NCR rework-type column (now derived on the job)."""


def migrate(cr, version):
    """Drop the orphaned ``rework_type`` column on ``matiamobility_ncr``.

    The NCR-level type selection was removed; the job computes its type
    from the consumed parts. The column holds no needed data.

    :param cr: database cursor.
    :param version: module version being installed.
    """
    cr.execute(
        "ALTER TABLE matiamobility_ncr DROP COLUMN IF EXISTS rework_type"
    )
