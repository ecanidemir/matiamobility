# Copyright 2026 Matia Robotics
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0.html).
"""Edit-time guard for manually increased MO component quantities.

Standard Odoo lets the Components list raise ``product_uom_qty`` (To Consume)
or ``quantity`` (Consumed) freely; the shortage is only caught at Produce.
This adds an earlier hard stop: increasing either field beyond on-hand stock
raises immediately. Only increases are checked (decreases always pass);
creation is skipped so orders can still be confirmed without stock (the
shortage is then caught by the produce wizard).

Carve-out (locked 2026-11-17): the standard partial-production flow sets
each component's ``quantity`` from
``(qty_producing - qty_produced) * unit_factor`` (core ``_change_producing``,
triggered by the Quantity Producing field). Blocking that write would make a
partial run unsavable without stock, so quantities within the
producing-derived amount skip the on-hand check; only manual inflation
beyond it stays blocked.

A second fix clears the ``picked`` flag when the quantity is set back to
zero. Core ``_onchange_quantity`` sets ``picked=True`` on any manual edit but
never clears it, so a zero-quantity line stays ``picked`` and disappears from
``_compute_reservation_state`` — the order then looks ``assigned`` while a
component has no stock (staging WHUS/MO/26-00071, N1LBRN20).

The increase check lives in ``write`` (not ``@api.constrains``): constrains
cannot reliably see pre-write values via ``_origin`` after the write, while
``write`` reads the old values before calling super.

The forecast clamp below fixes the line-level widget: core builds it from
warehouse-wide forecasts that count quarantine (NCR) stock, so an unreserved
line can read fully covered with nothing free on its own shelf.
"""

from odoo import _, api, models
from odoo.exceptions import ValidationError


class StockMove(models.Model):
    """Block MO component increases that on-hand stock cannot cover."""

    _inherit = "stock.move"

    @api.model
    def _matia_consume_guard_skips(self, move):
        """Return True when the guard does not apply to this move.

        @param move: ``stock.move`` (single).
        @return: True to skip, False to check.
        """
        mo = move.raw_material_production_id
        if not mo:
            return True
        if "subcontractor_id" in mo._fields and mo.subcontractor_id:
            return True
        if not move.product_id or not move.is_storable:
            return True
        if move.is_inventory:
            return True
        if not move.location_id or move.location_id.usage != "internal":
            return True
        return move.state in ("done", "cancel")

    @api.model
    def _matia_qty_within_producing(self, move, need, uom):
        """Return True when a consumed quantity follows the MO producing flow.

        The standard MO form sets each component's ``quantity`` from
        ``(qty_producing - qty_produced) * unit_factor`` (core
        ``_change_producing``); the parent columns are written before the
        component lines in the same save, so the current ``qty_producing``
        already reflects the form (covered by a single-write test, not just
        by convention). Blocking that write would make partial production
        unsavable without stock.

        The producing amount is capped at the remaining order quantity, so
        inflating ``qty_producing`` itself cannot smuggle arbitrary
        consumption past the check; the final stock gate stays at Produce.

        @param move: ``stock.move`` (single).
        @param need: new consumed quantity in the product UoM.
        @param uom: effective move UoM (the write's new UoM when the same
            save also changes it, else the move's current UoM).
        @return: True to skip the on-hand check.
        """
        mo = move.raw_material_production_id
        remaining = mo.product_qty - mo.qty_produced
        producing = min(mo.qty_producing - mo.qty_produced, remaining)
        if mo.product_uom_id.compare(producing, 0.0) <= 0:
            return False
        expected_move_uom = uom.round(producing * move.unit_factor)
        expected = uom._compute_quantity(
            expected_move_uom, move.product_id.uom_id, rounding_method="HALF-UP"
        )
        return move.product_id.uom_id.compare(need, expected) <= 0

    @api.model
    def _matia_demand_within_mo_scale(self, move, need_product_uom):
        """Return True when demand fits the MO-scaled BoM need.

        The scaled need comes from the BOM ratio (component quantity per
        finished unit), never from ``move.unit_factor``: that factor is
        ``demand / (MO qty - produced)``, so ``MO qty * unit_factor``
        collapses to the current demand and blocks every increase, the
        equality case included (seen in the stock-free CI database).

        Raising the MO quantity scales ``product_uom_qty`` (core or the form
        O2M commands, same save or a catch-up save). Such planning growth is
        allowed without stock; the stock gate stays at Produce. Only demand
        at or below the BOM-scaled need is excused; manual inflation beyond
        it stays blocked.

        @param move: ``stock.move`` (single).
        @param need_product_uom: new demand in the product UoM.
        @return: True to skip the on-hand check.
        """
        mo = move.raw_material_production_id
        if not mo:
            return False
        # BOM structure is metadata: read it sudoed (cross-company BOMs).
        bom_line = move.bom_line_id.sudo()
        bom = (mo.bom_id or bom_line.bom_id).sudo()
        if not bom or not bom_line or not bom.product_qty:
            return False
        if bom_line.bom_id != bom:
            # Phantom/nested or a BOM changed after confirmation: the leaf
            # line's ratio is not the top BOM's ratio, so keep the stock
            # check instead of excusing a wrong scale.
            return False
        try:
            # Same math as core _get_moves_raw_values + mrp.bom.explode:
            # the MO quantity converts unrounded, the line quantity rounds
            # UP in the BOM-line UoM.
            factor = mo.product_uom_id._compute_quantity(
                mo.product_qty, bom.product_uom_id, round=False
            ) / bom.product_qty
            expected_line_uom = bom_line.product_uom_id.round(
                factor * bom_line.product_qty, "UP"
            )
        except (TypeError, ValueError):
            return False
        if bom_line.product_uom_id.compare(expected_line_uom, 0.0) <= 0:
            return False
        expected = bom_line.product_uom_id._compute_quantity(
            expected_line_uom,
            move.product_id.uom_id,
            rounding_method="HALF-UP",
        )
        return move.product_id.uom_id.compare(need_product_uom, expected) <= 0

    def _check_matiamobility_consume_increase(self, vals):
        """Raise when vals raise a demand beyond free stock.

        Free shelf stock (on-hand minus every reservation) plus this
        move's own reserved share must cover the increase: other orders'
        reservations never count. Old values are read here, before
        super().write(), so increases are detected reliably.
        The ``quantity`` (Consumed) branch skips writes
        that follow the MO producing flow
        (``_matia_qty_within_producing``); only manual inflation beyond the
        producing-derived amount is stock-checked. The ``product_uom_qty``
        (To Consume) branch is skipped when the parent MO quantity is
        growing in the same save (context ``matia_allow_demand_increase``)
        or when the new demand fits the MO-scaled BoM need
        (``_matia_demand_within_mo_scale``): the demand growth is planning,
        the stock gate stays at Produce.

        @param vals: write values.
        @raises ValidationError: on any shortage beyond on-hand stock.
        """
        new_demand = vals.get("product_uom_qty")
        new_qty = vals.get("quantity")
        if new_demand is None and new_qty is None:
            return
        allow_demand = self.env.context.get("matia_allow_demand_increase")
        new_uom = (
            self.env["uom.uom"].browse(vals["product_uom"])
            if vals.get("product_uom")
            else None
        )
        quant_model = self.env["stock.quant"].sudo()
        for move in self:
            if self._matia_consume_guard_skips(move):
                continue
            product = move.product_id
            uom = new_uom or move.product_uom
            old_demand = move.product_uom._compute_quantity(
                move.product_uom_qty, product.uom_id, rounding_method="HALF-UP"
            )
            old_qty = move.product_uom._compute_quantity(
                move.quantity, product.uom_id, rounding_method="HALF-UP"
            )
            checks = []
            if new_demand is not None and not allow_demand:
                eff = uom._compute_quantity(
                    new_demand, product.uom_id, rounding_method="HALF-UP"
                )
                if product.uom_id.compare(eff, old_demand) > 0 and not (
                    vals.get("product_uom") is None
                    and self._matia_demand_within_mo_scale(move, eff)
                ):
                    checks.append(eff)
            if new_qty is not None:
                eff = uom._compute_quantity(
                    new_qty, product.uom_id, rounding_method="HALF-UP"
                )
                if product.uom_id.compare(eff, old_qty) > 0 and not self._matia_qty_within_producing(
                    move, eff, uom
                ):
                    checks.append(eff)
            if not checks:
                continue
            quants = quant_model.search(
                [
                    ("product_id", "=", product.id),
                    ("location_id", "child_of", move.location_id.id),
                ]
            )
            # Free shelf plus this move's own reserved share: another
            # order's reservation never counts, the run's own never blocks.
            onhand = sum(quants.mapped("quantity")) - sum(
                quants.mapped("reserved_quantity")
            )
            onhand += move.product_uom._compute_quantity(
                move._matia_own_reserved_qty(),
                product.uom_id,
                rounding_method="HALF-UP",
            )
            for need in checks:
                if product.uom_id.compare(need, 0.0) <= 0:
                    continue
                if product.uom_id.compare(onhand - need, 0.0) < 0:
                    raise ValidationError(
                        self.env._(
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
        """Check increases, then clear picked/manual when qty returns to zero.

        Only MO component lines are touched for the picked clearing; other
        pickings keep core behavior.

        @param vals: write values.
        @return: super result.
        """
        self._check_matiamobility_consume_increase(vals)
        if "quantity" in vals:
            try:
                qty = float(vals["quantity"] or 0.0)
            except (TypeError, ValueError):
                qty = None
            if qty == 0.0:
                mo_moves = self.filtered(
                    lambda m: m.raw_material_production_id
                )
                other_moves = self - mo_moves
                if mo_moves and not other_moves:
                    vals = dict(vals, picked=False, manual_consumption=False)
                    return super().write(vals)
                if mo_moves and other_moves:
                    super(StockMove, other_moves).write(vals)
                    return super(StockMove, mo_moves).write(
                        dict(vals, picked=False, manual_consumption=False)
                    )
        return super().write(vals)

    def _matia_needed_run_qty(self):
        """Component need for this print run, in the move UoM.

        Scales the order demand by the MO run factor (locked 2026-11-17):
        with a partial Quantity Producing the sheet shows the run's need,
        otherwise the full demand.

        @return: needed quantity as float.
        """
        self.ensure_one()
        mo = self.raw_material_production_id
        factor = mo._matia_run_factor() if mo else 1.0
        return self.product_uom_qty * factor

    def _matia_shelf_quants(self):
        """On-hand quants under the move source location (locked 2026-11-17).

        Same scope as the consume guard and the produce wizard (product +
        ``child_of`` source). Sudo on purpose: quantity totals only,
        location hierarchy already scopes the company.

        @return: ``stock.quant`` recordset (may be empty).
        """
        self.ensure_one()
        if not self.product_id or not self.location_id:
            return self.env["stock.quant"].browse()
        return (
            self.env["stock.quant"]
            .sudo()
            .search(
                [
                    ("product_id", "=", self.product_id.id),
                    ("location_id", "child_of", self.location_id.id),
                ]
            )
        )

    def _matia_shelf_free_qty(self):
        """Unreserved shelf stock, in the move UoM.

        On-hand minus all reservations (own lines and other orders alike):
        what a new reservation could still take. May go negative when
        reservations exceed physical stock.

        @return: free quantity as float.
        """
        self.ensure_one()
        free = sum(self._matia_shelf_quants().mapped("quantity")) - sum(
            self._matia_shelf_quants().mapped("reserved_quantity")
        )
        return self.product_id.uom_id._compute_quantity(
            free, self.product_uom, rounding_method="HALF-UP"
        )

    def _matia_own_reserved_qty(self, lot=False):
        """This run's reserved share, in the move UoM.

        Sums this move's UNPICKED lines: assignment creates lines only for
        actually reserved quantities (and never picks them), while the
        Quantity Producing form writes planned lines as picked. Location
        does not discriminate (reserved stock may sit right at the source
        location); tracked serial placeholders without lots are a known
        over-count edge. Manual (picked) lines are this run's explicit
        plan, not proof of stock, and stay excluded.

        @param lot: optional ``stock.lot`` — when given, only lines
            carrying that lot count (lot-specific gates).
        @return: own reserved quantity as float.
        """
        self.ensure_one()
        total = 0.0
        for line in self.move_line_ids:
            if line.picked:
                continue
            if line.product_uom_id.compare(line.quantity, 0.0) <= 0:
                continue
            if lot and (not line.lot_id or line.lot_id.id != lot.id):
                continue
            total += line.product_uom_id._compute_quantity(
                line.quantity, self.product_uom, rounding_method="HALF-UP"
            )
        return total

    def _matia_own_held_qty(self):
        """This run's own held share, picked lines included, in move UoM.

        Mirrors the produce wizard gate (``_check_availability``): the
        Quantity Producing form writes picked lines, so excluding them
        counts this run's own reservation against itself on the
        display (free shelf already subtracts every reservation). The
        credit is capped at the total reservation held on the
        in-scope shelf quants, so a manually inflated picked line is a
        plan, not stock, and creates no cover beyond what is held
        (this run's own lines set the credit ceiling; the held total
        is the same cap the wizard gate uses).

        @return: own held quantity as float.
        """
        self.ensure_one()
        if not self.product_id:
            return 0.0
        own = 0.0
        for line in self.move_line_ids:
            if line.product_uom_id.compare(line.quantity, 0.0) <= 0:
                continue
            own += line.product_uom_id._compute_quantity(
                line.quantity, self.product_uom, rounding_method="HALF-UP"
            )
        held = sum(self._matia_shelf_quants().mapped("reserved_quantity"))
        held = self.product_id.uom_id._compute_quantity(
            held, self.product_uom, rounding_method="HALF-UP"
        )
        return min(own, held)

    def _matia_covered_run_qty(self):
        """Run need covered by shelf stock, in the move UoM.

        ``min(run need, free shelf + own held lines)`` clamped at
        zero: free stock is what a new reservation could still take, own
        lines are this run's already-secured share, picked or not,
        credited capped at the reservation actually held on the shelf
        quants (same credit as the produce gate, so picking on the form
        never counts the run's own reservation against itself, while
        picked inflation without a held reservation creates no cover).
        Another order's reservation never counts beyond the held cap
        set by this run's own lines (same accepted semantics as the
        wizard gate). Example: run
        need 30, shelf total 29 with 5 held by another order and 24
        secured by this run -> 24 covered / 6 open.

        @return: covered quantity as float.
        """
        self.ensure_one()
        return max(
            0.0,
            min(
                self._matia_needed_run_qty(),
                self._matia_shelf_free_qty() + self._matia_own_held_qty(),
            ),
        )

    def _matia_open_run_qty(self):
        """Run-scaled open remainder (run need minus shelf cover).

        @return: open quantity as float (negative clamped to zero).
        """
        self.ensure_one()
        return max(
            self._matia_needed_run_qty() - self._matia_covered_run_qty(), 0.0
        )

    def _matia_strip_root(self, location):
        """Strip the warehouse root from a location name, company-aware.

        TR hides the ``WHTR/Stock`` root (``WHTR/Stock/OTS Storage/7E``
        -> ``OTS Storage/7E``); other companies hide only the warehouse
        root (``WHUS/Stock`` -> ``Stock``). Never returns blank.

        @param location: ``stock.location`` record.
        @return: shortened location name.
        """
        self.ensure_one()
        name = location.complete_name or ""
        parts = [part for part in name.split("/") if part]
        if not parts:
            return name
        country = (self.company_id.country_id.code or "")
        if country == "TR" and len(parts) > 2 and parts[1] == "Stock":
            short = "/".join(parts[2:])
        else:
            short = "/".join(parts[1:]) if len(parts) > 1 else name
        return short or parts[-1]

    def _matia_lot_summary(self):
        """Per-lot reserved quantities as ``LOT-A (3), LOT-B (7)``.

        Groups the move lines by lot, quantities in the move UoM.
        Empty when nothing is reserved yet.

        @return: summary string or False.
        """
        self.ensure_one()
        totals = {}
        for line in self.move_line_ids:
            if not line.lot_id:
                continue
            qty = line.product_uom_id._compute_quantity(
                line.quantity, self.product_uom, rounding_method="HALF-UP"
            )
            if self.product_uom.compare(qty, 0.0) <= 0:
                continue
            entry = totals.setdefault(line.lot_id.id, [line.lot_id.name, 0.0])
            entry[1] += qty
        if not totals:
            return False
        formatter = self.env["mrp.production"]
        parts = []
        for name, qty in totals.values():
            if self.product_uom.compare(qty, 1.0) == 0:
                parts.append(name)
            else:
                parts.append(
                    "%s (%s)"
                    % (name, formatter._matia_format_qty(qty, self.product_uom))
                )
        return ", ".join(parts)

    def _matia_putaway_location(self):
        """Fixed shelf from the putaway rules, for never-reserved moves.

        Tells the shop floor where to collect a component that has no
        reservation yet. Prefers the product-specific rule, then the
        category rule (both by sequence); location scope must cover
        the move source. Warehouse root stripped like elsewhere.

        @return: shortened location name, or empty when no rule matches.
        """
        self.ensure_one()
        rule_model = self.env["stock.putaway.rule"]
        loc = self.location_id
        if not loc:
            return ""
        base_domain = [
            ("active", "=", True),
            ("location_in_id", "parent_of", loc.id),
            "|",
            ("company_id", "=", False),
            ("company_id", "=", self.company_id.id),
        ]
        rule = rule_model.search(
            base_domain + [("product_id", "=", self.product_id.id)],
            order="sequence, id",
            limit=1,
        )
        if not rule and self.product_id.categ_id:
            rule = rule_model.search(
                base_domain
                + [
                    ("product_id", "=", False),
                    ("category_id", "parent_of", self.product_id.categ_id.id),
                ],
                order="sequence, id",
                limit=1,
            )
        if not rule or not rule.location_out_id:
            return ""
        return self._matia_strip_root(rule.location_out_id)

    def _matia_short_location(self):
        """Stock locations for the compact MO print.

        Shows where the component physically sits (stocked quant
        locations), not the move's generic source and not planned-only
        lines: with a partial run the planned lines sit at the source
        while the stock waits on its shelf. For TR, a bare ``Stock``
        segment is never shown. Moves with no stocked quants fall back
        to the product's putaway shelf, then to line locations, then to
        the move source location.

        @return: shortened location name(s), comma-separated.
        """
        self.ensure_one()
        country = (self.company_id.country_id.code or "")
        stocked = []
        for quant in self._matia_shelf_quants():
            if self.product_id.uom_id.compare(quant.quantity, 0.0) <= 0:
                continue
            if quant.location_id not in stocked:
                stocked.append(quant.location_id)
        names = [self._matia_strip_root(loc) for loc in stocked]
        if country == "TR":
            names = [name for name in names if name != "Stock"]
        if names:
            return ", ".join(names)
        if self.location_id:
            putaway = self._matia_putaway_location()
            if putaway and not (country == "TR" and putaway == "Stock"):
                return putaway
        locations = []
        for line in self.move_line_ids:
            if line.location_id and line.location_id not in locations:
                if line.product_uom_id.compare(line.quantity, 0.0) > 0:
                    locations.append(line.location_id)
        names = [self._matia_strip_root(loc) for loc in locations]
        if country == "TR":
            names = [name for name in names if name != "Stock"]
        if names:
            return ", ".join(names)
        if self.location_id:
            fallback = self._matia_strip_root(self.location_id)
            if country == "TR" and fallback == "Stock":
                return ""
            return fallback
        return ""

    @api.model_create_multi
    def create(self, vals_list):
        """Clear picked/manual for zero-quantity MO component lines.

        Creation itself is never stock-checked so orders can be confirmed
        without stock (the produce wizard catches the shortage).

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

    @api.depends(
        "product_id", "product_qty", "picking_type_id", "quantity", "priority",
        "state", "product_uom_qty", "location_id",
        "raw_material_production_id",
    )
    def _compute_forecast_information(self):
        """Clamp bare-available forecasts to free stock on the own shelf.

        Core builds the line widget from warehouse-wide forecasts that count
        quarantine (NCR) locations, so an unreserved line can read fully
        covered with nothing free at its source location. After super, for MO
        component lines without an expected date (bare 'available'), cap the
        forecast at free stock (on-hand minus reserved) under the move's own
        source location. Dated expectations, reservations (assigned), picks
        and non-component moves are untouched.

        Partial runs (locked 2026-11-17): when the run need is covered by
        shelf stock, report full availability so the row badge, the header
        status and availability searches treat the run as ready. Produce
        still gates on the real stock; move states are untouched (they are
        line-driven, not forecast-driven). A covered partial run also
        clears the core expected date: the widget prioritizes a set date
        over full availability, so keeping it would show an Exp date pill
        for stock the shelf already covers.

        @return: None (writes computed fields).
        """
        super()._compute_forecast_information()
        quant_model = self.env["stock.quant"].sudo()
        for move in self:
            if not move.raw_material_production_id:
                continue
            if self._matia_consume_guard_skips(move):
                continue
            mo = move.raw_material_production_id
            if mo._matia_has_partial_run():
                need = move._matia_needed_run_qty()
                if move.product_uom.compare(need, 0.0) > 0 and move.product_uom.compare(
                    move._matia_covered_run_qty(), need
                ) >= 0:
                    move.forecast_availability = move.product_qty
                    move.forecast_expected_date = False
                    continue
            if move.forecast_expected_date:
                continue
            if move.state not in ("confirmed", "waiting"):
                continue
            product = move.product_id
            demand = move.product_uom._compute_quantity(
                move.product_uom_qty, product.uom_id, rounding_method="HALF-UP"
            )
            if product.uom_id.compare(demand, 0.0) <= 0:
                continue
            quants = quant_model.search(
                [
                    ("product_id", "=", product.id),
                    ("location_id", "child_of", move.location_id.id),
                ]
            )
            free = sum(quants.mapped("quantity")) - sum(
                quants.mapped("reserved_quantity")
            )
            if product.uom_id.compare(free, move.forecast_availability) < 0:
                move.forecast_availability = max(free, 0.0)
