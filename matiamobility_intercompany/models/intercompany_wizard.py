from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError


class IntercompanyTransferWizard(models.TransientModel):
    """Start a company-to-company transfer from Inventory.

    The transfer is always initiated by the buying side: the wizard creates
    the purchase order of the receiving company and confirms it, so OCA
    ``purchase_sale_inter_company`` creates the matching sale order of the
    sending company. The sale order stays in draft on purpose; the seller
    approves it by hand.
    """

    _name = "matiamobility.intercompany.transfer.wizard"
    _description = "Start Company Transfer"

    seller_company_id = fields.Many2one(
        comodel_name="res.company",
        string="Sending Company",
        required=True,
        default=lambda self: self._default_seller_company(),
        help="Company that sells and ships the goods.",
    )
    buyer_company_id = fields.Many2one(
        comodel_name="res.company",
        string="Receiving Company",
        required=True,
        default=lambda self: self._default_buyer_company(),
        help="Company that buys and receives the goods.",
    )
    line_ids = fields.One2many(
        comodel_name="matiamobility.intercompany.transfer.wizard.line",
        inverse_name="wizard_id",
        string="Products",
        help="Products to transfer at the agreed transfer price.",
    )

    @api.model
    def _default_seller_company(self):
        """Return the home company as the default sender."""
        return self.env.ref("base.main_company")

    @api.model
    def _default_buyer_company(self):
        """Return the US company as the default receiver, if any."""
        return self.env["res.company"].search(
            [("partner_id.country_id.code", "=", "US")], limit=1
        )

    def action_start(self):
        """Create and confirm the purchase order that starts the transfer."""
        self.ensure_one()
        seller = self.seller_company_id
        buyer = self.buyer_company_id
        if seller == buyer:
            raise UserError(
                self.env._("Sending and receiving companies must be different.")
            )
        if not self.line_ids:
            raise UserError(self.env._("Add at least one product line."))
        for line in self.line_ids:
            line._check_transfer_line(seller, buyer)
        purchase = self.env["purchase.order"].sudo().with_company(buyer.id)
        order = purchase.create(
            {
                # The buying company owns the order no matter which env the
                # OCA callback switches to later.
                "company_id": buyer.id,
                "partner_id": seller.partner_id.id,
                # The PO opens in the buyer's currency (e.g. a US buyer
                # enters prices in USD). The OCA creation gate compares the
                # PO currency with the buyer partner's sales pricelist as
                # seen by the seller company, so that pricelist must be in
                # the buyer currency (see plans/intercompany_transfer.md).
                "currency_id": buyer.currency_id.id,
                # Keep the real initiator as owner/author instead of OdooBot:
                # the records themselves are created with sudo on purpose.
                "user_id": self.env.uid,
                "order_line": [
                    (
                        0,
                        0,
                        {
                            "product_id": line.product_id.id,
                            "product_qty": line.quantity,
                            "price_unit": line.price_unit,
                        },
                    )
                    for line in self.line_ids
                ],
            }
        )
        order.button_confirm()
        sale = order.intercompany_sale_order_id
        # Drop sudo for the chatter post so the author is the real user.
        order.with_user(self.env.user).message_post(
            body=self.env._(
                "Company transfer started from %(seller)s to %(buyer)s. "
                "Counterpart sale order: %(sale)s.",
                seller=seller.display_name,
                buyer=buyer.display_name,
                sale=sale.display_name if sale else self.env._("not created"),
            )
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": "purchase.order",
            "res_id": order.id,
            "view_mode": "form",
            "target": "current",
        }


class IntercompanyTransferWizardLine(models.TransientModel):
    """One product line of a company transfer."""

    _name = "matiamobility.intercompany.transfer.wizard.line"
    _description = "Company Transfer Line"

    wizard_id = fields.Many2one(
        comodel_name="matiamobility.intercompany.transfer.wizard",
        string="Transfer",
        required=True,
        ondelete="cascade",
    )
    product_id = fields.Many2one(
        comodel_name="product.product",
        string="Product",
        required=True,
        help="Product to transfer. Services cannot be transferred.",
    )
    quantity = fields.Float(
        string="Quantity",
        required=True,
        default=1.0,
        help="Quantity to transfer in the product unit of measure.",
    )
    price_unit = fields.Float(
        string="Transfer Price",
        required=True,
        help="Agreed transfer price. It is carried to the sale order as is.",
    )

    def _check_transfer_line(self, seller, buyer):
        """Validate this line against both companies, with a usable error."""
        self.ensure_one()
        product = self.product_id
        if self.quantity <= 0:
            raise UserError(
                self.env._(
                    "Quantity must be positive for product %(product)s.",
                    product=product.display_name,
                )
            )
        if self.price_unit < 0:
            raise UserError(
                self.env._(
                    "Transfer price cannot be negative for product %(product)s.",
                    product=product.display_name,
                )
            )
        if product.type == "service":
            raise UserError(
                self.env._(
                    "Product %(product)s is a service and cannot be "
                    "transferred between companies.",
                    product=product.display_name,
                )
            )
        for company in (seller, buyer):
            if company not in self.env.user.company_ids:
                raise UserError(
                    self.env._(
                        "Enable company %(company)s for your user first. "
                        "The transfer needs access to both companies.",
                        company=company.display_name,
                    )
                )
        if product.company_id and product.company_id not in (seller, buyer):
            raise UserError(
                self.env._(
                    "Product %(product)s belongs to %(company)s, which is "
                    "outside this transfer.",
                    product=product.display_name,
                    company=product.company_id.display_name,
                )
            )
        for company, role_label in (
            (seller, self.env._("sending")),
            (buyer, self.env._("receiving")),
        ):
            try:
                product.with_company(company.id).read(["display_name"])
            except AccessError:
                raise UserError(
                    self.env._(
                        "Product %(product)s is not accessible in the "
                        "%(role)s company (%(company)s). Enable both "
                        "companies for your user or ask an administrator.",
                        product=product.display_name,
                        role=role_label,
                        company=company.display_name,
                    )
                ) from None
