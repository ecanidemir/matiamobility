"""Backfill sale delivery dates from completed intercompany receipts.

Intercompany sale orders confirmed before the delivery-date stamp
existed keep an empty ``commitment_date`` even after the buying
company received everything (e.g. SO/26-00087). This migration stamps
those sale orders with the last done receipt date of their purchase,
using the same helper as the runtime hook, and never overwrites a
manually entered date.

@param cr: database cursor.
@param version: module version being installed.
@return: None. One sale order failing never blocks the migration.
"""

import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Stamp empty commitment dates of fully received intercompany sales.

    @param cr: database cursor.
    @param version: module version being installed.
    @return: None. One sale order failing never blocks the migration.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    sales = env["sale.order"].search(
        [
            ("x_intercompany_transfer", "=", True),
            ("commitment_date", "=", False),
            ("state", "not in", ("cancel", "draft")),
        ]
    )
    for sale in sales:
        try:
            purchase = sale.x_intercompany_purchase_id or sale.auto_purchase_order_id
            if not purchase:
                continue
            with env.cr.savepoint():
                if purchase._stamp_intercompany_sale_delivery_date(sale=sale):
                    _logger.info(
                        "Intercompany delivery date backfilled for %s from %s",
                        sale.name,
                        purchase.name,
                    )
        except Exception:  # noqa: BLE001 - logged, never raised
            _logger.warning(
                "Intercompany delivery date backfill failed for %s",
                sale.name,
                exc_info=True,
            )
