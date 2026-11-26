from odoo import api, fields, models
from odoo.exceptions import UserError


class SaleOrder(models.Model):
    """Create the counterpart purchase order on confirmation.

    The sale order is the source document in both directions: a TR sale
    order with a US customer creates a US purchase order, and a US sale
    order with a TR customer creates a TR purchase order. The purchase
    order stays in draft; the buying company confirms it by hand.
    """

    _inherit = "sale.order"

    x_intercompany_purchase_id = fields.Many2one(
        comodel_name="purchase.order",
        string="Intercompany Purchase",
        readonly=True,
        copy=False,
        index=True,
        help="Purchase order created in the other company from this sale order.",
    )
    x_intercompany_transfer = fields.Boolean(
        string="Intercompany Transfer",
        compute="_compute_x_intercompany_transfer",
        compute_sudo=True,
        store=True,
        index=True,
        copy=False,
        help="Whether this sale order is part of a company transfer.",
    )

    @api.depends("auto_purchase_order_id", "x_intercompany_purchase_id")
    def _compute_x_intercompany_transfer(self):
        """Mark OCA-generated and SO-generated intercompany sales."""
        for order in self:
            order.x_intercompany_transfer = bool(
                order.auto_purchase_order_id or order.x_intercompany_purchase_id
            )

    def action_confirm(self):
        """Confirm the sale, then open the draft purchase of the other company."""
        res = super().action_confirm()
        for order in self.filtered(lambda so: so.state == "sale"):
            try:
                order._create_intercompany_purchase()
            except Exception as error:  # noqa: BLE001 - confirm must survive
                order._notify_intercompany_po_failure(error)
        return res

    def _intercompany_dest_company(self):
        """Return the buying company when the customer is intercompany.

        @return: the destination company record, or an empty recordset when
            the customer is not another company of this database.
        """
        self.ensure_one()
        partner = self.partner_id.sudo()
        commercial = partner.commercial_partner_id
        dests = commercial.ref_company_ids.filtered(
            lambda company: company != self.company_id
        )
        if len(dests) > 1:
            raise UserError(
                self.env._(
                    "Customer %(partner)s refers to several companies; "
                    "use one customer per company for intercompany sales.",
                    partner=self.partner_id.display_name,
                )
            )
        return dests[:1]

    def _create_intercompany_purchase(self):
        """Create the draft purchase order of the buying company."""
        self.ensure_one()
        if self.x_intercompany_purchase_id or self.auto_purchase_order_id:
            return self.env["purchase.order"]
        if self.env.context.get("skip_intercompany_po_creation"):
            return self.env["purchase.order"]
        dest_company = self._intercompany_dest_company()
        if not dest_company:
            return self.env["purchase.order"]
        product_lines = self.order_line.filtered(
            lambda line: not line.display_type and line.product_id
        )
        if not product_lines:
            return self.env["purchase.order"]
        seller_company = self.company_id
        vendor = seller_company.sudo().partner_id
        if not vendor:
            raise UserError(
                self.env._(
                    "Company %(company)s has no partner, so no purchase "
                    "order can be created from %(sale)s.",
                    company=seller_company.display_name,
                    sale=self.name,
                )
            )
        purchase = self.env["purchase.order"].sudo().with_company(dest_company.id)
        order = purchase.create(
            {
                "company_id": dest_company.id,
                "partner_id": vendor.id,
                "currency_id": self.currency_id.id,
                "origin": self.name,
                "user_id": self.user_id.id or self.env.uid,
                "x_intercompany_sale_id": self.id,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": line.product_id.id,
                            "product_qty": line.product_uom_qty,
                            "product_uom_id": line.product_uom_id.id,
                            "price_unit": line.price_unit,
                            "discount": line.discount,
                            "name": line.name,
                            "x_intercompany_sale_line_id": line.id,
                            "date_planned": self.commitment_date or self.date_order,
                        },
                    )
                    for line in product_lines
                ],
            }
        )
        self.sudo().write({"x_intercompany_purchase_id": order.id})
        order.with_user(self.env.user).message_post(
            body=self.env._(
                "Created from intercompany sale order %(sale)s.",
                sale=self.display_name,
            )
        )
        self.message_post(
            body=self.env._(
                "Intercompany purchase order created: %(po)s.",
                po=order._get_html_link(),
            )
        )
        return order

    def _notify_intercompany_po_failure(self, error):
        """Schedule an activity so a human can create the purchase by hand."""
        self.ensure_one()
        user = self.user_id or self.env.user
        self.sudo().activity_schedule(
            "mail.mail_activity_data_warning",
            fields.Date.context_today(self),
            note=self.env._(
                "The intercompany purchase order could not be created "
                "from sale order %(sale)s: %(error)s",
                sale=self.name,
                error=str(error),
            ),
            user_id=user.id,
        )
