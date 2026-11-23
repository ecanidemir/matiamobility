# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Drop the global no-create check list view.

The menu-only no-New rule was implemented as an inherited view, but a
view extension applies everywhere it is used: the transfer QC Checks
button lost its New button too, so checks became UI-uncreatable.
The menu action now carries ``create=False`` context instead; this step
removes the orphan record (deleting the XML alone never drops the DB
row, so without this the extension would keep hiding New on staging).

Idempotent: reruns find nothing and change nothing.
"""

import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Unlink the orphan no-create list view if still present.

    :param cr: database cursor.
    :param version: module version being installed (unused).
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    view = env.ref(
        "matiamobility_qc.view_qc_check_list_no_create",
        raise_if_not_found=False,
    )
    if not view:
        _logger.info("qc no-create list view already gone; nothing to do.")
        return
    view.unlink()
    _logger.info("qc no-create list view removed; menu uses create=False.")
