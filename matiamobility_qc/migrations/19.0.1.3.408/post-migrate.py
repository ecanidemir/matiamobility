# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Add plan_type to the revision uniqueness scope.

Plans gain a ``plan_type`` (incoming / production_tracking), so a
template may hold one revision sequence per type. The unique
constraint moves from (product_tmpl_id, version) to
(product_tmpl_id, plan_type, version); existing rows are incoming
plans. Also backfills any NULL plan_type defensively.

Idempotent: the constraint is only rebuilt when the current
definition does not already cover plan_type.
"""

import logging

_logger = logging.getLogger(__name__)

CONSTRAINT = "matiamobility_qc_plan_name_version_unique"


def migrate(cr, version):
    """Rebuild the plan revision constraint for the plan_type scope.

    :param cr: database cursor.
    :param version: module version being installed (unused).
    """
    cr.execute(
        "UPDATE matiamobility_qc_plan SET plan_type = 'incoming' "
        "WHERE plan_type IS NULL"
    )
    cr.execute(
        "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
        "WHERE conname = %s",
        (CONSTRAINT,),
    )
    row = cr.fetchone()
    if row and "plan_type" in row[0]:
        _logger.info("plan revision constraint already scoped by plan_type")
        return
    cr.execute(
        f"ALTER TABLE matiamobility_qc_plan DROP CONSTRAINT IF EXISTS {CONSTRAINT}"
    )
    cr.execute(
        f"ALTER TABLE matiamobility_qc_plan ADD CONSTRAINT {CONSTRAINT} "
        "UNIQUE(product_tmpl_id, plan_type, version)"
    )
    _logger.info("plan revision constraint rebuilt with plan_type scope")
