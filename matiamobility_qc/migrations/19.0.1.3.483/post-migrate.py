# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Seed each incoming plan's first main image from the product photo.

Plans created before plan main images existed show the template
photo separately; copying it as the first plan image makes the
editor and the form strip show the same set. Idempotent: only
plans without main images are seeded.
"""

import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    from odoo import SUPERUSER_ID, api

    env = api.Environment(cr, SUPERUSER_ID, {})
    plans = env["matiamobility.qc.plan"].with_context(active_test=False).search(
        [
            ("plan_type", "=", "incoming"),
            ("active", "=", True),
        ]
    )
    before = plans.mapped("plan_image_ids").ids
    plans._seed_main_image_from_template(force=True)
    seeded = len(plans.mapped("plan_image_ids").ids) - len(before)
    _logger.info("Seeded main image on %s incoming plans.", seeded)
