# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Pick the source shelf and lot for one consumed part from free stock.

The repair form used to offer two dropdowns per consumed-part row
(source location, then lot). This wizard replaces them with one
button: it lists the free stock rows (location, lot, free quantity)
of the row's component inside the NCR warehouse Stock/Spare scope —
the same scope the finish guard enforces — and writes the picked
source and lot back to the line. Leaving both empty keeps the
automatic consumption at finish (split across the scope). Rows are
materialized at wizard creation (transient records), with the
currently stored source/lot preselected.
"""

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..ncr_stock import (
    stock_spare_location_ids,
    user_visible_lot_ids,
)


class NcrReworkPickWizard(models.TransientModel):
    """Pick one free-stock row for a consumed part line."""

    _name = "matiamobility.ncr.rework.pick.wizard"
    _description = "NCR Repair Pick Stock"

    line_id = fields.Many2one(
        string="Consumed Part",
        comodel_name="matiamobility.ncr.rework.line",
        required=True,
        readonly=True,
        help="Consumed part row receiving the picked source and lot.",
    )
    product_id = fields.Many2one(
        string="Product",
        comodel_name="product.product",
        related="line_id.product_id",
        readonly=True,
    )
    line_ids = fields.One2many(
        string="Stock Rows",
        comodel_name="matiamobility.ncr.rework.pick.line",
        inverse_name="wizard_id",
        help="Free stock of the component in the warehouse scope.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        """Materialize the free-stock rows of each picked line.

        :param vals_list: wizard values holding ``line_id``.
        :return: created wizard records.
        """
        for vals in vals_list:
            line = self.env["matiamobility.ncr.rework.line"].browse(
                vals.get("line_id")
            )
            if not line:
                continue
            rows = self._stock_rows(line)
            vals["line_ids"] = [(0, 0, row) for row in rows]
        return super().create(vals_list)

    def _stock_rows(self, line):
        """Build pick rows from free quants of the line's component.

        :param line: ``matiamobility.ncr.rework.line`` record (single).
        :return: list of pick-line value dicts, preselecting the
            currently stored source/lot row.
        """
        scope_ids = stock_spare_location_ids(
            self.env, line.job_id.ncr_id.warehouse_id
        )
        if not scope_ids:
            return []
        free_by_key = {}
        for quant in self.env["stock.quant"].sudo().search(
            [
                ("product_id", "=", line.product_id.id),
                ("location_id", "child_of", scope_ids),
                ("quantity", ">", 0),
            ]
        ):
            key = (quant.location_id.id, quant.lot_id.id or False)
            free_by_key.setdefault(key, 0.0)
            free_by_key[key] += quant.quantity - quant.reserved_quantity
        lot_ids = [key[1] for key in free_by_key if key[1]]
        visible_lots = set(user_visible_lot_ids(self.env, lot_ids, line.lot_id))
        locations = self.env["stock.location"].sudo().browse(
            {key[0] for key in free_by_key}
        )
        lots = self.env["stock.lot"].sudo().browse(
            {key[1] for key in free_by_key if key[1]}
        )
        loc_names = {loc.id: loc.complete_name or loc.name for loc in locations}
        lot_names = {lot.id: lot.name for lot in lots}
        product_uom = line.product_id.uom_id
        rows = []
        for (location_id, lot_id), free in free_by_key.items():
            if free <= 0 or (lot_id and lot_id not in visible_lots):
                continue
            rows.append(
                (
                    loc_names.get(location_id, ""),
                    lot_names.get(lot_id, ""),
                    {
                        "location_id": location_id,
                        "lot_id": lot_id or False,
                        "free_qty": product_uom._compute_quantity(
                            free, line.uom_id
                        ),
                        "uom_id": line.uom_id.id,
                        "selected": (
                            location_id == line.source_location_id.id
                            and lot_id == line.lot_id.id
                        ),
                    },
                )
            )
        rows.sort(key=lambda item: (item[0], item[1]))
        return [row for _loc, _lot, row in rows]

    def action_confirm(self):
        """Write the picked source location and lot to the line.

        :return: close-window action.
        :raises UserError: when not exactly one row is selected.
        """
        self.ensure_one()
        if not self.line_ids:
            raise UserError(
                self.env._(
                    "No free stock is available for this part in the "
                    "NCR warehouse; leave the source empty to take "
                    "stock automatically at finish."
                )
            )
        chosen = self.line_ids.filtered("selected")
        if len(chosen) != 1:
            raise UserError(self.env._("Pick exactly one stock row."))
        row = chosen[0]
        free_now = sum(
            quant.quantity - quant.reserved_quantity
            for quant in self.env["stock.quant"].sudo().search(
                [
                    ("product_id", "=", self.line_id.product_id.id),
                    ("location_id", "=", row.location_id.id),
                    ("lot_id", "=", row.lot_id.id or False),
                    ("quantity", ">", 0),
                ]
            )
        )
        needed_now = self.line_id.uom_id._compute_quantity(
            self.line_id.product_uom_qty,
            self.line_id.product_id.uom_id,
        )
        if free_now < needed_now:
            raise UserError(
                self.env._(
                    "That stock no longer covers the entered quantity; "
                    "pick again or clear the pick."
                )
            )
        self.line_id.write(
            {
                "source_location_id": row.location_id.id,
                "lot_id": row.lot_id.id or False,
            }
        )
        return {"type": "ir.actions.act_window_close"}

    def action_clear(self):
        """Clear the picked source and lot (automatic at finish).

        :return: close-window action.
        """
        self.ensure_one()
        self.line_id.write(
            {"source_location_id": False, "lot_id": False}
        )
        return {"type": "ir.actions.act_window_close"}


class NcrReworkPickLine(models.TransientModel):
    """One free-stock row offered by the pick wizard."""

    _name = "matiamobility.ncr.rework.pick.line"
    _description = "NCR Repair Pick Stock Row"

    wizard_id = fields.Many2one(
        string="Pick Wizard",
        comodel_name="matiamobility.ncr.rework.pick.wizard",
        required=True,
        ondelete="cascade",
    )
    location_id = fields.Many2one(
        string="Source Location",
        comodel_name="stock.location",
        readonly=True,
    )
    lot_id = fields.Many2one(
        string="Consumed Lot",
        comodel_name="stock.lot",
        readonly=True,
    )
    free_qty = fields.Float(
        string="Free Quantity",
        readonly=True,
        digits="Product Unit",
        help="On-hand minus reserved, in the line unit.",
    )
    uom_id = fields.Many2one(
        string="Unit",
        comodel_name="uom.uom",
        readonly=True,
    )
    selected = fields.Boolean(
        string="Selected",
        help="Pick this stock row for the consumed part.",
    )
