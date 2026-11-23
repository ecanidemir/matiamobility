# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Backfill one decision-history line per decided NCR.

Decided and closed NCRs predate the decision-history model; their live
decision fields mirror the latest decision, so each of them donates one
line (sequence 1). NCRs that already carry a line are skipped, so reruns
change nothing.

Idempotent: reruns find the lines and create nothing.
"""

import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Create the first history line for line-less decided NCRs.

    :param cr: database cursor.
    :param version: module version being installed (unused).
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    created = env["matiamobility.ncr"]._backfill_decision_history()
    _logger.info("decision history backfill finished: %d lines", created)
