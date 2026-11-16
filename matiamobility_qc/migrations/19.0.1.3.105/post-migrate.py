# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Normalize ``supplier_related`` after the Yes/No conversion.

The pre-migrate step maps every boolean one-to-one ('yes'/'no', NULL
stays NULL so the form forces an explicit answer). This step only heals
unexpected leftovers (e.g. a restore landed between the two steps):
anything neither 'yes', 'no', nor NULL becomes 'no', matching the old
unticked default. Stock moves, states, and history are untouched.

Idempotent: reruns find nothing to fix and change nothing.
"""

import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Map stray values to 'no' and log the final distribution.

    :param cr: database cursor.
    :param version: module version being installed (unused).
    """
    cr.execute(
        """
        SELECT COUNT(*) FROM information_schema.tables
        WHERE table_name = 'matiamobility_ncr'
        """
    )
    if not cr.fetchone()[0]:
        return
    cr.execute(
        """
        UPDATE matiamobility_ncr
        SET supplier_related = 'no'
        WHERE supplier_related IS NOT NULL
          AND supplier_related NOT IN ('yes', 'no')
        """
    )
    fixed = cr.rowcount
    cr.execute(
        """
        SELECT
            COUNT(*) FILTER (WHERE supplier_related = 'yes'),
            COUNT(*) FILTER (WHERE supplier_related = 'no'),
            COUNT(*) FILTER (WHERE supplier_related IS NULL)
        FROM matiamobility_ncr
        """
    )
    yes_count, no_count, null_count = cr.fetchone()
    _logger.info(
        "supplier_related Yes/No migration: %d yes, %d no, %d unanswered "
        "(%d stray values mapped to no).",
        yes_count,
        no_count,
        null_count,
        fixed,
    )
