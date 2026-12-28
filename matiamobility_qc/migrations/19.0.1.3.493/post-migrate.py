# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Backfill check usage type from the frozen plan.

``matiamobility.qc.check.plan_type`` changed from a related field to
a stored usage field (incoming receipts vs the final production
control check, both resolving to the product's single control plan).
Existing checks keep the type of the plan they froze against.
"""

import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    cr.execute(
        """
        UPDATE matiamobility_qc_check AS c
           SET plan_type = p.plan_type
          FROM matiamobility_qc_plan AS p
         WHERE c.plan_id = p.id
           AND (c.plan_type IS NULL OR c.plan_type = '')
        """
    )
    _logger.info("Backfilled check plan_type on %s checks.", cr.rowcount)
