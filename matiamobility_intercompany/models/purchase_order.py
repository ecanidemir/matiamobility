import logging

from odoo import models

_logger = logging.getLogger(__name__)


class PurchaseOrder(models.Model):
    """Find the receipt that belongs to an intercompany transfer."""

    _inherit = "purchase.order"

    def _prepare_sale_order_line_data(self, purchase_line, dest_company, sale_order):
        """Carry the agreed purchase price to the intercompany sale line.

        The base implementation builds the sale line through a product onchange,
        so the line is priced from the seller's pricelist and the price the buyer
        negotiated is silently dropped. The purchase price is the transfer price,
        so it is copied as is. When the two documents do not share a currency the
        base value is kept, because a raw copy would be wrong.
        """
        values = super()._prepare_sale_order_line_data(
            purchase_line, dest_company, sale_order
        )
        if purchase_line.display_type in ("line_section", "line_note"):
            return values
        if purchase_line.sudo().currency_id == sale_order.sudo().currency_id:
            values["price_unit"] = purchase_line.price_unit
        else:
            _logger.warning(
                "Intercompany price not carried for %s: PO currency %s vs "
                "SO currency %s; pricelist price kept.",
                purchase_line.display_name,
                purchase_line.currency_id.name,
                sale_order.currency_id.name,
            )
        return values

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
