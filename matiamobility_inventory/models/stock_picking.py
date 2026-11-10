# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Helpers for transfer operations.

Adds a header button that zeroes the done quantities of every open
line, so single-product processing no longer needs manual zeroing
of the other lines. Reservations are untouched; validating after
zeroing creates the standard backorder for the rest.
"""

from odoo import _, models
from odoo.exceptions import UserError


class StockPicking(models.Model):
    """Clear done quantities on stock pickings."""

    _inherit = "stock.picking"

    def action_clear_done_quantities(self):
        """Set done quantity to zero on all open moves and their lines.

        Only moves outside ``done``/``cancel`` are touched. Reserved
        availability is preserved, so availability checks stay valid.

        @return: True.
        """
        open_moves = self.move_ids.filtered(
            lambda m: m.state not in ("done", "cancel")
        )
        if not open_moves:
            raise UserError(_("There are no open lines to clear."))
        for move in open_moves:
            move.quantity = 0
            move.move_line_ids.filtered(
                lambda ml: ml.state not in ("done", "cancel")
            ).quantity = 0
        return True
