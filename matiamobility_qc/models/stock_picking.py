# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Open an NCR from any stock transfer."""

import logging

from odoo import _, models

_logger = logging.getLogger(__name__)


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

    def _action_done(self):
        """Refresh linked NCR badges after validation.

        Receipt-based vendor returns complete outside the NCR (standard
        Return button), so their stored execution badge would stay
        stale. After any return picking validates, recompute the NCRs
        linked to its receipt. Never breaks the validation itself.

        :return: super result.
        """
        res = super()._action_done()
        for picking in self:
            receipt = picking.return_id
            if (
                not receipt.exists()
                or receipt.state != "done"
                or receipt.picking_type_id.code != "incoming"
            ):
                continue
            try:
                ncrs = self.env["matiamobility.ncr"].search(
                    [
                        ("picking_id", "=", receipt.id),
                        ("decision", "=", "vendor_return"),
                        ("state", "=", "decided"),
                    ]
                )
                if ncrs:
                    ncrs._compute_execution_status()
            except Exception:
                _logger.warning(
                    "NCR badge refresh skipped for %s",
                    picking.name,
                    exc_info=True,
                )
        return res
