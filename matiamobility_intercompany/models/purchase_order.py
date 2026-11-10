import logging

from odoo import models

_logger = logging.getLogger(__name__)


class PurchaseOrder(models.Model):
    """Find the receipt that belongs to an intercompany transfer."""

    _inherit = "purchase.order"

    def _get_intercompany_open_receipt(self):
        """Return the open receipt of this order that is not a return.

        When several candidates exist, the unpaired one is preferred. The choice
        is logged because the caller cannot ask the user at that point.
        """
        self.ensure_one()
        candidates = self.picking_ids.filtered(
            lambda picking: picking.state not in ("done", "cancel")
            and not picking.return_id
            and picking.picking_type_id.code == "incoming"
        )
        if not candidates:
            return self.env["stock.picking"]
        unpaired = candidates.filtered(
            lambda picking: not picking.intercompany_picking_id
        )
        chosen = unpaired or candidates
        if len(chosen) > 1:
            _logger.warning(
                "Purchase order %s has %s open receipts; using %s.",
                self.name,
                len(chosen),
                chosen[0].name,
            )
        return chosen[:1]
