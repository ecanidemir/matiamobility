# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Warn on RES over-supply before validation.

When a resupply transfer (internal Stock -> Subcontracting) carries
more than demanded, the transfer opens an info-confirm wizard instead
of silently validating. Confirming only notes the allowance in the
chatter (PO and MO quantities stay unchanged) and resumes validation.
"""

from odoo import _, models
from odoo.exceptions import UserError

from .res_oversupply_wizard import _collect_oversupply


class StockPicking(models.Model):
    """Intercept RES validation when components exceed demand."""

    _inherit = "stock.picking"

    def button_validate(self):
        """Open the over-supply wizard when a RES sends too much.

        Batch validation with over-supply involved is refused so no
        picking is silently skipped: validate such transfers one by one.

        @return: wizard window action on over-supply, else standard result.
        """
        if self.env.context.get("skip_oversupply_check"):
            return super().button_validate()
        if len(self) > 1:
            for picking in self:
                candidates, blocks = _collect_oversupply(self.env, picking)
                if candidates or blocks:
                    raise UserError(
                        _(
                            "Validate transfers one by one when over-supply "
                            "is involved (%s)."
                        )
                        % picking.name
                    )
            return super().button_validate()
        for picking in self:
            candidates, blocks = _collect_oversupply(self.env, picking)
            if blocks:
                raise UserError("\n".join(blocks))
            if not candidates:
                continue
            if not (
                self.env.user.has_group("purchase.group_purchase_user")
                or self.env.user.has_group("mrp.group_mrp_user")
            ):
                raise UserError(
                    _(
                        "Over-supply confirmation needs Purchase or "
                        "Manufacturing rights; ask a responsible user."
                    )
                )
            wizard = self.env["matiamobility.res.oversupply.wizard"].create(
                {"picking_id": picking.id}
            )
            for cand in candidates:
                comp = cand["component"]
                self.env["matiamobility.res.oversupply.wizard.line"].create(
                    {
                        "wizard_id": wizard.id,
                        "component_id": comp.id,
                        "order_id": cand["order"].id,
                        "demand_qty": cand["demand_c"],
                        "demand_uom": comp.uom_id.display_name,
                        "sending_qty": cand["done_c"],
                        "extra_qty": cand["extra_c"],
                    }
                )
            return {
                "type": "ir.actions.act_window",
                "name": _("Confirm Over-Supply Allowance"),
                "res_model": "matiamobility.res.oversupply.wizard",
                "res_id": wizard.id,
                "view_mode": "form",
                "target": "new",
            }
        return super().button_validate()
