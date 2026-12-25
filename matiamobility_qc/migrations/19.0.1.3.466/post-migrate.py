# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Backfill the BoM fingerprint on existing instruction plans.

Plans created before the fingerprint field existed start from the
current BoM state, so they do not raise a spurious change banner.
Idempotent: only empty fingerprints are filled.
"""

import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    from odoo import SUPERUSER_ID, api

    env = api.Environment(cr, SUPERUSER_ID, {})
    plans = env["matiamobility.qc.plan"].search(
        [
            ("plan_type", "=", "instruction"),
            ("bom_fingerprint", "in", [False, ""]),
        ]
    )
    for plan in plans:
        fingerprint = env["matiamobility.qc.plan"]._bom_fingerprint(
            plan.product_tmpl_id
        )
        plan.with_context(qc_skip_rev_log=True).write(
            {"bom_fingerprint": fingerprint}
        )
    _logger.info("BoM fingerprint backfill: %s plans", len(plans))
