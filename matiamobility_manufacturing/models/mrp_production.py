# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Route MO closing through the controlled produce wizard.

Standard Odoo 19 has no separate produce wizard: the Produce / Produce All
buttons both call :meth:`button_mark_done`. This override opens our wizard
first so missing time and lot/serial data blocks the close. Subcontract
orders have no Produce button at all (header replaced in
``mrp_subcontracting``); they bypass the wizard.
"""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class MrpProduction(models.Model):
    """Add manual time and the controlled-produce entry point."""

    _inherit = "mrp.production"

    manual_duration = fields.Float(
        string="Manual Time (min)",
        copy=False,
        help="Actual time for orders without work orders (minutes).",
    )

    @api.constrains("manual_duration")
    def _check_manual_duration(self):
        """Block negative manual time (also writable outside the wizard).

        @raises ValidationError: on negative values.
        """
        for order in self:
            if order.manual_duration < 0:
                raise ValidationError(_("Manual time cannot be negative."))

    def button_mark_done(self):
        """Open the controlled produce wizard instead of closing directly.

        Single in-house orders open the wizard. Empty calls (e.g. standard
        ``stock.picking._action_done`` with no linked subcontract production)
        return True; multi-selects fall back to the standard flow, which
        natively handles batches.

        @return: wizard window action, or the standard result when the
            wizard does not apply (empty, multi-select, subcontract,
            wrong state).
        """
        if not self:
            return True
        if len(self) != 1:
            return super().button_mark_done()
        if self.env.context.get("skip_produce_wizard"):
            return super().button_mark_done()
        # mrp_subcontracting is optional: field exists only with it.
        if "subcontractor_id" in self._fields and self.subcontractor_id:
            return super().button_mark_done()
        if self.state not in ("confirmed", "progress", "to_close"):
            return super().button_mark_done()
        remaining = self.product_qty - self.qty_produced
        if self.product_uom_id.compare(remaining, 0.0) <= 0:
            return super().button_mark_done()
        return {
            "type": "ir.actions.act_window",
            "name": _("Controlled Produce"),
            "res_model": "matiamobility.manufacturing.produce.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_mo_id": self.id},
        }
