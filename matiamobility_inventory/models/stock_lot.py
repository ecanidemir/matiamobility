# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Odoo 15 genealogy tab on the lot/serial form."""

from odoo import fields, models


class StockLot(models.Model):
    """Expose archive genealogy lines on ``stock.lot``.

    The One2many holds no column (computed reverse relation), so adding
    it changes no table and cannot hit the deploy-window stored-field trap.
    """

    _inherit = "stock.lot"

    genealogy_line_ids = fields.One2many(
        "matiamobility.lot.genealogy",
        "finished_lot_id",
        string="Odoo 15 Genealogy",
        help="What the Odoo 15 manufacturing order consumed for this lot, "
        "or which supplier delivery brought it in (archive, read-only).",
    )
