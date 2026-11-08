# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Open an NCR from any stock transfer."""

from odoo import _, models


class StockPicking(models.Model):
    """Add the NCR button to stock transfers."""

    _inherit = "stock.picking"

    def action_open_ncr(self):
        """Open the NCR wizard prefilled from this transfer.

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
                "default_source_type": "picking",
                "default_picking_id": self.id,
            },
        }

    def action_open_qc_checks(self):
        """Open the inspection checks of this transfer (create from list).

        :return: checks list action with creation defaults.
        """
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("QC Checks"),
            "res_model": "matiamobility.qc.check",
            "view_mode": "list,form",
            "domain": [("picking_id", "=", self.id)],
            "context": {
                "default_source_type": "picking",
                "default_picking_id": self.id,
            },
        }
