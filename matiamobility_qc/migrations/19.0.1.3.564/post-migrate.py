# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0).
"""Create the picking-check partial unique index on existing databases.

The index is also created by the post-init hook on fresh installs,
but post-init does not re-run on module upgrade \u2014 staging evidence:
after the .562/.563 auto-upgrades the index was absent and the
pre-index duplicate drafts were still present. This migration
re-runs the same dedupe + index creation for databases upgrading
across this version.
"""

import logging

from odoo import SUPERUSER_ID, api
from odoo.addons.matiamobility_qc import ensure_qc_check_unique_index

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    ensure_qc_check_unique_index(env)
    _logger.info("QC check partial unique index ensured by migration.")
