"""Backfill open intercompany receipts from already done deliveries.

When the seller validates the delivery before the buyer confirms the
purchase order, no receipt exists yet for the delivery sync to fill, so
the receipt stays empty (e.g. staging WHUS/IN/26-00014). The purchase
confirm hook covers new transfers from now on; this migration heals the
receipts stuck the same way before the upgrade.
"""

import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Fill every open unpaired intercompany receipt from done deliveries.

    @param cr: database cursor.
    @param version: module version being installed.
    @return: None. One receipt failing never blocks the migration.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    receipts = env["stock.picking"].search(
        [
            ("picking_type_id.code", "=", "incoming"),
            ("state", "not in", ("done", "cancel")),
            ("intercompany_picking_id", "=", False),
        ]
    )
    for receipt in receipts.filtered(
        lambda picking: picking._is_intercompany_receipt()
    ):
        try:
            with env.cr.savepoint():
                receipt._pull_intercompany_from_done_deliveries()
        except Exception:  # noqa: BLE001 - logged, never raised
            _logger.warning(
                "Intercompany receipt backfill failed for %s",
                receipt.name,
                exc_info=True,
            )
