# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Sale order entry point for the order-price apply wizard.

The header button (draft and confirmed orders, sales users only) opens
``matiamobility.sale.so.price.wizard`` pre-filled by its ``create()``
with one preview line per product order line. The wizard itself
validates state and sales-group membership again at apply time, so the
button visibility is a convenience, not the only gate.
"""

from odoo import models
from odoo.exceptions import AccessError, UserError

SALES_GROUP = "sales_team.group_sale_salesman"
APPLIABLE_STATES = ("draft", "sale")


class SaleOrder(models.Model):
    """Open the price-apply wizard from a sales order."""

    _inherit = "sale.order"

    def action_open_so_price_apply_wizard(self):
        """Open the apply wizard with the order's priced preview lines.

        :return: act_window action opening the pre-filled wizard in a
            popup (the wizard is created here so its preview lines are
            already computed when the form renders).
        :raises UserError: order is neither draft nor confirmed.
        :raises AccessError: user is not in the sales group.
        """
        self.ensure_one()
        if self.state not in APPLIABLE_STATES:
            raise UserError(self.env._(
                "Prices can only be applied from a draft or confirmed "
                "sales order. Current status: %(state)s.",
                state=self.state,
            ))
        if not self.env.user.has_group(SALES_GROUP):
            raise AccessError(self.env._(
                "Only sales users can apply order prices to products."))
        wizard = self.env["matiamobility.sale.so.price.wizard"].create(
            {"sale_order_id": self.id})
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Apply Order Prices"),
            "res_model": "matiamobility.sale.so.price.wizard",
            "res_id": wizard.id,
            "view_mode": "form",
            "views": [[False, "form"]],
            "target": "new",
        }
