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
    x_intercompany_sale_id = fields.Many2one(
        comodel_name="sale.order",
        string="Intercompany Sale",
        readonly=True,
        copy=False,
        index=True,
        help="Sale order of the other company this purchase order was created from.",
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

    @api.depends("x_intercompany_sale_ids", "x_intercompany_sale_id")
    def _compute_x_intercompany_transfer(self):
        """Mirror both link directions as a stored, searchable flag.

        The OCA ``intercompany_sale_order_id`` is a non-stored compute with
        no ``@api.depends``, so a flag depending on it would go stale: it is
        computed once and never recomputed when the sale order is created
        later. Depending on the reverse One2many instead lets Odoo
        invalidate the flag exactly when a sale order gains or loses its
        ``auto_purchase_order_id`` link. ``compute_sudo`` matches the OCA
        field: record rules hide the other company's sale order from regular
        users. The SO -> PO direction uses the stored ``x_intercompany_sale_id``.
        """
        for order in self:
            order.x_intercompany_transfer = bool(
                order.x_intercompany_sale_ids or order.x_intercompany_sale_id
            )

    def _get_intercompany_sale(self):
        """Return the linked sale order, old direction first, then new.

        @return: the sale order of the other company, or an empty recordset.
        """
        self.ensure_one()
        sale = self.sudo().x_intercompany_sale_id
        if sale:
            return sale
        legacy = self.sudo().intercompany_sale_order_id
        if legacy:
            return legacy
        linked = self.sudo().x_intercompany_sale_ids[:1]
        return linked or self.env["sale.order"]

    def button_confirm(self):
        """Confirm the order, then pull already validated deliveries.

        When the seller validates the delivery before the buyer confirms
        this purchase, no receipt exists yet for the delivery sync to fill.
        Pulling here covers that order: open receipts copy lots and
        quantities from the done deliveries. A pull problem never rolls
        back the confirmation; it is logged for the buyer to handle.

        @return: the result of the standard confirmation.
        """
        res = super().button_confirm()
        for order in self.filtered(lambda po: po.sudo().x_intercompany_sale_id):
            try:
                with self.env.cr.savepoint():
                    receipt = order._get_intercompany_open_receipt()
                    if receipt:
                        receipt.sudo()._pull_intercompany_from_done_deliveries()
            except Exception:  # noqa: BLE001 - logged, never raised
                _logger.warning(
                    "Intercompany receipt pull failed on confirm of %s",
                    order.name,
                    exc_info=True,
                )
        return res

    def _inter_company_create_sale_order(self, dest_company):
        """Skip OCA creation when this purchase already has a sale order.

        Our SO -> PO purchases already point at their sale order through
        ``x_intercompany_sale_id``. Creating another sale order would
        duplicate the transfer, so the existing sale order is returned
        instead.

        @param dest_company: company OCA wants the sale order in.
        @return: the existing or newly created sale order.
        """
        existing = self.filtered(lambda po: po.sudo().x_intercompany_sale_id)
        if existing:
            return existing[:1].sudo().x_intercompany_sale_id
        return super()._inter_company_create_sale_order(dest_company)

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
