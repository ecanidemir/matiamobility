# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Inline lot/serial picking on manufacturing component lines.

The MO Components list shows one lot field (lot-tracked) or a serial
tags field (serial-tracked) per move, fed only by lots with free stock
at the move's source location. Writing the field writes the underlying
move lines, so Check availability never overwrites a manual pick and a
saved order resumes where it left off.
"""

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class StockMove(models.Model):
    """Mirror move-line lots onto selectable move-level fields."""

    _inherit = "stock.move"

    x_matia_lot_id = fields.Many2one(
        string="Lot",
        comodel_name="stock.lot",
        compute="_compute_x_matia_lots",
        inverse="_inverse_x_matia_lot",
        store=True,
        domain="[('id', 'in', x_matia_avail_lot_ids)]",
        help="Lot-tracked components: the lot consumed (from free stock).",
    )
    x_matia_lot_ids = fields.Many2many(
        string="Serials",
        comodel_name="stock.lot",
        relation="matia_move_serial_rel",
        column1="move_id",
        column2="lot_id",
        compute="_compute_x_matia_lots",
        inverse="_inverse_x_matia_serials",
        store=True,
        domain="[('id', 'in', x_matia_avail_lot_ids)]",
        help="Serial-tracked components: one serial per unit, from free stock.",
    )
    x_matia_avail_lot_ids = fields.Many2many(
        string="Available Lots",
        comodel_name="stock.lot",
        compute="_compute_x_matia_avail",
        store=False,
        help="Lots of this move's product with free stock at the source.",
    )

    @api.depends("move_line_ids.lot_id", "move_line_ids.quantity", "product_id")
    def _compute_x_matia_lots(self):
        """Mirror line lots up to the selectable fields.

        @return: None (writes computed fields).
        """
        for move in self:
            lines = move.move_line_ids.filtered(
                lambda ml: ml.product_uom_id.compare(ml.quantity, 0.0) > 0
                and ml.lot_id
            )
            lots = lines.mapped("lot_id")
            if move.product_id.tracking == "lot" and len(lots) == 1:
                move.x_matia_lot_id = lots[:1].id
            else:
                move.x_matia_lot_id = False
            if move.product_id.tracking == "serial":
                move.x_matia_lot_ids = [(6, 0, lots.ids)]
            else:
                move.x_matia_lot_ids = [(5, 0, 0)]

    @api.depends(
        "product_id", "location_id", "move_line_ids.lot_id",
    )
    def _compute_x_matia_avail(self):
        """List lots with free stock plus this move's own lots.

        @return: None (writes computed fields).
        """
        for move in self:
            avail = set()
            location = move.location_id
            if (
                move.product_id
                and location
                and location.usage == "internal"
            ):
                quants = (
                    self.env["stock.quant"]
                    .sudo()
                    .search(
                        [
                            ("product_id", "=", move.product_id.id),
                            ("lot_id", "!=", False),
                            ("location_id", "child_of", location.id),
                        ]
                    )
                )
                for quant in quants:
                    if (
                        move.product_id.uom_id.compare(
                            quant.quantity - quant.reserved_quantity, 0.0
                        )
                        > 0
                    ):
                        avail.add(quant.lot_id.id)
            own = move.move_line_ids.mapped("lot_id").ids
            move.x_matia_avail_lot_ids = [(6, 0, sorted(avail | set(own)))]

    def _matia_ensure_lines(self):
        """Return positive lines, creating the demand line when missing.

        @return: ``stock.move.line`` recordset.
        """
        self.ensure_one()
        lines = self.move_line_ids.filtered(
            lambda ml: ml.product_uom_id.compare(ml.quantity, 0.0) > 0
        )
        if not lines and self.product_uom.compare(self.product_uom_qty, 0.0) > 0:
            lines = self.env["stock.move.line"].create(
                {
                    "move_id": self.id,
                    "product_id": self.product_id.id,
                    "product_uom_id": self.product_uom.id,
                    "location_id": self.location_id.id,
                    "location_dest_id": self.location_dest_id.id,
                    "company_id": self.company_id.id,
                    "quantity": self.product_uom_qty,
                }
            )
        return lines

    def _inverse_x_matia_lot(self):
        """Write the picked lot onto this move's lines.

        @raises ValidationError: when the lot belongs to another product.
        """
        for move in self:
            lot = move.x_matia_lot_id
            if not lot or move.product_id.tracking != "lot":
                continue
            if lot.product_id != move.product_id:
                raise ValidationError(
                    _("Lot %(lot)s belongs to another product.",
                      lot=lot.display_name)
                )
            for line in move._matia_ensure_lines():
                line.lot_id = lot.id

    def _inverse_x_matia_serials(self):
        """Distribute picked serials over one line per unit.

        @raises ValidationError: on count mismatch or foreign lots.
        """
        for move in self:
            lots = move.x_matia_lot_ids
            if not lots or move.product_id.tracking != "serial":
                continue
            for lot in lots:
                if lot.product_id != move.product_id:
                    raise ValidationError(
                        _("Lot %(lot)s belongs to another product.",
                          lot=lot.display_name)
                    )
            units = move.product_uom._compute_quantity(
                move.product_uom_qty,
                move.product_id.uom_id,
                rounding_method="HALF-UP",
            )
            if move.product_id.uom_id.compare(units, round(units)) != 0:
                raise ValidationError(
                    _("Fractional quantity cannot take serials (%(product)s).",
                      product=move.product_id.display_name)
                )
            units = int(round(units))
            if len(lots) != units:
                raise ValidationError(
                    _(
                        "%(product)s consumes %(units)d unit(s): select exactly "
                        "%(units)d serial(s) (%(have)d selected).",
                        product=move.product_id.display_name,
                        units=units,
                        have=len(lots),
                    )
                )
            lines = move._matia_ensure_lines()
            unit_qty = move.product_id.uom_id._compute_quantity(
                1.0, move.product_uom, rounding_method="HALF-UP"
            )
            ordered = []
            for line in lines.sorted("id"):
                qty = line.product_uom_id._compute_quantity(
                    line.quantity,
                    move.product_id.uom_id,
                    rounding_method="HALF-UP",
                )
                if move.product_id.uom_id.compare(qty, 0.0) <= 0:
                    continue
                line.write({"quantity": unit_qty})
                ordered.append(line)
                for _ignore in range(int(round(qty)) - 1):
                    ordered.append(
                        line.copy({"quantity": unit_qty, "lot_id": False})
                    )
            if len(ordered) != units:
                raise ValidationError(
                    _(
                        "%(product)s has %(lines)d open unit line(s) for "
                        "%(units)d unit(s); fix the component lines.",
                        product=move.product_id.display_name,
                        lines=len(ordered),
                        units=units,
                    )
                )
            for line, lot in zip(ordered, lots.sorted("id")):
                line.lot_id = lot.id
