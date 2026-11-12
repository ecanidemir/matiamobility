# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Edit-time guard for manually increased MO component quantities.

Standard Odoo lets the Components list raise ``product_uom_qty`` (To Consume)
or ``quantity`` (Consumed) freely; the shortage is only caught at Produce
(``_check_availability`` looks at planned demand, ``_action_done`` at done
time). This adds an earlier hard stop: increasing either field beyond on-hand
stock raises immediately.

A second fix clears the ``picked`` flag when the quantity is set back to
zero. Core ``_onchange_quantity`` sets ``picked=True`` on any manual edit but
never clears it, so a zero-quantity line stays ``picked`` and disappears from
``_compute_reservation_state`` — the order then looks ``assigned`` while a
component has no stock (staging WHUS/MO/26-00071, N1LBRN20).
"""

from odoo import _, api, models
from odoo.exceptions import ValidationError


class StockMove(models.Model):
    """Block MO component increases that on-hand stock cannot cover."""

    _inherit = "stock.move"

    @api.constrains("product_uom_qty", "quantity")
    def _check_matiamobility_consume_limit(self):
        """Raise when an increased MO demand exceeds on-hand stock.

        Only increases are checked (decreases always pass). Onhand is the
        ``stock.quant`` quantity sum under the source location, same
        definition as the produce wizard (reserved stock is not subtracted).

        @raises ValidationError: on any increase beyond on-hand stock.
        """
        quant_model = self.env["stock.quant"].sudo()
        for move in self:
            mo = move.raw_material_production_id
            if not mo:
                continue
            if "subcontractor_id" in mo._fields and mo.subcontractor_id:
                continue
            product = move.product_id
            if not product or not move.is_storable:
                continue
            if move.is_inventory:
                continue
            if not move.location_id or move.location_id.usage != "internal":
                continue
            if move.state in ("done", "cancel"):
                continue
            origin = move._origin
            if not origin or not origin.id:
                continue
            old_demand = origin.product_uom_qty
            old_qty = origin.quantity
            new_demand = move.product_uom_qty
            new_qty = move.quantity
            demand_grew = move.product_uom.compare(new_demand, old_demand) > 0
            qty_grew = move.product_uom.compare(new_qty, old_qty) > 0
            if not demand_grew and not qty_grew:
                continue
            checks = []
            if demand_grew:
                checks.append(new_demand)
            if qty_grew:
                checks.append(new_qty)
            quants = quant_model.search(
                [
                    ("product_id", "=", product.id),
                    ("location_id", "child_of", move.location_id.id),
                ]
            )
            onhand = sum(quants.mapped("quantity"))
            for amount in checks:
                need = move.product_uom._compute_quantity(
                    amount, product.uom_id, rounding_method="HALF-UP"
                )
                if product.uom_id.compare(need, 0.0) <= 0:
                    continue
                if product.uom_id.compare(onhand - need, 0.0) < 0:
                    raise ValidationError(
                        _(
                            "%(product)s at %(location)s: need %(need)s %(uom)s "
                            "but only %(onhand)s on hand; increase is blocked.",
                            product=product.display_name,
                            location=move.location_id.complete_name,
                            need=("%g" % need),
                            uom=product.uom_id.name,
                            onhand=("%g" % onhand),
                        )
                    )

    def write(self, vals):
        """Clear picked/manual when the consumed quantity returns to zero.

        Only MO component lines are touched; other pickings keep core
        behavior.

        @param vals: write values.
        @return: super result.
        """
        if "quantity" in vals:
            try:
                qty = float(vals["quantity"] or 0.0)
            except (TypeError, ValueError):
                qty = None
            if qty == 0.0:
                mo_moves = self.filtered(lambda m: m.raw_material_production_id)
                other_moves = self - mo_moves
                if mo_moves and not other_moves:
                    vals = dict(vals, picked=False, manual_consumption=False)
                    return super(StockMove, self).write(vals)
                if mo_moves and other_moves:
                    super(StockMove, other_moves).write(vals)
                    return super(StockMove, mo_moves).write(
                        dict(vals, picked=False, manual_consumption=False)
                    )
        return super().write(vals)

    @api.model_create_multi
    def create(self, vals_list):
        """Clear picked/manual for zero-quantity MO component lines.

        @param vals_list: create values.
        @return: created records.
        """
        for vals in vals_list:
            if vals.get("raw_material_production_id") and "quantity" in vals:
                try:
                    qty = float(vals["quantity"] or 0.0)
                except (TypeError, ValueError):
                    continue
                if qty == 0.0:
                    vals["picked"] = False
                    vals["manual_consumption"] = False
        return super().create(vals_list)
