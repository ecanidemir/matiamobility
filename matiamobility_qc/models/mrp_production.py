# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Open an NCR from a manufacturing order."""

from odoo import _, models


class MrpProduction(models.Model):
    """Add the NCR button to manufacturing orders."""

    _inherit = "mrp.production"

    def action_open_ncr(self):
        """Open the NCR wizard prefilled from this order.

        :return: wizard window action.
        """
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Open NCR"),
            "res_model": "matiamobility.ncr.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_source_type": "production",
                "default_production_id": self.id,
            },
        }

    def action_open_qc_check(self):
        """Open the inspection check of this order (create if missing).

        :return: check form action.
        """
        self.ensure_one()
        check_model = self.env["matiamobility.qc.check"]
        check = check_model.search(
            [("production_id", "=", self.id)], limit=1
        )
        if not check:
            check = check_model.create(
                {
                    "source_type": "production",
                    "production_id": self.id,
                    "product_id": self.product_id.id,
                    "product_uom_qty": self.product_qty,
                    "uom_id": self.product_uom_id.id,
                    "company_id": self.company_id.id,
                }
            )
        return {
            "type": "ir.actions.act_window",
            "name": _("QC Check"),
            "res_model": "matiamobility.qc.check",
            "res_id": check.id,
            "view_mode": "form",
        }
