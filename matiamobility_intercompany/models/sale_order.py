from odoo import api, fields, models


class SaleOrder(models.Model):
    """Mark sales orders created from an intercompany purchase order.

    The OCA link ``auto_purchase_order_id`` is a plain stored Many2one, so a
    stored flag depending on it is always fresh: the sale order is created
    with the link already set. ``compute_sudo`` mirrors the purchase side,
    keeping the recompute safe under multi-company record rules.
    """

    _inherit = "sale.order"

    x_intercompany_transfer = fields.Boolean(
        string="Intercompany Transfer",
        compute="_compute_x_intercompany_transfer",
        compute_sudo=True,
        store=True,
        index=True,
        copy=False,
        help="Whether this sale order was created from an intercompany purchase order.",
    )

    @api.depends("auto_purchase_order_id")
    def _compute_x_intercompany_transfer(self):
        """Mirror the OCA purchase link as a stored, searchable flag."""
        for order in self:
            order.x_intercompany_transfer = bool(order.auto_purchase_order_id)
