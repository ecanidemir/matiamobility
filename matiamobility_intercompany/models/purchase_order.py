import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class PurchaseOrder(models.Model):
    """Find the receipt that belongs to an intercompany transfer.

    Also carry a stored mirror flag so intercompany purchase orders can be
    found with a list filter instead of following the OCA link by hand.
    """

    _inherit = "purchase.order"

    x_intercompany_sale_ids = fields.One2many(
        comodel_name="sale.order",
        inverse_name="auto_purchase_order_id",
        string="Intercompany Sales",
        readonly=True,
        help="Sales orders created from this purchase order by the intercompany synchronization.",
    )
    x_intercompany_transfer = fields.Boolean(
        string="Intercompany Transfer",
        compute="_compute_x_intercompany_transfer",
        compute_sudo=True,
        store=True,
        index=True,
        copy=False,
        help="Whether this purchase order is part of a company transfer.",
    )

    @api.depends("x_intercompany_sale_ids")
    def _compute_x_intercompany_transfer(self):
        """Mirror the OCA sale link as a stored, searchable flag.

        The OCA ``intercompany_sale_order_id`` is a non-stored compute with
        no ``@api.depends``, so a flag depending on it would go stale: it is
        computed once and never recomputed when the sale order is created
        later. Depending on this reverse One2many instead lets Odoo
        invalidate the flag exactly when a sale order gains or loses its
        ``auto_purchase_order_id`` link. ``compute_sudo`` matches the OCA
        field: record rules hide the other company's sale order from regular
        users.
        """
        for order in self:
            order.x_intercompany_transfer = bool(order.x_intercompany_sale_ids)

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
